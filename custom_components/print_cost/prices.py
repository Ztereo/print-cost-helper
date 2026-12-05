"""Parse timestamped schedules from electricity price entities."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from .const import CURRENCIES
from .engine import Rate, decimal


def energy_kwh(value: Any, unit: str) -> Decimal:
    factors = {"wh": Decimal("0.001"), "kwh": Decimal("1"), "mwh": Decimal("1000")}
    factor = factors.get(unit.strip().lower())
    if factor is None:
        raise ValueError("Energy sensor must use Wh, kWh or MWh, not W")
    return decimal(value, nonnegative=True) * factor


def grams(value: Any, unit: str) -> Decimal:
    factors = {"g": Decimal("1"), "kg": Decimal("1000")}
    if unit.strip().lower() not in factors:
        raise ValueError("Print weight must use g or kg")
    return decimal(value, nonnegative=True) * factors[unit.strip().lower()]


def source_currency(attributes: dict[str, Any]) -> str:
    unit = str(attributes.get("unit_of_measurement", "")).replace(" ", "")
    numerator = unit.split("/", 1)[0].upper() if "/" in unit else ""
    inferred = numerator if numerator in CURRENCIES else None
    source = str(attributes.get("currency") or inferred or "").upper()
    if source not in CURRENCIES or (inferred and inferred != source):
        raise ValueError("Missing or conflicting electricity price currency")
    return source


def price_factor(attributes: dict[str, Any], currency: str, exchange_rate: Any = None) -> Decimal:
    """Normalize to target currency/kWh without adding tariffs or VAT twice.

    A manual rate is target currency per ONE source currency unit. It is only
    applied when the source and target currencies differ.
    """
    source = source_currency(attributes)
    if currency not in CURRENCIES:
        raise ValueError("Unsupported accounting currency")
    unit = str(attributes.get("unit_of_measurement", "")).replace(" ", "").lower()
    if "/" in unit:
        numerator, denominator = unit.split("/", 1)
        if numerator == source.lower() or (
            numerator in {"kr", "kr."} and source in {"DKK", "NOK", "SEK"}
        ):
            currency_factor = Decimal("1")
        elif numerator in {"øre", "ore", "oere"} and source in {"DKK", "NOK", "SEK"}:
            currency_factor = Decimal("0.01")
        elif numerator in {"cent", "cents", "¢", "ct"} and source in {
            "EUR",
            "USD",
            "CAD",
            "AUD",
            "NZD",
        }:
            currency_factor = Decimal("0.01")
        else:
            raise ValueError("Unsupported price currency/unit")
    else:
        denominator = str(attributes.get("unit", "")).lower()
        currency_factor = Decimal("0.01") if attributes.get("use_cent") is True else Decimal("1")
    factors = {"wh": Decimal("1000"), "kwh": Decimal("1"), "mwh": Decimal("0.001")}
    if denominator not in factors:
        raise ValueError("Price must be per Wh, kWh or MWh")
    conversion = Decimal("1")
    if source != currency:
        conversion = decimal(exchange_rate, nonnegative=True)
        if conversion == 0:
            raise ValueError("Exchange rate must be greater than zero")
    return currency_factor * factors[denominator] * conversion


def timestamp(value: Any) -> float:
    if isinstance(value, datetime):
        date = value
    elif isinstance(value, str):
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError("Missing price timestamp")
    if date.tzinfo is None:
        raise ValueError("Price timestamps must include a time zone")
    return date.timestamp()


def parse_rates(attributes: dict[str, Any], currency: str, exchange_rate: Any = None) -> list[Rate]:
    """Use explicit UTC offsets, not array indices or assumptions about 24 hours.

    Source schedules already contain any taxes, tariffs and VAT configured there.
    Only 15/60 minute schedules are accepted; missing periods remain unpriced.
    """
    factor = price_factor(attributes, currency, exchange_rate)
    records: list[dict[str, Any]] = list(attributes.get("raw_today") or [])
    if attributes.get("tomorrow_valid") is True:
        records += list(attributes.get("raw_tomorrow") or [])
    if not records:
        raise ValueError("No raw_today price schedule is available")
    points: dict[float, Decimal] = {}
    for record in records:
        start = timestamp(record.get("hour"))
        price = decimal(record.get("price")) * factor
        if start in points and points[start] != price:
            raise ValueError("Conflicting electricity prices at the same time")
        points[start] = price
    starts = sorted(points)
    steps = [b - a for a, b in zip(starts, starts[1:]) if b - a in (900, 3600)]
    if not steps:
        raise ValueError("Cannot determine price interval; need two consecutive slots")
    step = min(steps)
    return [Rate(start, start + step, points[start]) for start in starts]
