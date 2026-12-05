import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

from support import prices


def parse_test_rates(attributes, *, currency="DKK", exchange_rate=None):
    # These fixtures describe a Danish source. The production parser requires
    # an explicit target currency; the UI supplies the user's selection.
    return prices.parse_rates(attributes, currency, exchange_rate)


class PriceTests(unittest.TestCase):
    def attributes(self, records=None, **extra):
        return {
            "unit_of_measurement": "DKK/kWh",
            "currency": "DKK",
            "raw_today": records
            or [
                {"hour": "2026-11-26T00:00:00+01:00", "price": 2},
                {"hour": "2026-11-26T01:00:00+01:00", "price": 4},
            ],
            **extra,
        }

    def test_hourly_schedule(self):
        rates = parse_test_rates(self.attributes())
        self.assertEqual(len(rates), 2)
        self.assertEqual(rates[0].end - rates[0].start, 3600)
        self.assertEqual(rates[0].price, D("2"))

    def test_quarter_hour_schedule(self):
        records = [
            {"hour": f"2026-11-26T00:{minute:02d}:00+01:00", "price": index}
            for index, minute in enumerate((0, 15, 30, 45))
        ]
        rates = parse_test_rates(self.attributes(records))
        self.assertEqual(rates[-1].end - rates[-1].start, 900)

    def test_ore_is_converted_once(self):
        attrs = self.attributes(unit_of_measurement="øre/kWh", use_cent=True)
        self.assertEqual(parse_test_rates(attrs)[0].price, D("0.02"))

    def test_price_per_mwh_and_wh(self):
        for unit, expected in (("DKK/MWh", "0.002"), ("DKK/Wh", "2000")):
            self.assertEqual(
                parse_test_rates(self.attributes(unit_of_measurement=unit))[0].price, D(expected)
            )

    def test_fallback_to_eds_unit_attributes(self):
        attrs = self.attributes(unit_of_measurement="", unit="kWh", use_cent=True)
        self.assertEqual(parse_test_rates(attrs)[0].price, D("0.02"))

    def test_currency_mismatch_is_rejected(self):
        for changes in ({"currency": "EUR"}, {"unit_of_measurement": "EUR/kWh"}):
            with self.assertRaises(ValueError):
                parse_test_rates(self.attributes(**changes))

    def test_summer_time_repeated_hour_keeps_distinct_offsets(self):
        records = [
            {"hour": "2026-10-25T01:00:00+02:00", "price": 1},
            {"hour": "2026-10-25T02:00:00+02:00", "price": 2},
            {"hour": "2026-10-25T02:00:00+01:00", "price": 3},
            {"hour": "2026-10-25T03:00:00+01:00", "price": 4},
        ]
        rates = parse_test_rates(self.attributes(records))
        self.assertEqual(len(rates), 4)
        self.assertTrue(all(rate.end - rate.start == 3600 for rate in rates))
        self.assertEqual(rates[2].start - rates[1].start, 3600)

    def test_summer_time_missing_hour_does_not_create_a_gap(self):
        records = [
            {"hour": "2026-03-29T01:00:00+01:00", "price": 1},
            {"hour": "2026-03-29T03:00:00+02:00", "price": 2},
        ]
        rates = parse_test_rates(self.attributes(records))
        self.assertEqual(rates[0].end, rates[1].start)

    def test_23_and_25_slot_days(self):
        for count in (23, 25):
            date = datetime(2026, 10, 25, tzinfo=timezone.utc)
            records = [
                {"hour": date + timedelta(hours=index), "price": index} for index in range(count)
            ]
            self.assertEqual(len(parse_test_rates(self.attributes(records))), count)

    def test_missing_slot_remains_a_gap(self):
        records = [{"hour": f"2026-11-26T{hour:02d}:00:00+01:00", "price": 2} for hour in (0, 1, 3)]
        rates = parse_test_rates(self.attributes(records))
        self.assertEqual(rates[2].start - rates[1].end, 3600)

    def test_naive_timestamp_is_rejected(self):
        with self.assertRaises(ValueError):
            prices.timestamp("2026-11-26T01:00:00")

    def test_forecast_is_not_used(self):
        attrs = self.attributes()
        attrs["raw_today"] = []
        attrs["forecast"] = self.attributes()["raw_today"]
        with self.assertRaises(ValueError):
            parse_test_rates(attrs)

    def test_tomorrow_requires_valid_flag(self):
        tomorrow = [{"hour": "2026-11-27T00:00:00+01:00", "price": 9}]
        attrs = self.attributes(raw_tomorrow=tomorrow, tomorrow_valid=False)
        self.assertEqual(len(parse_test_rates(attrs)), 2)
        attrs["tomorrow_valid"] = True
        self.assertEqual(len(parse_test_rates(attrs)), 3)

    def test_taxes_and_vat_are_not_added_again(self):
        attrs = self.attributes(tariffs={"additional_tariffs": 42}, current_tariff=42, vat=True)
        self.assertEqual(parse_test_rates(attrs)[0].price, D("2"))

    def test_conflicting_duplicate_price_is_rejected(self):
        attrs = self.attributes()
        attrs["raw_today"].append({**attrs["raw_today"][0], "price": 99})
        with self.assertRaises(ValueError):
            parse_test_rates(attrs)

    def test_energy_conversion(self):
        self.assertEqual(prices.energy_kwh(250, "Wh"), D("0.25"))
        self.assertEqual(prices.energy_kwh(1, "MWh"), D("1000"))
        with self.assertRaises(ValueError):
            prices.energy_kwh(250, "W")

    def test_filament_conversion(self):
        self.assertEqual(prices.grams("0.25", "kg"), D("250"))
        self.assertEqual(prices.grams("15.5", "g"), D("15.5"))
        with self.assertRaises(ValueError):
            prices.grams(15, "m")

    def test_dkk_to_eur_requires_an_explicit_exchange_rate(self):
        with self.assertRaises(ValueError):
            parse_test_rates(self.attributes(), currency="EUR")
        converted = parse_test_rates(self.attributes(), currency="EUR", exchange_rate="0.125")
        self.assertEqual(converted[0].price, D("0.25"))

    def test_same_currency_never_applies_exchange_rate_again(self):
        rates = parse_test_rates(self.attributes(), currency="DKK", exchange_rate="0.125")
        self.assertEqual(rates[0].price, D("2"))

    def test_euro_cent_is_normalized_once(self):
        attrs = self.attributes(unit_of_measurement="cent/kWh", currency="EUR", use_cent=True)
        self.assertEqual(parse_test_rates(attrs, currency="EUR")[0].price, D("0.02"))

    def test_invalid_cross_currency_rate_is_rejected(self):
        for rate in (None, 0, -1, "NaN", "Infinity"):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                parse_test_rates(self.attributes(), currency="EUR", exchange_rate=rate)
