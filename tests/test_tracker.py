"""Adapter scenarios with a small host double, not a real HA installation."""

import copy
import importlib
import sys
import types
import unittest
from datetime import datetime, timezone

from support import PACKAGE


def date(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc)


class FakeClock:
    now = 0


class FakeStore:
    def __init__(self, hass, version, key):
        self.hass, self.key = hass, key

    async def async_load(self):
        return copy.deepcopy(self.hass.storage.get(self.key))

    def async_delay_save(self, provider, delay):
        self.provider = provider

    async def async_save(self, data):
        self.hass.storage[self.key] = copy.deepcopy(data)


def install_host_double():
    names = [
        "homeassistant",
        "homeassistant.core",
        "homeassistant.helpers",
        "homeassistant.helpers.event",
        "homeassistant.helpers.storage",
        "homeassistant.util",
        "homeassistant.util.dt",
    ]
    for name in names:
        sys.modules[name] = types.ModuleType(name)
    sys.modules["homeassistant.core"].HomeAssistant = object
    sys.modules["homeassistant.core"].callback = lambda fn: fn
    events = sys.modules["homeassistant.helpers.event"]
    events.async_track_state_change_event = lambda *args: lambda: None
    events.async_track_time_interval = lambda *args: lambda: None
    sys.modules["homeassistant.helpers.storage"].Store = FakeStore
    sys.modules["homeassistant.util.dt"].utcnow = lambda: date(FakeClock.now)


install_host_double()
tracker_module = importlib.import_module(f"{PACKAGE}.tracker")


class State:
    def __init__(self, value, at, **attrs):
        self.state = str(value)
        self.last_updated = self.last_reported = date(at)
        self.attributes = attrs


