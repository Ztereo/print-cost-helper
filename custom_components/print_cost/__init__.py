"""Local print cost tracking for Home Assistant."""

from __future__ import annotations

import probatio as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .tracker import PrintCostTracker

PLATFORMS = [Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register local actions once for all printer entries."""
    hass.data.setdefault(DOMAIN, {})

    def tracker_for(call: ServiceCall) -> PrintCostTracker:
        tracker = hass.data[DOMAIN].get(call.data["entry_id"])
        if tracker is None:
            raise ServiceValidationError("Select a loaded Print Cost integration entry")
        return tracker

    async def set_filament_usage(call: ServiceCall) -> None:
        tracker = tracker_for(call)
        try:
            await tracker.async_correct_filament(
                call.data["job_id"], call.data["grams"], call.data.get("price_per_kg")
            )
        except ValueError as exc:
            raise ServiceValidationError(str(exc)) from exc

    async def get_history(call: ServiceCall) -> dict:
        tracker = tracker_for(call)
        now = dt_util.utcnow().timestamp()
        return {
            "currency": tracker.currency,
            "entry_id": tracker.entry.entry_id,
            "jobs": [tracker.ledger.report(job, now) for job in reversed(tracker.ledger.history)],
            "active": tracker.report(True),
        }

    hass.services.async_register(
        DOMAIN,
        "set_filament_usage",
        set_filament_usage,
        schema=vol.Schema(
            {
                vol.Required("entry_id"): str,
                vol.Required("job_id"): str,
                vol.Required("grams"): vol.All(vol.Coerce(float), vol.Range(min=0)),
                vol.Optional("price_per_kg"): vol.All(vol.Coerce(float), vol.Range(min=0)),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "get_history",
        get_history,
        schema=vol.Schema({vol.Required("entry_id"): str}),
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    tracker = PrintCostTracker(hass, entry)
    await tracker.async_start()
    entry.runtime_data = tracker
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = tracker
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await tracker.async_close()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_close()
    hass.data[DOMAIN].pop(entry.entry_id, None)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
