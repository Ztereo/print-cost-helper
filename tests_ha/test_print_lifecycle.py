"""Exercise displayed prices through actual Home Assistant entity events."""

from datetime import timedelta

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry

DOMAIN = "print_cost"


async def setup_printer(hass, sources, freezer):
    start = dt_util.utcnow()
    freezer.move_to(start)
    hass.states.async_set("sensor.plug_energy", "10", {"unit_of_measurement": "kWh"})
    hass.states.async_set(
        "sensor.electricity",
        "0.25",
        {
            "unit_of_measurement": "EUR/kWh",
            "currency": "EUR",
            "raw_today": [
                {"hour": start.isoformat(), "price": 0.25},
                {"hour": (start + timedelta(hours=1)).isoformat(), "price": 0.25},
            ],
        },
    )
    data = {**sources, "energy_entity": "sensor.plug_energy"}
    entry = MockConfigEntry(domain=DOMAIN, data=data, unique_id=data["status_entity"])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)

    def state(key):
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
        return hass.states.get(entity_id)

    async def change(seconds, entity_id, value, **attributes):
        freezer.move_to(start + timedelta(seconds=seconds))
        hass.states.async_set(entity_id, value, attributes)
        await hass.async_block_till_done()

    return entry, state, change


async def test_finish_holds_price_then_late_energy_and_next_job(hass, sources, freezer):
    entry, state, change = await setup_printer(hass, sources, freezer)
    assert state("current_total").state == "unknown"
    await change(10, "sensor.printer_status", "prepare")
    await change(20, "sensor.printer_status", "running")
    await change(110, "sensor.plug_energy", "10.1", unit_of_measurement="kWh")
    assert state("current_total").state != "unknown", {
        key: state("current_total").attributes.get(key)
        for key in ("flags", "unpriced_kwh", "filament_grams", "energy_kwh")
    }
    keys = ("total", "electricity", "filament", "energy")
    running_values = {key: state(f"current_{key}").state for key in keys}
    job_id = state("current_total").attributes["job_id"]

    await change(160, "sensor.printer_status", "finish")
    assert entry.runtime_data.ledger.active is None
    for key in keys:
        assert state(f"current_{key}").state == running_values[key]
        assert state(f"last_{key}").state == running_values[key]
    assert state("last_total").attributes["cost_status"] == "pending_energy"
    assert state("last_total").attributes["energy_settled"] is False
    assert state("tracking_status").state == "finished_pending_energy"

    await change(200, "sensor.printer_status", "idle")
    assert state("current_total").state == running_values["total"]
    assert state("current_total").attributes["job_id"] == job_id
    history = await hass.services.async_call(
        DOMAIN, "get_history", {"entry_id": entry.entry_id}, blocking=True, return_response=True
    )
    assert history["active"] is None
    assert history["jobs"][0]["cost_status"] == "pending_energy"

    await change(210, "sensor.plug_energy", "10.2", unit_of_measurement="kWh")
    expected_energy = 0.1 * 100 / 110 + 0.05
    assert float(state("last_energy").state) == pytest.approx(expected_energy)
    assert float(state("last_total").state) == pytest.approx(0.5 + expected_energy * 0.25)
    assert state("last_total").attributes["energy_settled"] is True
    assert state("last_total").attributes["cost_status"] == "settled"
    assert state("tracking_status").state == "finished"
    for key in keys:
        assert state(f"current_{key}").state == state(f"last_{key}").state

    settled_values = {key: state(f"last_{key}").state for key in keys}
    await change(220, "sensor.plug_energy", "unavailable", unit_of_measurement="kWh")
    for key in keys:
        assert state(f"current_{key}").state == settled_values[key]
    await change(240, "sensor.plug_energy", "10.3", unit_of_measurement="kWh")
    assert state("last_total").state == settled_values["total"]

    await change(245, "sensor.printer_weight", "10", unit_of_measurement="g")
    await change(250, "sensor.printer_status", "prepare")
    assert state("current_total").attributes["job_id"] != job_id
    assert state("current_total").attributes["cost_status"] == "printing"
    assert float(state("current_total").state) == pytest.approx(0.2)
    assert float(state("current_energy").state) == 0
    for key in keys:
        assert state(f"last_{key}").state == settled_values[key]


async def test_pending_price_survives_reload_after_printer_finished(hass, sources, freezer):
    entry, state, change = await setup_printer(hass, sources, freezer)
    await change(10, "sensor.printer_status", "running")
    await change(110, "sensor.plug_energy", "10.1", unit_of_measurement="kWh")
    await change(160, "sensor.printer_status", "finish")
    before = state("last_total")
    assert before.state != "unknown", {
        key: before.attributes.get(key)
        for key in ("flags", "unpriced_kwh", "filament_grams", "energy_kwh")
    }
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state("last_total").state == before.state
    assert state("current_total").state == before.state
    assert state("last_total").attributes["job_id"] == before.attributes["job_id"]
    assert state("last_total").attributes["cost_status"] == "pending_energy"
    assert "monitoring_gap" not in state("last_total").attributes["flags"]
