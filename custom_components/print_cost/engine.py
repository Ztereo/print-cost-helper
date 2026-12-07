"""Print accounting, independent of Home Assistant. All timestamps are UTC seconds."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import uuid4

ZERO = Decimal("0")
CALCULATION_VERSION = 2
# Only used when importing ledgers written by the old float-subtraction code.
# 1e-12 kWh is 3.6 microjoules, below the resolution of the energy sources.
LEGACY_ROUNDOFF_LIMIT_KWH = Decimal("1e-12")
ACTIVE = frozenset({"prepare", "running", "pause"})
TERMINAL = {"finish": "finished", "failed": "failed", "idle": "interrupted"}
INCOMPLETE = frozenset(
    {
        "meter_reset",
        "missing_meter_at_start",
        "monitoring_gap",
        "status_gap",
        "unconfirmed_end",
    }
)


def decimal(value: Any, *, nonnegative: bool = False) -> Decimal:
    """Reject missing values, booleans, NaN and infinity, never replace them by zero."""
    if value is None or isinstance(value, bool):
        raise ValueError("Missing or invalid number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Invalid number") from exc
    if not result.is_finite() or (nonnegative and result < ZERO):
        raise ValueError("Invalid number")
    return result


@dataclass(frozen=True)
class Rate:
    start: float
    end: float
    price: Decimal  # Accounting currency/kWh; includes whatever the source includes.


@dataclass
class Job:
    id: str
    started_at: float
    filament_price_kg: Decimal
    currency: str = "EUR"
    source_currency: str = "EUR"
    exchange_rate: Decimal = Decimal("1")
    name: str = ""
    ended_at: float | None = None
    status: str = "running"
    estimated_grams: Decimal | None = None
    actual_grams: Decimal | None = None
    energy_kwh: Decimal = ZERO
    electricity_cost: Decimal = ZERO
    unpriced_kwh: Decimal = ZERO
    flags: set[str] = field(default_factory=set)

    @property
    def grams(self) -> Decimal | None:
        if self.actual_grams is not None:
            return self.actual_grams
        # A failed or interrupted print did not necessarily use the sliced mass.
        if self.status in {"failed", "interrupted"}:
            return None
        return self.estimated_grams

    @property
    def filament_cost(self) -> Decimal | None:
        return None if self.grams is None else self.grams / 1000 * self.filament_price_kg

    def dump(self) -> dict[str, Any]:
        data = asdict(self)
        data["flags"] = sorted(self.flags)
        for key, value in data.items():
            if isinstance(value, Decimal):
                data[key] = str(value)
        return data

    @classmethod
    def restore(cls, data: dict[str, Any]) -> Job:
        values = dict(data)
        values.setdefault("exchange_rate", "1")
        for key in (
            "filament_price_kg",
            "estimated_grams",
            "actual_grams",
            "energy_kwh",
            "electricity_cost",
            "unpriced_kwh",
            "exchange_rate",
        ):
            if values[key] is not None:
                values[key] = decimal(values[key], nonnegative=key != "electricity_cost")
        values["flags"] = set(values["flags"])
        return cls(**values)


class Ledger:
    """Allocate real meter deltas only to overlapping print jobs and price periods.

    Energy within a meter interval is assumed uniform when a job or price boundary
    splits that interval. This assumption is recorded explicitly on the job.
    """

    def __init__(self) -> None:
        self.active: Job | None = None
        self.history: list[Job] = []
        self.meter_at: float | None = None
        self.meter_kwh: Decimal | None = None
        self.rates: list[Rate] = []

    @property
    def last(self) -> Job | None:
        return self.history[-1] if self.history else None

    def jobs(self) -> list[Job]:
        return self.history + ([self.active] if self.active else [])

    def set_rates(self, rates: list[Rate]) -> None:
        """Refresh unconsumed schedule slots; keep older slots across midnight."""
        by_start = {rate.start: rate for rate in self.rates}
        by_start.update({rate.start: rate for rate in rates})
        candidate = sorted(by_start.values(), key=lambda rate: rate.start)
        # Each slot must be unambiguous. Invalid source data is rejected.
        for previous, current in zip(candidate, candidate[1:]):
            if previous.end > current.start:
                raise ValueError("Overlapping electricity price intervals")
        self.rates = candidate

    def status(
        self,
        state: str,
        at: float,
        price_kg: Any,
        *,
        currency: str = "EUR",
        source_currency: str | None = None,
        exchange_rate: Any = 1,
    ) -> Job | None:
        """Follow raw Bambu states. Pauses remain part of the same job."""
        state = state.lower()
        if state in ACTIVE:
            if self.active is None:
                self.active = Job(
                    uuid4().hex,
                    at,
                    decimal(price_kg, nonnegative=True),
                    currency=currency,
                    source_currency=source_currency or currency,
                    exchange_rate=decimal(exchange_rate, nonnegative=True),
                )
                if self.meter_at is None:
                    self.active.flags.add("missing_meter_at_start")
            self.active.status = state
        elif state in TERMINAL and self.active is not None:
            job = self.active
            job.status = TERMINAL[state]
            job.ended_at = max(at, job.started_at)
            if state == "idle":
                job.flags.add("unconfirmed_end")
            self.history.append(job)
            self.active = None
            # Never drop a print that still awaits an energy sample.
            if self.meter_at is not None:
                settled = [j for j in self.history if j.ended_at <= self.meter_at]
                pending = [j for j in self.history if j.ended_at > self.meter_at]
                self.history = settled[-100:] + pending
            return job
        elif state in {"unknown", "unavailable", "offline"} and self.active:
            self.active.flags.add("status_gap")
        return None

    def metadata(self, name: str | None = None, grams: Any = None) -> None:
        """Metadata belongs only to the active job; do not rewrite earlier jobs."""
        if not self.active:
            return
        if name:
            self.active.name = name
        if grams is not None:
            self.active.estimated_grams = decimal(grams, nonnegative=True)

    def sample(self, at: float, kwh: Any) -> None:
        """Consume one timestamped cumulative-energy sample, including idle time."""
        value = decimal(kwh, nonnegative=True)
        if self.meter_at is None or self.meter_kwh is None:
            self.meter_at, self.meter_kwh = at, value
            return
        if at <= self.meter_at:
            return  # Duplicate/out-of-order reports must not double count.
        start, previous = self.meter_at, self.meter_kwh
        overlapping = [
            job
            for job in self.jobs()
            if job.started_at < at and (job.ended_at is None or job.ended_at > start)
        ]
        if value < previous:
            # The time of the reset is unknown; adding the new value invents energy.
            for job in overlapping:
                job.flags.add("meter_reset")
        else:
            delta = value - previous
            # Convert the endpoints before subtraction. Converting differences
            # after float arithmetic makes adjacent tariff intervals fail to
            # sum to the full interval by ~1e-14 seconds, inventing unpriced kWh.
            duration = decimal(at) - decimal(start)
            for job in overlapping:
                left = max(start, job.started_at)
                right = min(at, job.ended_at if job.ended_at is not None else at)
                job_seconds = decimal(right) - decimal(left)
                energy = delta * job_seconds / duration
                job.energy_kwh += energy
                priced_seconds = ZERO
                applicable = [rate for rate in self.rates if rate.start < right and rate.end > left]
                for rate in applicable:
                    seconds = decimal(min(right, rate.end)) - decimal(max(left, rate.start))
                    priced_seconds += seconds
                    job.electricity_cost += delta * seconds / duration * rate.price
                missing = job_seconds - priced_seconds
                job.unpriced_kwh += delta * max(missing, ZERO) / duration
                if delta > ZERO and (left > start or right < at):
                    job.flags.add("job_boundary_interpolated")
                if delta > ZERO and len(applicable) > 1:
                    job.flags.add("tariff_boundary_interpolated")
                if at - start > 300 and delta > ZERO:
                    job.flags.add("long_meter_interval")
        self.meter_at, self.meter_kwh = at, value
        # Nothing at/before the last consumed sample is needed for future billing.
        self.rates = [rate for rate in self.rates if rate.end > at]

    def correct_filament(self, job_id: str, grams: Any, price_kg: Any = None) -> Job:
        """Set actual consumption, optionally with a weighted average price/kg."""
        job = next((job for job in self.jobs() if job.id == job_id), None)
        if job is None:
            raise ValueError("Unknown print id")
        actual = decimal(grams, nonnegative=True)
        rate = job.filament_price_kg if price_kg is None else decimal(price_kg, nonnegative=True)
        job.actual_grams, job.filament_price_kg = actual, rate
        return job

    def report(self, job: Job, now: float) -> dict[str, Any]:
        settled = (
            job.ended_at is not None and self.meter_at is not None and self.meter_at >= job.ended_at
        )
        incomplete = bool(job.flags & INCOMPLETE) or job.unpriced_kwh > ZERO
        electricity = None if incomplete else job.electricity_cost
        filament = job.filament_cost
        total = None
        if electricity is not None and filament is not None:
            total = electricity + filament
        if total is None:
            cost_status = "incomplete"
        elif job.ended_at is None:
            cost_status = "printing"
        else:
            cost_status = "settled" if settled else "pending_energy"
        return {
            "job_id": job.id,
            "task_name": job.name,
            "status": job.status,
            "started_at": job.started_at,
            "ended_at": job.ended_at,
            "duration_hours": max(
                0, (job.ended_at if job.ended_at is not None else now) - job.started_at
            )
            / 3600,
            "energy_kwh": float(job.energy_kwh),
            "electricity_cost": None if electricity is None else float(electricity),
            "known_electricity_cost": float(job.electricity_cost),
            "unpriced_kwh": float(job.unpriced_kwh),
            "filament_grams": None if job.grams is None else float(job.grams),
            "estimated_grams": None if job.estimated_grams is None else float(job.estimated_grams),
            "filament_price_kg": float(job.filament_price_kg),
            "filament_cost": None if filament is None else float(filament),
            "total_cost": None if total is None else float(total),
            "filament_basis": "user_supplied"
            if job.actual_grams is not None
            else "slicer_estimate",
            "energy_settled": settled,
            "cost_status": cost_status,
            "quality": "incomplete" if incomplete else "estimate",
            "flags": sorted(job.flags),
            "currency": job.currency,
            "source_currency": job.source_currency,
            "exchange_rate": float(job.exchange_rate),
        }

    def dump(self) -> dict[str, Any]:
        return {
            "calculation_version": CALCULATION_VERSION,
            "active": self.active.dump() if self.active else None,
            "history": [job.dump() for job in self.history],
            "meter_at": self.meter_at,
            "meter_kwh": None if self.meter_kwh is None else str(self.meter_kwh),
            "rates": [
                {"start": rate.start, "end": rate.end, "price": str(rate.price)}
                for rate in self.rates
            ],
        }

    @classmethod
    def restore(cls, data: dict[str, Any]) -> Ledger:
        ledger = cls()
        ledger.active = Job.restore(data["active"]) if data.get("active") else None
        ledger.history = [Job.restore(job) for job in data.get("history", [])]
        if data.get("calculation_version", 1) < CALCULATION_VERSION:
            for job in ledger.jobs():
                if ZERO < job.unpriced_kwh <= LEGACY_ROUNDOFF_LIMIT_KWH:
                    job.unpriced_kwh = ZERO
                    job.flags.add("rounding_residual_corrected")
        ledger.meter_at = data.get("meter_at")
        value = data.get("meter_kwh")
        ledger.meter_kwh = None if value is None else decimal(value, nonnegative=True)
        ledger.set_rates(
            [
                Rate(rate["start"], rate["end"], decimal(rate["price"]))
                for rate in data.get("rates", [])
            ]
        )
        return ledger
