"""Spatial Neighbor Correlator.

Finds sensors in the same zone within config.NEIGHBOR_RADIUS_KM of a target and
checks whether they saw the same baseline-relative deviation over the same
hours. Widespread agreement points to a real heat event; an isolated target
points to a sensor problem. Owner: Member 2 (Workstream A, anomaly reasoning).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import datetime
from statistics import mean, median

from . import config
from .calibration import assess_calibration
from .repository import Repository


def haversine_km(a: dict, b: dict) -> float:
    """Great-circle distance in km between two dicts holding `lat`/`lon` degrees.

    Haversine formula (Sinnott, 1984) with mean Earth radius 6371 km.
    """
    lat1, lon1, lat2, lon2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def deltas(repo: Repository, sensor_id: str, start: datetime, end: datetime) -> list[tuple[datetime, float]]:
    """Reading minus the sensor's calibrated baseline for that hour of day.

    Subtracting the baseline removes the normal day/night cycle, so a delta of
    0 means "as expected for this hour". Returns [(timestamp, delta_c), ...].
    """
    profile = repo.sensors[sensor_id]["baseline_profile_c"]
    return [(t, v - profile[t.hour]) for t, v in repo.readings(sensor_id, start, end)]


def peak_period(series: list[tuple[datetime, float]], hours: int = config.PEAK_HOURS):
    """Consecutive-hour block with the largest absolute mean deviation, or None.

    Returns (block_start, block_end, mean_delta) or None if the series is too
    short or has no `hours` consecutive hourly points. The sign of mean_delta
    is kept (positive = warmer than baseline); only the comparison uses abs().
    """
    best = None
    for i in range(len(series) - hours + 1):
        block = series[i:i + hours]
        if (block[-1][0] - block[0][0]).total_seconds() != (hours - 1) * 3600:
            continue  # reject blocks that straddle a data gap
        value = mean(d for _, d in block)
        if best is None or abs(value) > abs(best[2]):
            best = (block[0][0], block[-1][0], value)
    return best


@dataclass(frozen=True)
class NeighborObservation:
    """One neighbour's result over the target's peak window.

    delta_c is the neighbour's mean delta (None if no readings). `eligible` is
    False when excluded_reason is set; `corroborates` is None for ineligible
    neighbours, otherwise True/False.
    """
    sensor_id: str
    distance_km: float
    delta_c: float | None
    eligible: bool
    excluded_reason: str | None
    corroborates: bool | None


@dataclass(frozen=True)
class NeighborComparison:
    """Aggregate of all neighbour observations for one target sensor.

    Ratio and median are computed over ELIGIBLE neighbours only, and are None
    when there are none.
    """
    sensor_id: str
    observations: list[NeighborObservation]
    eligible_count: int
    corroborating_count: int
    corroboration_ratio: float | None
    median_neighbor_delta_c: float | None

    def to_dict(self) -> dict:
        """JSON-serialisable form used in Decision.neighbors and API replies."""
        return asdict(self)


def find_neighbors(repo: Repository, sensor_id: str) -> list[tuple[str, float]]:
    """Return [(sensor_id, distance_km)] nearest-first for same-zone sensors in radius.

    The target itself is excluded. Health and calibration are NOT checked here;
    that happens in compare_neighbors so excluded sensors can be reported.
    """
    target = repo.sensors[sensor_id]
    found = []
    for other in repo.list_sensors(target["zone_id"]):
        if other["sensor_id"] == sensor_id:
            continue
        distance = haversine_km(target, other)
        if distance <= config.NEIGHBOR_RADIUS_KM:
            found.append((other["sensor_id"], round(distance, 2)))
    return sorted(found, key=lambda item: item[1])


def compare_neighbors(repo: Repository, sensor_id: str, start: datetime, end: datetime,
                      target_delta: float) -> NeighborComparison:
    """Compare neighbours over exactly the same period as the target's peak.

    A neighbour is excluded (and the reason recorded) if it has missing
    readings, is unhealthy, or has overdue/unrecorded calibration, checked in
    that order. Otherwise it corroborates when its mean delta, in the same
    direction as the target, is at least max(ANOMALY_DELTA_C,
    CORROBORATION_RATIO * |target_delta|).
    """
    expected_points = int((end - start).total_seconds() // 3600) + 1
    observations = []
    for other_id, distance in find_neighbors(repo, sensor_id):
        cal = assess_calibration(repo, other_id, end.date())
        series = deltas(repo, other_id, start, end)
        value = round(mean(d for _, d in series), 2) if series else None
        reason = None
        if len(series) < expected_points:
            reason = "missing readings in window"
        elif cal.unhealthy:
            reason = "unhealthy (" + ", ".join(cal.health_flags or [cal.status]) + ")"
        elif cal.overdue:
            reason = "calibration overdue or unrecorded"
        corroborates = None
        if reason is None and value is not None:
            # Sign-normalise so "same direction" works for both warm and cold anomalies.
            needed = max(config.ANOMALY_DELTA_C, config.CORROBORATION_RATIO * abs(target_delta))
            corroborates = value * (1 if target_delta >= 0 else -1) >= needed
        observations.append(NeighborObservation(
            other_id, distance, value, reason is None, reason, corroborates))
    eligible = [o for o in observations if o.eligible]
    agreeing = sum(1 for o in eligible if o.corroborates)
    return NeighborComparison(
        sensor_id=sensor_id,
        observations=observations,
        eligible_count=len(eligible),
        corroborating_count=agreeing,
        corroboration_ratio=round(agreeing / len(eligible), 2) if eligible else None,
        median_neighbor_delta_c=round(median(o.delta_c for o in eligible), 2) if eligible else None,
    )
