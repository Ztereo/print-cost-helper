"""Fixtures using official pytest-homeassistant, in a separate process."""

from datetime import timedelta

import pytest
from homeassistant.util import dt as dt_util


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    return hass_tmp_config_dir


@pytest.fixture
async def sources(hass):
    now = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    hass.states.async_set("sensor.printer_status", "idle")
    hass.states.async_set("sensor.printer_weight", "25", {"unit_of_measurement": "g"})
    hass.states.async_set("sensor.printer_task", "Test print")
    hass.states.async_set("sensor.plug_energy", "10", {"unit_of_measurement": "kWh"})
    hass.states.async_set(
        "sensor.electricity",
        "0.25",
        {
            "unit_of_measurement": "EUR/kWh",
            "currency": "EUR",
            "raw_today": [
                {"hour": now.isoformat(), "price": 0.25},
                {"hour": (now + timedelta(hours=1)).isoformat(), "price": 0.50},
            ],
        },
    )
    return {
        "name": "Test printer",
        "status_entity": "sensor.printer_status",
        "weight_entity": "sensor.printer_weight",
        "task_entity": "sensor.printer_task",
        "price_entity": "sensor.electricity",
        "currency": "EUR",
        "filament_price_kg": 20,
    }
