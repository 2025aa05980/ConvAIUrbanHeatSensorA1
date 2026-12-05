"""Calibration & Drift Analyzer."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date

from .repository import Repository


@dataclass(frozen=True)
class CalibrationAssessment:
    sensor_id: str
    last_calibrated_on: str | None
    days_since_calibration: int | None
    interval_days: int
    overdue: bool
    expected_drift_c: float | None
    status: str
    health_flags: list[str]
    unhealthy: bool

    def to_dict(self) -> dict:
        return asdict(self)


def expected_drift(days: int, rate_c_per_day: float, grace_days: int) -> float:
    """Nominal drift curve: no drift inside the grace period, linear afterwards."""
    return round(rate_c_per_day * max(0, days - grace_days), 3)


def assess_calibration(repo: Repository, sensor_id: str, as_of: date) -> CalibrationAssessment:
    sensor = repo.sensors[sensor_id]
    last = repo.last_calibration_date(sensor_id)
    if last is not None and last > as_of:
        # Use only records that existed on the day being analysed.
        earlier = [date.fromisoformat(r["calibrated_on"])
                   for r in repo.calibration_records(sensor_id)
                   if r["result"] == "PASS" and date.fromisoformat(r["calibrated_on"]) <= as_of]
        last = max(earlier) if earlier else None
    days = (as_of - last).days if last else None
    rate = repo.drift_curves.get(sensor["model"])
    drift = (expected_drift(days, rate, repo.drift_grace_days)
             if days is not None and rate is not None else None)
    # A sensor with no calibration history is treated as overdue (unverifiable).
    overdue = days is None or days > repo.calibration_interval_days
    flags = list(sensor.get("health_flags", []))
    return CalibrationAssessment(
        sensor_id=sensor_id,
        last_calibrated_on=last.isoformat() if last else None,
        days_since_calibration=days,
        interval_days=repo.calibration_interval_days,
        overdue=overdue,
        expected_drift_c=drift,
        status=sensor["status"],
        health_flags=flags,
        unhealthy=sensor["status"] != "ACTIVE" or bool(flags),
    )
