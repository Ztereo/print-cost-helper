"""Current and previous print costs, without invalid lifetime statistics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_ENERGY, DOMAIN
from .engine import INCOMPLETE
from .tracker import PrintCostTracker


@dataclass(frozen=True)
class Description:
    key: str
    field: str
    current: bool
    monetary: bool = False


DESCRIPTIONS = (
    Description("current_total", "total_cost", True, True),
    Description("current_electricity", "electricity_cost", True, True),
    Description("current_filament", "filament_cost", True, True),
    Description("current_energy", "energy_kwh", True),
    Description("last_total", "total_cost", False, True),
    Description("last_electricity", "electricity_cost", False, True),
    Description("last_filament", "filament_cost", False, True),
    Description("last_energy", "energy_kwh", False),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    tracker = entry.runtime_data
    async_add_entities(
        [PrintCostSensor(tracker, description) for description in DESCRIPTIONS]
        + [TrackingStatus(tracker)]
    )


class BaseSensor(SensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, tracker: PrintCostTracker, key: str) -> None:
        self.tracker = tracker
        self._attr_unique_id = f"{tracker.entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, tracker.entry.entry_id)},
            name=tracker.entry.title,
            manufacturer="Print Cost",
            model="Local print cost tracker",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.tracker.subscribe(self.async_write_ha_state))


class PrintCostSensor(BaseSensor):
    """No total_increasing: each print has its own resettable accounting period."""

    def __init__(self, tracker: PrintCostTracker, description: Description) -> None:
        super().__init__(tracker, description.key)
        self.description = description
        if description.monetary:
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = tracker.currency
            self._attr_suggested_display_precision = 2
            self._attr_icon = "mdi:cash"
        else:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_native_unit_of_measurement = "kWh"
            self._attr_suggested_display_precision = 4

    def _report(self) -> dict[str, Any] | None:
        # Printer status owns the job boundary. Retain the completed job on the
        # current display until a new job starts; this does not keep it active.
        current = self.description.current and self.tracker.ledger.active is not None
        return self.tracker.report(current)

    @property
    def native_unit_of_measurement(self) -> str:
        if self.description.monetary:
            report = self._report()
            return report["currency"] if report else self.tracker.currency
        return "kWh"

    @property
    def native_value(self) -> float | None:
        report = self._report()
        if report is None:
            return None
        if (
            self.description.current
            and self.tracker.ledger.active is not None
            and self.tracker.energy_error
            and self.description.field == "energy_kwh"
        ):
            return None
        if self.description.field in {"energy_kwh", "electricity_cost"}:
            if self.description.field == "energy_kwh" and set(report["flags"]) & INCOMPLETE:
                return None
        return report[self.description.field]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        report = self._report()
        return {"entry_id": self.tracker.entry.entry_id, **(report or {})}


class TrackingStatus(BaseSensor):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [
        "waiting_for_energy_sensor",
        "price_error",
        "energy_error",
        "idle",
        "prepare",
        "running",
        "pause",
        "finished",
        "finished_pending_energy",
        "incomplete",
    ]

    def __init__(self, tracker: PrintCostTracker) -> None:
        super().__init__(tracker, "tracking_status")

    @property
    def native_value(self) -> str:
        if not self.tracker.settings.get(CONF_ENERGY):
            return "waiting_for_energy_sensor"
        if self.tracker.energy_error:
            return "energy_error"
        if self.tracker.price_error:
            return "price_error"
        current = self.tracker.report(True)
        if current and current["quality"] == "incomplete":
            return "incomplete"
        if current:
            return current["status"]
        last = self.tracker.report(False)
        if last:
            if last["cost_status"] == "incomplete":
                return "incomplete"
            return "finished" if last["energy_settled"] else "finished_pending_energy"
        return "idle"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "entry_id": self.tracker.entry.entry_id,
            "price_error": self.tracker.price_error,
            "energy_error": self.tracker.energy_error,
            "history_count": len(self.tracker.ledger.history),
            "energy_entity": self.tracker.settings.get(CONF_ENERGY) or None,
            "currency": self.tracker.currency,
        }
