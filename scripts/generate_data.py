"""Deterministic generator for the SYNTHETIC Phase I datasets.

Every value is invented. Coordinates sit in the open Atlantic so no real
municipal site is implied. Re-running with the same seed reproduces the files.
Usage:  python scripts/generate_data.py
"""
from __future__ import annotations

import json
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

SEED = 57
REFERENCE_TIME = datetime(2026, 7, 15, 18, 0)
START = datetime(2026, 7, 13, 0, 0)
DATA_DIR = Path(__file__).resolve().parents[1] / "data"

ZONES = {
    "Z-CENTRAL": ("Central Core", 30.0),
    "Z-RIVER": ("Riverside", 28.0),
    "Z-INDUS": ("Industrial East", 29.5),
    "Z-HARBOR": ("Outer Harbor", 27.0),
    "Z-PARK": ("Greenbelt Park", 26.5),
}

# id, zone, lat, lon, model, surface, status, flags, days since calibration
SENSORS = [
    ("HS-101", "Z-CENTRAL", 10.0000, -30.0000, "SYN-T200", "asphalt", "ACTIVE", [], 41),
    ("HS-102", "Z-CENTRAL", 10.0040, -30.0010, "SYN-T200", "concrete", "ACTIVE", [], 55),
    ("HS-103", "Z-CENTRAL", 10.0010, -30.0050, "SYN-T100", "asphalt", "ACTIVE", [], 63),
    ("HS-104", "Z-CENTRAL", 9.9960, -30.0030, "SYN-T200", "rooftop", "ACTIVE", [], 38),
    ("HS-201", "Z-RIVER", 10.0500, -30.0000, "SYN-T100", "concrete", "ACTIVE", ["REFERENCE_OFFSET_SUSPECTED"], 310),
    ("HS-202", "Z-RIVER", 10.0535, -30.0015, "SYN-T200", "grass", "ACTIVE", [], 72),
    ("HS-203", "Z-RIVER", 10.0490, -30.0045, "SYN-T200", "concrete", "ACTIVE", [], 88),
    ("HS-204", "Z-RIVER", 10.0465, -29.9980, "SYN-T100", "grass", "ACTIVE", [], 66),
    ("HS-301", "Z-INDUS", 10.0000, -29.9400, "SYN-T200", "metal_roof", "ACTIVE", [], 29),
    ("HS-302", "Z-INDUS", 10.0030, -29.9420, "SYN-T100", "asphalt", "FAULT", ["POWER_UNSTABLE"], 241),
    ("HS-303", "Z-INDUS", 9.9975, -29.9425, "SYN-T200", "asphalt", "ACTIVE", [], 47),
    ("HS-304", "Z-INDUS", 10.0015, -29.9365, "SYN-T200", "concrete", "ACTIVE", [], 52),
    ("HS-401", "Z-HARBOR", 9.9300, -30.0600, "SYN-T100", "pier_deck", "ACTIVE", [], 97),
    ("HS-501", "Z-PARK", 10.0400, -29.9500, "SYN-T200", "grass", "ACTIVE", [], 58),
    ("HS-502", "Z-PARK", 10.0425, -29.9515, "SYN-T200", "grass", "ACTIVE", [], None),
    ("HS-503", "Z-PARK", 10.0380, -29.9525, "SYN-T100", "gravel", "ACTIVE", [], 80),
]

DRIFT_CURVES = {"SYN-T100": 0.020, "SYN-T200": 0.008}  # nominal degC/day after grace
SURFACE_BIAS = {"asphalt": 0.9, "concrete": 0.5, "rooftop": 0.7, "grass": -0.8,
                "metal_roof": 1.0, "pier_deck": 0.0, "gravel": 0.1}


def baseline_profile(zone: str, surface: str) -> list[float]:
    """Expected temperature for each hour of day, as established at calibration."""
    mean = ZONES[zone][1] + SURFACE_BIAS[surface]
    return [round(mean + 4.5 * math.sin(2 * math.pi * (h - 9) / 24), 2) for h in range(24)]


