"""Connect Home Assistant entity events to the accounting engine."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CURRENCY,
    CONF_ENERGY,
    CONF_EXCHANGE_RATE,
    CONF_FILAMENT,
    CONF_PRICE,
    CONF_STATUS,
    CONF_TASK,
    CONF_WEIGHT,
    DEFAULT_CURRENCY,
    DOMAIN,
)
from .engine import Ledger
from .prices import energy_kwh, grams, parse_rates, source_currency


class PrintCostTracker:
    """One local ledger per printer, with no network or printer control."""

    def __init__(self, hass: HomeAssistant, entry: Any) -> None:
        self.hass = hass
        self.entry = entry
        self.settings = {**entry.data, **entry.options}
        self.settings.setdefault(CONF_CURRENCY, DEFAULT_CURRENCY)
        self.currency = self.settings[CONF_CURRENCY]
        self.price_source_currency = self.currency
        self.exchange_rate = 1
        self.ledger = Ledger()
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.listeners: set[Callable[[], None]] = set()
        self._unsubscribers: list[Callable[[], None]] = []
        self._settled_notified: set[str] = set()
        self.price_error: str | None = None
        self.energy_error: str | None = None
        self._armed = False

    async def async_start(self) -> None:
        stored = await self.store.async_load()
        if stored:
            self.ledger = Ledger.restore(stored["ledger"])
            self._settled_notified = set(stored.get("settled_notified", []))
            if stored.get("pricing_signature") != self._pricing_signature():
                # Cached amounts must never be interpreted in a new currency.
                self.ledger.rates = []
            else:
                self.price_source_currency = stored.get("price_source_currency", self.currency)
                self.exchange_rate = stored.get("exchange_rate", 1)
            if stored.get("energy_entity") != self.settings.get(CONF_ENERGY):
                self.ledger.meter_at = self.ledger.meter_kwh = None
            if self.ledger.active:
                # Cumulative energy survives restart, but status boundaries during
                # downtime cannot be proven without a separate historical source.
                self.ledger.active.flags.add("monitoring_gap")
        now = dt_util.utcnow().timestamp()
        self._refresh_price()
        self._refresh_energy()
        status = self.hass.states.get(self.settings[CONF_STATUS])
        self._armed = bool(status and status.state.lower() in {"idle", "finish", "failed"})
        previous_active = self.ledger.active
        if previous_active:
            self._refresh_metadata()
        if status:
            self._apply_status(status.state, now)
        if self.ledger.active:
            if previous_active is None:
                self.ledger.active.flags.add("monitoring_gap")
            self._refresh_metadata()
        entities = [
            self.settings[key]
            for key in (CONF_STATUS, CONF_WEIGHT, CONF_TASK, CONF_ENERGY, CONF_PRICE)
            if self.settings.get(key)
        ]
        self._unsubscribers = [
            async_track_state_change_event(self.hass, entities, self._state_changed),
            async_track_time_interval(self.hass, self._tick, timedelta(seconds=15)),
        ]
        self._publish()

    @callback
    def _refresh_price(self, state: Any = None) -> None:
        state = state or self.hass.states.get(self.settings[CONF_PRICE])
        try:
            if state is None:
                raise ValueError("Electricity price sensor is missing")
            # Cached, timestamped schedules remain useful even if the current
            # source state is unavailable. Forecast attributes are never used.
            attrs = dict(state.attributes)
            self.ledger.set_rates(
                parse_rates(attrs, self.currency, self.settings.get(CONF_EXCHANGE_RATE))
            )
            self.price_source_currency = source_currency(attrs)
            self.exchange_rate = (
                1
                if self.price_source_currency == self.currency
                else self.settings[CONF_EXCHANGE_RATE]
            )
            self.price_error = None
        except (ValueError, TypeError, KeyError) as exc:
            self.price_error = str(exc)

    @callback
    def _refresh_energy(self, state: Any = None, cutoff: float | None = None) -> None:
        entity_id = self.settings.get(CONF_ENERGY)
        if not entity_id:
            self.energy_error = "No cumulative energy sensor selected"
            return
        state = state or self.hass.states.get(entity_id)
        try:
            if state is None:
                raise ValueError("Energy sensor is missing")
            value = energy_kwh(state.state, state.attributes.get("unit_of_measurement", ""))
            # last_reported also advances for a real report with an unchanged
            # value. Reading an old state on a timer must not invent a sample.
            reported = getattr(state, "last_reported", state.last_updated)
            if cutoff is not None and reported.timestamp() > cutoff:
                return  # Apply an earlier queued job boundary before this sample.
            self.ledger.sample(reported.timestamp(), value)
            self.energy_error = None
        except (ValueError, TypeError, KeyError) as exc:
            self.energy_error = str(exc)

    @callback
    def _refresh_metadata(self) -> None:
        weight = self.hass.states.get(self.settings[CONF_WEIGHT])
        task = self.hass.states.get(self.settings.get(CONF_TASK, ""))
        name = task.state if task and task.state not in {"unknown", "unavailable"} else None
        mass = None
        if weight:
            try:
                mass = grams(weight.state, weight.attributes.get("unit_of_measurement", ""))
            except (ValueError, TypeError):
                pass
        self.ledger.metadata(name, mass)

    @callback
    def _state_changed(self, event: Any) -> None:
        entity_id = event.data["entity_id"]
        state = event.data.get("new_state")
        now = event.time_fired.timestamp()
        if entity_id == self.settings[CONF_PRICE]:
            self._refresh_price(state)
        # First consume the latest meter reading at its own timestamp. A status
        # event usually happens after that reading, even when the plug is slow.
        self._refresh_energy(
            state if entity_id == self.settings.get(CONF_ENERGY) else None,
            cutoff=now if entity_id == self.settings[CONF_STATUS] else None,
        )
        if entity_id == self.settings[CONF_STATUS]:
            self._refresh_metadata()
            raw_status = state.state.lower() if state else "unavailable"
            was_active = self.ledger.active is not None
            finished = self._apply_status(raw_status, now)
            if self.ledger.active and not was_active and not self._armed:
                self.ledger.active.flags.add("monitoring_gap")
            if raw_status in {"idle", "finish", "failed"}:
                self._armed = True
            elif raw_status in {"offline", "unknown", "unavailable"}:
                self._armed = False
            self._refresh_metadata()
            self._refresh_energy()
            if finished:
                self.hass.bus.async_fire(
                    f"{DOMAIN}_job_finished",
                    {
                        "entry_id": self.entry.entry_id,
                        **self.ledger.report(finished, now),
                    },
                )
        else:
            self._refresh_metadata()
        self._publish()

    @callback
    def _apply_status(self, status: str, now: float) -> Any:
        return self.ledger.status(
            status,
            now,
            self.settings[CONF_FILAMENT],
            currency=self.currency,
            source_currency=self.price_source_currency,
            exchange_rate=self.exchange_rate,
        )

    @callback
    def _tick(self, now: Any) -> None:
        self._refresh_energy()
        self._publish()

    @callback
    def _publish(self) -> None:
        now = dt_util.utcnow().timestamp()
        for job in self.ledger.history:
            report = self.ledger.report(job, now)
            if report["energy_settled"] and job.id not in self._settled_notified:
                self._settled_notified.add(job.id)
                self.hass.bus.async_fire(
                    f"{DOMAIN}_job_settled", {"entry_id": self.entry.entry_id, **report}
                )
        kept_ids = {job.id for job in self.ledger.jobs()}
        self._settled_notified.intersection_update(kept_ids)
        for listener in tuple(self.listeners):
            listener()
        self.store.async_delay_save(self._dump, 5)

    def _dump(self) -> dict[str, Any]:
        return {
            "ledger": self.ledger.dump(),
            "energy_entity": self.settings.get(CONF_ENERGY),
            "settled_notified": sorted(self._settled_notified),
            "pricing_signature": self._pricing_signature(),
            "price_source_currency": self.price_source_currency,
            "exchange_rate": self.exchange_rate,
        }

    def _pricing_signature(self) -> dict[str, Any]:
        return {
            "entity": self.settings[CONF_PRICE],
            "currency": self.currency,
            "exchange_rate": str(self.settings.get(CONF_EXCHANGE_RATE)),
        }

    @callback
    def subscribe(self, listener: Callable[[], None]) -> Callable[[], None]:
        self.listeners.add(listener)
        return lambda: self.listeners.discard(listener)

    def report(self, current: bool) -> dict[str, Any] | None:
        job = self.ledger.active if current else self.ledger.last
        if job is None:
            return None
        report = self.ledger.report(job, dt_util.utcnow().timestamp())
        if current and self.energy_error:
            report["flags"] = sorted(set(report["flags"]) | {"energy_source_unavailable"})
            report["quality"] = "incomplete"
            report["cost_status"] = "incomplete"
            report["total_cost"] = report["electricity_cost"] = None
        return report

    async def async_correct_filament(self, job_id: str, mass: Any, price: Any = None) -> None:
        self.ledger.correct_filament(job_id, mass, price)
        self._publish()
        await self.store.async_save(self._dump())

    async def async_close(self) -> None:
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()
        await self.store.async_save(self._dump())