class FakeHass:
    def __init__(self):
        self.states = {}
        self.storage = {}
        self.events = []
        self.bus = types.SimpleNamespace(
            async_fire=lambda name, data: self.events.append((name, data))
        )


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def create_tracker(self, energy=True, currency="DKK", exchange_rate=None):
        FakeClock.now = 0
        self.hass = FakeHass()
        settings = {
            "status_entity": "sensor.a1_print_status",
            "weight_entity": "sensor.a1_print_weight",
            "task_entity": "sensor.a1_task_name",
            "price_entity": "sensor.electricity_price",
            "filament_price_kg": 200,
            "currency": currency,
        }
        if exchange_rate is not None:
            settings["exchange_rate"] = exchange_rate
        if energy:
            settings["energy_entity"] = "sensor.plug_energy"
        self.entry = types.SimpleNamespace(
            data=settings, options={}, entry_id="test-entry", title="A1 Printpris"
        )
        self.hass.states.update(
            {
                settings["status_entity"]: State("idle", 0),
                settings["weight_entity"]: State(100, 0, unit_of_measurement="g"),
                settings["task_entity"]: State("Benchy", 0),
                settings["price_entity"]: State(
                    2,
                    0,
                    unit_of_measurement="DKK/kWh",
                    currency="DKK",
                    raw_today=[
                        {"hour": date(0), "price": 2},
                        {"hour": date(3600), "price": 4},
                    ],
                ),
                "sensor.plug_energy": State(10, 0, unit_of_measurement="kWh"),
            }
        )
        self.tracker = tracker_module.PrintCostTracker(self.hass, self.entry)
        await self.tracker.async_start()
        return self.tracker

    def change(self, entity_id, value, at, **attrs):
        FakeClock.now = at
        state = State(value, at, **attrs)
        self.hass.states[entity_id] = state
        event = types.SimpleNamespace(
            data={"entity_id": entity_id, "new_state": state}, time_fired=date(at)
        )
        self.tracker._state_changed(event)

    async def test_optional_plug_can_be_added_later(self):
        tracker = await self.create_tracker(energy=False)
        self.assertIn("No cumulative", tracker.energy_error)
        self.change("sensor.a1_print_status", "prepare", 10)
        self.assertIsNone(tracker.report(True)["total_cost"])
        self.assertEqual(tracker.report(True)["filament_cost"], 20)

    async def test_job_lifecycle_and_trailing_meter_report(self):
        tracker = await self.create_tracker()
        self.change("sensor.a1_print_status", "prepare", 10)
        self.change("sensor.plug_energy", 10.1, 110, unit_of_measurement="kWh")
        running_total = tracker.report(True)["total_cost"]
        self.change("sensor.a1_print_status", "finish", 160)
        self.assertEqual(tracker.report(False)["total_cost"], running_total)
        self.assertEqual(tracker.report(False)["cost_status"], "pending_energy")
        self.assertIsNone(tracker.report(True))
        self.change("sensor.plug_energy", 10.2, 210, unit_of_measurement="kWh")
        report = tracker.report(False)
        self.assertAlmostEqual(report["energy_kwh"], 0.1 * 100 / 110 + 0.05)
        self.assertEqual(report["task_name"], "Benchy")
        self.assertEqual([name for name, _ in self.hass.events].count("print_cost_job_finished"), 1)
        self.assertEqual([name for name, _ in self.hass.events].count("print_cost_job_settled"), 1)
        tracker._tick(date(220))
        self.assertEqual([name for name, _ in self.hass.events].count("print_cost_job_settled"), 1)

    async def test_timer_does_not_create_meter_samples(self):
        tracker = await self.create_tracker()
        self.change("sensor.a1_print_status", "running", 10)
        FakeClock.now = 20
        tracker._tick(date(20))
        self.assertEqual(tracker.ledger.meter_at, 0)
        self.assertEqual(tracker.report(True)["energy_kwh"], 0)

    async def test_same_value_real_report_settles_print(self):
        tracker = await self.create_tracker()
        self.change("sensor.a1_print_status", "running", 10)
        self.change("sensor.a1_print_status", "finish", 20)
        self.hass.states["sensor.plug_energy"].last_reported = date(30)
        FakeClock.now = 30
        tracker._tick(date(30))
        self.assertEqual(tracker.report(False)["total_cost"], 20)

    async def test_queued_status_boundary_precedes_later_meter_snapshot(self):
        tracker = await self.create_tracker()
        self.hass.states["sensor.plug_energy"] = State(10.1, 20, unit_of_measurement="kWh")
        self.change("sensor.a1_print_status", "running", 10)
        self.assertAlmostEqual(tracker.report(True)["energy_kwh"], 0.05)

    async def test_invalid_meter_is_not_treated_as_zero(self):
        tracker = await self.create_tracker()
        self.change("sensor.a1_print_status", "running", 10)
        self.change("sensor.plug_energy", "unavailable", 20, unit_of_measurement="kWh")
        self.assertIsNotNone(tracker.energy_error)
        self.assertEqual(tracker.ledger.meter_kwh, 10)
        self.change("sensor.plug_energy", 10.1, 30, unit_of_measurement="kWh")
        self.assertIsNone(tracker.energy_error)
        self.assertNotIn("meter_reset", tracker.ledger.active.flags)

    async def test_restart_preserves_money_but_marks_status_gap(self):
        tracker = await self.create_tracker()
        self.change("sensor.a1_print_status", "running", 10)
        self.change("sensor.plug_energy", 10.1, 20, unit_of_measurement="kWh")
        job_id = tracker.ledger.active.id
        await tracker.async_close()
        FakeClock.now = 30
        restored = tracker_module.PrintCostTracker(self.hass, self.entry)
        await restored.async_start()
        self.assertEqual(restored.ledger.active.id, job_id)
        self.assertEqual(restored.ledger.active.energy_kwh, tracker.ledger.active.energy_kwh)
        self.assertIn("monitoring_gap", restored.report(True)["flags"])

    async def test_correction_is_persisted_and_does_not_reprice_power(self):
        tracker = await self.create_tracker()
        self.change("sensor.a1_print_status", "running", 10)
        self.change("sensor.plug_energy", 10.1, 20, unit_of_measurement="kWh")
        old_power = tracker.report(True)["electricity_cost"]
        await tracker.async_correct_filament(tracker.ledger.active.id, 50, 300)
        self.assertEqual(tracker.report(True)["filament_cost"], 15)
        self.assertEqual(tracker.report(True)["electricity_cost"], old_power)
        self.assertTrue(self.hass.storage)

    async def test_first_active_observation_after_startup_is_incomplete(self):
        tracker = await self.create_tracker()
        self.change("sensor.a1_print_status", "unavailable", 1)
        self.change("sensor.a1_print_status", "running", 10)
        self.assertIn("monitoring_gap", tracker.report(True)["flags"])
        self.assertIsNone(tracker.report(True)["total_cost"])

    async def test_transient_meter_outage_hides_live_total_then_recovers(self):
        tracker = await self.create_tracker()
        self.change("sensor.a1_print_status", "running", 10)
        self.change("sensor.plug_energy", "unavailable", 20, unit_of_measurement="kWh")
        self.assertIsNone(tracker.report(True)["total_cost"])
        self.change("sensor.plug_energy", 10.1, 30, unit_of_measurement="kWh")
        self.assertIsNotNone(tracker.report(True)["total_cost"])

    async def test_cross_currency_cost_has_auditable_rate(self):
        tracker = await self.create_tracker(currency="EUR", exchange_rate="0.125")
        self.change("sensor.a1_print_status", "running", 0)
        self.change("sensor.plug_energy", 10.5, 60, unit_of_measurement="kWh")
        report = tracker.report(True)
        self.assertEqual(report["currency"], "EUR")
        self.assertEqual(report["source_currency"], "DKK")
        self.assertEqual(report["exchange_rate"], 0.125)
        self.assertEqual(report["electricity_cost"], 0.125)

    async def test_default_currency_is_eur(self):
        await self.create_tracker()
        del self.entry.data["currency"]
        self.entry.data["exchange_rate"] = "0.125"
        new_tracker = tracker_module.PrintCostTracker(self.hass, self.entry)
        await new_tracker.async_start()
        self.assertEqual(new_tracker.currency, "EUR")

    async def test_currency_change_discards_old_currency_price_cache(self):
        tracker = await self.create_tracker()
        from decimal import Decimal

        from support import engine

        tracker.ledger.set_rates([engine.Rate(10000, 13600, Decimal("20"))])
        await tracker.async_close()
        self.entry.data.update(currency="EUR", exchange_rate="0.125")
        restored = tracker_module.PrintCostTracker(self.hass, self.entry)
        await restored.async_start()
        self.assertNotIn(10000, [rate.start for rate in restored.ledger.rates])
        self.assertEqual(restored.ledger.rates[0].price, Decimal("0.25"))