def anomaly(sensor_id: str, ts: datetime) -> float:
    """Injected ground-truth anomaly in degC."""
    day = ts.date().isoformat()
    # Local urban heat-island spike: every Central sensor, 15 July afternoon.
    if sensor_id.startswith("HS-1") and day == "2026-07-15" and ts.hour >= 12:
        ramp = {12: 3.0, 13: 4.6, 14: 5.4, 15: 5.6, 16: 5.2, 17: 4.7, 18: 4.1}[ts.hour]
        return ramp * {"HS-101": 1.0, "HS-102": 0.93, "HS-103": 1.05, "HS-104": 0.88}[sensor_id]
    # Gradual calibration drift on one Riverside sensor.
    if sensor_id == "HS-201":
        elapsed = (ts - datetime(2026, 7, 2)).total_seconds() / 86400
        return 2.4 + 0.15 * elapsed
    # Isolated spike on a recently calibrated sensor (cause unknown).
    if sensor_id == "HS-301" and day == "2026-07-15" and 13 <= ts.hour <= 17:
        return 4.3
    # Faulty unit reading high.
    if sensor_id == "HS-302" and day == "2026-07-15":
        return 3.6
    # Isolated harbor sensor reads high with nothing nearby to compare.
    if sensor_id == "HS-401" and day == "2026-07-15" and ts.hour >= 11:
        return 3.8
    return 0.0


def make_readings(start: datetime, end: datetime, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for sid, zone, *_rest in SENSORS:
        surface = _rest[3]
        profile = baseline_profile(zone, surface)
        ts = start
        while ts <= end:
            value = profile[ts.hour] + anomaly(sid, ts) + rng.gauss(0, 0.18)
            # Deliberate data gap: HS-501 stops reporting on the afternoon of 15 July.
            if not (sid == "HS-501" and ts >= datetime(2026, 7, 15, 9)):
                rows.append({"sensor_id": sid, "timestamp": ts.isoformat(),
                             "temperature_c": round(value, 2)})
            ts += timedelta(hours=1)
    return rows


def write(name: str, payload: dict) -> None:
    (DATA_DIR / name).write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    meta = {"synthetic": True, "generator_seed": SEED,
            "reference_time": REFERENCE_TIME.isoformat()}
    sensors, calibrations = [], []
    for i, (sid, zone, lat, lon, model, surface, status, flags, days) in enumerate(SENSORS):
        sensors.append({
            "sensor_id": sid, "zone_id": zone, "zone_name": ZONES[zone][0],
            "lat": lat, "lon": lon, "model": model, "surface": surface,
            "status": status, "health_flags": flags,
            "baseline_profile_c": baseline_profile(zone, surface),
        })
        if days is None:
            continue  # HS-502 intentionally has no calibration history
        latest = REFERENCE_TIME - timedelta(days=days)
        for k, back in enumerate((180, 0)):
            calibrations.append({
                "record_id": f"CAL-{i + 1:03d}-{k + 1}", "sensor_id": sid,
                "calibrated_on": (latest - timedelta(days=back)).date().isoformat(),
                "offset_found_c": round(0.1 + 0.05 * ((i + k) % 4), 2),
                "result": "PASS", "technician_role": "synthetic-field-tech",
            })
    write("sensors.json", {"meta": meta, "drift_curves_c_per_day": DRIFT_CURVES,
                           "sensors": sensors})
    write("calibration_history.json", {"meta": meta, "calibration_interval_days": 180,
                                       "drift_grace_days": 90, "records": calibrations})
    write("readings.json", {"meta": meta,
                            "readings": make_readings(START, REFERENCE_TIME, SEED)})
    write("maintenance_log.json", {"meta": meta, "entries": [
        {"entry_id": "MNT-001", "sensor_id": "HS-201", "date": "2026-05-20",
         "type": "inspection", "note": "Radiation shield discoloured; recalibration deferred."},
        {"entry_id": "MNT-002", "sensor_id": "HS-302", "date": "2026-07-10",
         "type": "fault", "note": "Intermittent supply voltage; unit flagged FAULT."},
        {"entry_id": "MNT-003", "sensor_id": "HS-501", "date": "2026-07-01",
         "type": "inspection", "note": "Cellular uplink weak at this mast."},
        {"entry_id": "MNT-004", "sensor_id": "HS-101", "date": "2026-06-04",
         "type": "calibration", "note": "Routine calibration completed."},
    ]})
    print("Synthetic datasets written to", DATA_DIR)


if __name__ == "__main__":
    main()
