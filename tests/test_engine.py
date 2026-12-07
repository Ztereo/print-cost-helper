"""Financially meaningful scenarios, runnable with only the Python standard library."""

import json
import unittest
from decimal import Decimal as D

from support import engine


class AccountingTests(unittest.TestCase):
    def test_fractional_meter_timestamps_do_not_invent_unpriced_energy(self):
        base = 1796670000
        start = base + 3540.000011
        end = base + 3660.000017
        ledger = engine.Ledger()
        ledger.set_rates(
            [
                engine.Rate(base, base + 3600, D("2")),
                engine.Rate(base + 3600, base + 7200, D("3")),
            ]
        )
        ledger.sample(start, 10)
        ledger.status("running", start, 110, currency="DKK")
        ledger.metadata(grams="29.13")
        ledger.sample(end, "10.01")
        self.assertEqual(ledger.active.unpriced_kwh, D("0"))
        self.assertEqual(ledger.report(ledger.active, end)["quality"], "estimate")
        self.assertIsNotNone(ledger.report(ledger.active, end)["total_cost"])

    def test_fractional_meter_timestamps_keep_real_tariff_gaps_visible(self):
        base = 1796670000
        start = base + 3540.000011
        end = base + 3660.000017
        ledger = engine.Ledger()
        ledger.set_rates(
            [
                engine.Rate(base, base + 3600, D("2")),
                engine.Rate(base + 3600.01, base + 7200, D("3")),
            ]
        )
        ledger.sample(start, 10)
        ledger.status("running", start, 110)
        ledger.sample(end, "10.01")
        self.assertGreater(ledger.active.unpriced_kwh, D("0"))
        self.assertEqual(ledger.report(ledger.active, end)["quality"], "incomplete")
        self.assertIsNone(ledger.report(ledger.active, end)["electricity_cost"])

    def test_legacy_roundoff_residual_is_repaired_on_restore(self):
        ledger = self.ledger()
        ledger.status("running", 0, 110)
        ledger.metadata(grams="29.13")
        ledger.sample(10, "10.12")
        job = ledger.status("finish", 10, 110)
        stored = ledger.dump()
        stored.pop("calculation_version", None)
        stored["history"][0]["unpriced_kwh"] = "3.194300518511559e-19"
        restored = engine.Ledger.restore(stored)
        report = restored.report(restored.last, 20)
        self.assertEqual(restored.last.id, job.id)
        self.assertEqual(restored.last.energy_kwh, job.energy_kwh)
        self.assertEqual(restored.last.electricity_cost, job.electricity_cost)
        self.assertEqual(restored.last.unpriced_kwh, D("0"))
        self.assertEqual(report["quality"], "estimate")
        self.assertAlmostEqual(report["total_cost"], 3.4443)

    def test_legacy_real_unpriced_energy_is_not_erased(self):
        ledger = self.ledger()
        ledger.status("running", 0, 110)
        stored = ledger.dump()
        stored.pop("calculation_version", None)
        stored["active"]["unpriced_kwh"] = "0.000001"
        restored = engine.Ledger.restore(stored)
        self.assertEqual(restored.active.unpriced_kwh, D("0.000001"))
        self.assertIsNone(restored.report(restored.active, 10)["electricity_cost"])

    def test_current_version_never_erases_real_small_unpriced_energy(self):
        ledger = self.ledger()
        ledger.status("running", 0, 110)
        ledger.active.unpriced_kwh = D("1e-13")
        restored = engine.Ledger.restore(ledger.dump())
        self.assertEqual(restored.active.unpriced_kwh, D("1e-13"))
        self.assertEqual(restored.report(restored.active, 10)["quality"], "incomplete")

    def ledger(self, rate="2"):
        ledger = engine.Ledger()
        ledger.set_rates([engine.Rate(0, 100000, D(rate))])
        ledger.sample(0, 10)
        return ledger

    def test_two_price_periods(self):
        ledger = engine.Ledger()
        ledger.set_rates([engine.Rate(0, 3600, D("2")), engine.Rate(3600, 7200, D("4"))])
        ledger.sample(0, 10)
        ledger.status("prepare", 0, 200)
        ledger.metadata("Test", 150)
        ledger.sample(3600, "10.5")
        ledger.sample(7200, "10.75")
        job = ledger.status("finish", 7200, 200)
        report = ledger.report(job, 7200)
        self.assertEqual(report["energy_kwh"], 0.75)
        self.assertEqual(report["electricity_cost"], 2)
        self.assertEqual(report["filament_cost"], 30)
        self.assertEqual(report["total_cost"], 32)

    def test_idle_energy_is_excluded(self):
        ledger = self.ledger()
        ledger.sample(60, "10.1")
        ledger.status("running", 60, 200)
        ledger.sample(120, "10.3")
        job = ledger.status("finish", 120, 200)
        ledger.sample(180, "10.7")
        self.assertEqual(job.energy_kwh, D("0.2"))

    def test_start_boundary_is_proportional(self):
        ledger = self.ledger()
        ledger.status("running", 50, 200)
        ledger.sample(100, "10.1")
        self.assertEqual(ledger.active.energy_kwh, D("0.05"))
        self.assertIn("job_boundary_interpolated", ledger.active.flags)

    def test_end_boundary_shows_provisional_cost_until_next_real_report(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        ledger.metadata(grams=10)
        ledger.sample(100, "10.1")
        job = ledger.status("finish", 150, 200)
        provisional = ledger.report(job, 150)
        self.assertAlmostEqual(provisional["total_cost"], 2.2)
        self.assertEqual(provisional["cost_status"], "pending_energy")
        self.assertFalse(provisional["energy_settled"])
        ledger.sample(200, "10.2")
        self.assertEqual(job.energy_kwh, D("0.15"))
        self.assertAlmostEqual(ledger.report(job, 200)["total_cost"], 2.3)
        self.assertEqual(ledger.report(job, 200)["cost_status"], "settled")

    def test_provisional_cost_does_not_hide_missing_measurements(self):
        for flag in engine.INCOMPLETE:
            with self.subTest(flag=flag):
                ledger = self.ledger()
                ledger.status("running", 0, 200)
                ledger.metadata(grams=10)
                ledger.sample(100, "10.1")
                job = ledger.status("finish", 150, 200)
                job.flags.add(flag)
                report = ledger.report(job, 150)
                self.assertIsNone(report["total_cost"])
                self.assertEqual(report["cost_status"], "incomplete")

    def test_no_power_from_gap_between_two_prints(self):
        ledger = self.ledger()
        ledger.status("running", 10, 200)
        first = ledger.status("finish", 20, 200)
        ledger.status("running", 40, 200)
        second = ledger.status("finish", 60, 200)
        ledger.sample(100, "11")
        self.assertEqual(first.energy_kwh, D("0.1"))
        self.assertEqual(second.energy_kwh, D("0.2"))

    def test_pause_is_one_job_and_its_power_is_counted(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        identifier = ledger.active.id
        ledger.status("pause", 10, 200)
        ledger.sample(20, "10.1")
        ledger.status("running", 30, 200)
        ledger.sample(40, "10.2")
        self.assertEqual(ledger.active.id, identifier)
        self.assertEqual(ledger.active.energy_kwh, D("0.2"))
        self.assertEqual(ledger.history, [])

    def test_tariff_boundary_interpolates_meter_interval(self):
        ledger = engine.Ledger()
        ledger.set_rates([engine.Rate(0, 50, D("2")), engine.Rate(50, 100, D("4"))])
        ledger.sample(0, 0)
        ledger.status("running", 0, 200)
        ledger.sample(100, 1)
        self.assertEqual(ledger.active.electricity_cost, D("3"))
        self.assertIn("tariff_boundary_interpolated", ledger.active.flags)

    def test_negative_and_zero_prices_are_valid(self):
        for price, expected in (("-2", "-1"), ("0", "0")):
            ledger = self.ledger(price)
            ledger.status("running", 0, 200)
            ledger.sample(100, "10.5")
            self.assertEqual(ledger.active.electricity_cost, D(expected))

    def test_missing_prices_are_not_free(self):
        ledger = engine.Ledger()
        ledger.sample(0, 0)
        ledger.status("running", 0, 200)
        ledger.metadata(grams=10)
        ledger.sample(100, 1)
        report = ledger.report(ledger.active, 100)
        self.assertEqual(report["unpriced_kwh"], 1)
        self.assertIsNone(report["electricity_cost"])
        self.assertIsNone(report["total_cost"])

    def test_price_gap_only_marks_energy_within_gap(self):
        ledger = engine.Ledger()
        ledger.set_rates([engine.Rate(0, 20, D("2")), engine.Rate(40, 100, D("4"))])
        ledger.sample(0, 0)
        ledger.status("running", 0, 200)
        ledger.sample(100, 1)
        self.assertEqual(ledger.active.unpriced_kwh, D("0.2"))
        self.assertEqual(ledger.active.electricity_cost, D("2.8"))

    def test_missing_price_without_energy_does_not_add_missing_cost(self):
        ledger = engine.Ledger()
        ledger.sample(0, 0)
        ledger.status("running", 0, 200)
        ledger.sample(60, 0)
        self.assertEqual(ledger.active.unpriced_kwh, D("0"))

    def test_meter_reset_does_not_add_negative_or_invented_energy(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        ledger.sample(10, "10.1")
        ledger.sample(20, "0.02")
        ledger.sample(30, "0.05")
        self.assertEqual(ledger.active.energy_kwh, D("0.13"))
        self.assertIn("meter_reset", ledger.active.flags)
        self.assertIsNone(ledger.report(ledger.active, 30)["total_cost"])

    def test_reset_during_idle_does_not_taint_future_print(self):
        ledger = self.ledger()
        ledger.sample(10, 0)
        ledger.status("running", 20, 200)
        ledger.sample(30, "0.1")
        self.assertNotIn("meter_reset", ledger.active.flags)

    def test_duplicate_and_old_samples_never_double_count(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        ledger.sample(10, "10.1")
        ledger.sample(10, "10.1")
        ledger.sample(5, "10.05")
        ledger.sample(20, "10.2")
        self.assertEqual(ledger.active.energy_kwh, D("0.2"))

    def test_missing_meter_at_start_remains_visible(self):
        ledger = engine.Ledger()
        ledger.status("running", 0, 200)
        ledger.sample(10, 10)
        ledger.sample(20, "10.1")
        self.assertIn("missing_meter_at_start", ledger.active.flags)
        self.assertIsNone(ledger.report(ledger.active, 20)["electricity_cost"])

    def test_failed_print_requires_actual_filament_weight(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        ledger.metadata(grams=100)
        ledger.sample(10, "10.1")
        job = ledger.status("failed", 10, 200)
        self.assertIsNone(job.filament_cost)
        ledger.correct_filament(job.id, 20)
        self.assertEqual(job.filament_cost, D("4"))
        self.assertAlmostEqual(ledger.report(job, 10)["total_cost"], 4.2)

    def test_manual_zero_grams_is_valid(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        ledger.metadata(grams=100)
        ledger.correct_filament(ledger.active.id, 0)
        self.assertEqual(ledger.active.filament_cost, D("0"))

    def test_manual_weight_and_weighted_ams_rate(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        ledger.correct_filament(ledger.active.id, 100, 250)
        self.assertEqual(ledger.active.filament_cost, D("25"))

    def test_filament_rate_is_snapshotted_for_each_job(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        ledger.metadata(grams=100)
        ledger.status("pause", 10, 500)
        self.assertEqual(ledger.active.filament_cost, D("20"))

    def test_unknown_status_is_not_an_end(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        ledger.status("unavailable", 10, 200)
        self.assertIsNotNone(ledger.active)
        self.assertIn("status_gap", ledger.active.flags)

    def test_idle_end_is_uncertain(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        job = ledger.status("idle", 10, 200)
        self.assertEqual(job.status, "interrupted")
        self.assertIn("unconfirmed_end", job.flags)

    def test_repeated_finish_does_not_duplicate_job(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200)
        ledger.status("finish", 10, 200)
        ledger.status("finish", 20, 200)
        self.assertEqual(len(ledger.history), 1)

    def test_no_early_rounding(self):
        ledger = self.ledger("0.333333")
        ledger.status("running", 0, 200)
        ledger.sample(10, "10.000001")
        ledger.sample(20, "10.000002")
        self.assertEqual(ledger.active.electricity_cost, D("0.000000666666"))

    def test_json_roundtrip_and_resume_has_no_double_count(self):
        ledger = self.ledger()
        ledger.status("prepare", 0, 200)
        ledger.metadata("Benchy", 15)
        ledger.sample(10, "10.1")
        restored = engine.Ledger.restore(json.loads(json.dumps(ledger.dump())))
        restored.sample(10, "10.1")
        restored.sample(20, "10.2")
        self.assertEqual(restored.active.energy_kwh, D("0.2"))
        self.assertEqual(restored.active.name, "Benchy")

    def test_history_is_bounded_but_pending_jobs_are_preserved(self):
        ledger = self.ledger()
        for index in range(110):
            ledger.status("running", index * 10, 200)
            ledger.sample(index * 10 + 5, 10 + index)
            ledger.status("finish", index * 10 + 5, 200)
        self.assertEqual(len(ledger.history), 100)
        ledger.status("running", 2000, 200)
        ledger.status("finish", 2010, 200)
        self.assertEqual(len(ledger.history), 101)

    def test_overlapping_rates_are_rejected_atomically(self):
        ledger = engine.Ledger()
        ledger.set_rates([engine.Rate(0, 100, D("2"))])
        with self.assertRaises(ValueError):
            ledger.set_rates([engine.Rate(50, 150, D("3"))])
        self.assertEqual(len(ledger.rates), 1)

    def test_invalid_numbers_are_rejected(self):
        for value in (None, "unknown", "unavailable", "NaN", "Infinity", True, -1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                engine.decimal(value, nonnegative=True)

    def test_unknown_print_correction_is_rejected(self):
        with self.assertRaises(ValueError):
            self.ledger().correct_filament("missing", 10)

    def test_history_preserves_each_jobs_currency(self):
        ledger = self.ledger()
        ledger.status("running", 0, 200, currency="DKK")
        first = ledger.status("finish", 10, 200)
        ledger.sample(10, 10)
        ledger.status(
            "running", 20, 30, currency="EUR", source_currency="DKK", exchange_rate="0.125"
        )
        self.assertEqual(ledger.report(first, 30)["currency"], "DKK")
        self.assertEqual(ledger.report(ledger.active, 30)["currency"], "EUR")
        restored = engine.Ledger.restore(ledger.dump())
        self.assertEqual(restored.active.exchange_rate, D("0.125"))
