"""Explainable rule-based decision engine (drift vs. local heat event)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime

from . import config
from .calibration import assess_calibration
from .neighbors import compare_neighbors, deltas, peak_period
from .repository import Repository

SENSOR_DRIFT = "SENSOR_DRIFT"
LOCAL_HEAT_EVENT = "LOCAL_HEAT_EVENT"
INCONCLUSIVE = "INCONCLUSIVE_INSUFFICIENT_DATA"
NORMAL = "NORMAL"


@dataclass
class Decision:
    sensor_id: str
    classification: str
    confidence: float
    window_start: str
    window_end: str
    metrics: dict = field(default_factory=dict)
    reasoning: list[str] = field(default_factory=list)
    calibration: dict | None = None
    neighbors: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _score(value: float) -> float:
    return round(min(config.MAX_CONFIDENCE, max(0.0, value)), 2)


def classify(repo: Repository, sensor_id: str, start: datetime, end: datetime) -> Decision:
    """Classify one sensor over [start, end]. Caller must pass a known sensor ID."""
    if sensor_id not in repo.sensors:
        raise KeyError(sensor_id)
    cal = assess_calibration(repo, sensor_id, end.date())
    decision = Decision(sensor_id, INCONCLUSIVE, 0.0, start.isoformat(), end.isoformat(),
                        calibration=cal.to_dict())
    why = decision.reasoning

    series = deltas(repo, sensor_id, start, end)
    peak = peak_period(series)
    decision.metrics["readings_in_window"] = len(series)
    expected = int((end - start).total_seconds() // 3600) + 1
    coverage = round(len(series) / expected, 2) if expected > 0 else 0.0
    decision.metrics["coverage"] = coverage
    if series and coverage < config.MIN_COVERAGE:
        decision.confidence = 0.2
        why.append(f"Only {len(series)} of {expected} expected hourly readings ({coverage:.0%}); "
                   f"at least {config.MIN_COVERAGE:.0%} is required, so no verdict is given.")
        return decision
    if peak is None:
        why.append(f"Only {len(series)} usable readings; need {config.PEAK_HOURS} consecutive "
                   "hourly values, so no verdict is possible.")
        return decision

    peak_start, peak_end, target_delta = peak
    target_delta = round(target_delta, 2)
    decision.metrics.update(peak_start=peak_start.isoformat(), peak_end=peak_end.isoformat(),
                            target_delta_c=target_delta)
    why.append(f"Largest {config.PEAK_HOURS}-hour deviation from baseline is {target_delta:+.2f} degC "
               f"({peak_start:%d %b %H:%M}-{peak_end:%H:%M}).")
    if cal.last_calibrated_on:
        why.append(f"Last calibrated {cal.last_calibrated_on} ({cal.days_since_calibration} days; "
                   f"interval {cal.interval_days}; {'OVERDUE' if cal.overdue else 'in date'}). "
                   f"Nominal drift curve gives {cal.expected_drift_c:+.2f} degC.")
    else:
        why.append("No calibration record exists, so calibration state is unverifiable.")
    if cal.unhealthy:
        why.append(f"Health: status {cal.status}, flags {cal.health_flags or 'none'}.")

    if abs(target_delta) < config.ANOMALY_DELTA_C:
        decision.classification = NORMAL
        margin = 1 - abs(target_delta) / config.ANOMALY_DELTA_C
        penalty = 0.15 if (cal.overdue or cal.unhealthy) else 0.0
        decision.confidence = _score(0.6 + 0.35 * margin - penalty)
        why.append(f"Below the {config.ANOMALY_DELTA_C} degC anomaly threshold.")
        return decision

    nb = compare_neighbors(repo, sensor_id, peak_start, peak_end, target_delta)
    decision.neighbors = nb.to_dict()
    decision.metrics.update(eligible_neighbors=nb.eligible_count,
                            corroborating_neighbors=nb.corroborating_count,
                            corroboration_ratio=nb.corroboration_ratio,
                            median_neighbor_delta_c=nb.median_neighbor_delta_c)
    for o in nb.observations:
        if not o.eligible:
            why.append(f"Neighbour {o.sensor_id} excluded: {o.excluded_reason}.")
    if nb.eligible_count < config.MIN_NEIGHBORS:
        decision.confidence = 0.2
        why.append(f"Only {nb.eligible_count} eligible neighbour(s) within "
                   f"{config.NEIGHBOR_RADIUS_KM} km; need {config.MIN_NEIGHBORS}. Field check advised.")
        return decision

    ratio = nb.corroboration_ratio or 0.0
    gap = round(target_delta - (nb.median_neighbor_delta_c or 0.0), 2)
    decision.metrics["target_minus_neighbor_median_c"] = gap
    why.append(f"{nb.corroborating_count} of {nb.eligible_count} eligible neighbours corroborate; "
               f"neighbour median {nb.median_neighbor_delta_c:+.2f} degC, gap {gap:+.2f} degC.")

    if target_delta > 0 and ratio >= config.HEAT_CORROBORATION_MIN:
        decision.classification = LOCAL_HEAT_EVENT
        penalty = 0.15 if (cal.overdue or cal.unhealthy) else 0.0
        decision.confidence = _score(0.5 + 0.3 * ratio + 0.04 * min(nb.eligible_count, 4) - penalty)
        why.append("Nearby calibrated sensors rose together, which indicates a real local heat event.")
        if gap >= config.ANOMALY_DELTA_C:
            why.append("Caveat: the target also exceeds its neighbours, so an added sensor offset "
                       "cannot be ruled out.")
        return decision

    if ratio <= config.DRIFT_CORROBORATION_MAX and abs(gap) >= config.ANOMALY_DELTA_C:
        explained = 0.0
        if cal.expected_drift_c is not None and gap > 0:
            explained = min(1.0, cal.expected_drift_c / gap)
        decision.metrics["drift_curve_explains_ratio"] = round(explained, 2)
        support = cal.overdue or cal.unhealthy or explained >= config.DRIFT_EXPLAINS_MIN
        if support:
            decision.classification = SENSOR_DRIFT
            decision.confidence = _score(0.45 + 0.2 * cal.overdue + 0.1 * cal.unhealthy
                                         + 0.15 * explained + 0.1 * (1 - ratio))
            why.append("The anomaly is isolated and the sensor has calibration or health evidence "
                       "against it, which indicates sensor drift or fault.")
            return decision
        decision.confidence = 0.35
        why.append("The anomaly is isolated but calibration and health look sound. It may be a "
                   "very local heat source or an early fault; field verification is needed.")
        return decision

    decision.confidence = 0.3
    why.append("Neighbour evidence is mixed, so neither explanation meets its threshold.")
    return decision
