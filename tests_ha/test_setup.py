"""Real Home Assistant source validation, options and sensor lifecycle."""

from unittest.mock import patch

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

DOMAIN = "print_cost"


async def test_required_choices_and_optional_plug(hass, sources):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    keys = {marker.schema for marker in result["data_schema"].schema}
    assert {"currency", "price_entity", "energy_entity"} <= keys
    with patch("custom_components.print_cost.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], sources)
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["currency"] == "EUR"
    assert result["data"]["price_entity"] == "sensor.electricity"
    assert not result["data"].get("energy_entity")


async def test_currency_mismatch_requires_rate(hass, sources):
    attributes = dict(hass.states.get("sensor.electricity").attributes)
    attributes.update(currency="DKK", unit_of_measurement="DKK/kWh")
    hass.states.async_set("sensor.electricity", "2", attributes)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}, data=sources
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["exchange_rate"] == "exchange_rate_required"


async def test_watts_are_rejected_as_energy(hass, sources):
    hass.states.async_set("sensor.plug_energy", "100", {"unit_of_measurement": "W"})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}, data={**sources, "energy_entity": "sensor.plug_energy"}
    )
    assert result["errors"]["energy_entity"] == "invalid_energy"


async def test_duplicate_printer_is_rejected(hass, sources):
    entry = MockConfigEntry(domain=DOMAIN, data=sources, unique_id=sources["status_entity"])
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}, data=sources
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_setup_nine_sensors_and_unload(hass, sources):
    entry = MockConfigEntry(domain=DOMAIN, data=sources, unique_id=sources["status_entity"])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, entry.entry_id)
    assert len(entities) == 9
    state_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_tracking_status")
    assert hass.states.get(state_id).state == "waiting_for_energy_sensor"
    money_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_current_total")
    assert hass.states.get(money_id).attributes["unit_of_measurement"] == "EUR"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_add_energy_sensor_in_options(hass, sources):
    entry = MockConfigEntry(domain=DOMAIN, data=sources, unique_id=sources["status_entity"])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={**sources, "energy_entity": "sensor.plug_energy"}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["energy_entity"] == "sensor.plug_energy"
