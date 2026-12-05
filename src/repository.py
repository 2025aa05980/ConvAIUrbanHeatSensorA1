"""JSON repository layer: the only module that reads dataset files."""
from __future__ import annotations

import json
import math
from datetime import date, datetime
from pathlib import Path
from typing import Any

from . import config


class DataError(RuntimeError):
    """Raised when a dataset file is missing or structurally invalid."""


def load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise DataError(f"Dataset not found: {Path(path).name}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise DataError(f"Dataset is not valid JSON: {Path(path).name}") from exc
    if not isinstance(payload, dict):
        raise DataError(f"Dataset root must be an object: {Path(path).name}")
    return payload


def parse_reading(row: Any) -> tuple[str, datetime, float] | None:
    """Return a clean (sensor_id, timestamp, value) tuple, or None if corrupt."""
    try:
        value = row["temperature_c"]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        if not math.isfinite(value) or not -60 <= value <= 80:
            return None
        ts = datetime.fromisoformat(row["timestamp"])
        if ts.tzinfo is not None:
            return None
        return str(row["sensor_id"]), ts, float(value)
    except (KeyError, TypeError, ValueError):
        return None


def index_readings(rows: list[Any]) -> tuple[dict[str, dict[datetime, float]], dict[str, int]]:
    """Index readings by sensor and timestamp; count rejected rows per sensor."""
    series: dict[str, dict[datetime, float]] = {}
    rejected: dict[str, int] = {}
    for row in rows:
        parsed = parse_reading(row)
        if parsed is None:
            key = str(row.get("sensor_id", "?")) if isinstance(row, dict) else "?"
            rejected[key] = rejected.get(key, 0) + 1
            continue
        sid, ts, value = parsed
        series.setdefault(sid, {})[ts] = value
    return series, rejected


class Repository:
    def __init__(self, data_dir: Path | str = config.DATA_DIR) -> None:
        data_dir = Path(data_dir)
        try:
            sensors_doc = load_json(data_dir / "sensors.json")
            cal_doc = load_json(data_dir / "calibration_history.json")
            readings_doc = load_json(data_dir / "readings.json")
            maint_doc = load_json(data_dir / "maintenance_log.json")
            self.sensors = {s["sensor_id"]: s for s in sensors_doc["sensors"]}
            self.drift_curves = sensors_doc["drift_curves_c_per_day"]
            self.calibration_interval_days = int(cal_doc["calibration_interval_days"])
            self.drift_grace_days = int(cal_doc["drift_grace_days"])
            self._calibrations = cal_doc["records"]
            self._maintenance = maint_doc["entries"]
            self.reference_time = datetime.fromisoformat(readings_doc["meta"]["reference_time"])
            self._series, self.rejected_rows = index_readings(readings_doc["readings"])
        except (KeyError, TypeError, ValueError) as exc:
            raise DataError(f"Dataset is missing a required field: {exc}") from exc

    # --- lookups ---------------------------------------------------------
    def get_sensor(self, sensor_id: str) -> dict[str, Any] | None:
        return self.sensors.get(sensor_id)

    def list_sensors(self, zone_id: str | None = None) -> list[dict[str, Any]]:
        return [s for _, s in sorted(self.sensors.items())
                if zone_id is None or s["zone_id"] == zone_id]

    def zones(self) -> dict[str, str]:
        return {s["zone_id"]: s["zone_name"] for s in self.sensors.values()}

    def calibration_records(self, sensor_id: str) -> list[dict[str, Any]]:
        rows = [r for r in self._calibrations if r["sensor_id"] == sensor_id]
        return sorted(rows, key=lambda r: r["calibrated_on"])

    def last_calibration_date(self, sensor_id: str) -> date | None:
        passed = [r for r in self.calibration_records(sensor_id) if r["result"] == "PASS"]
        return date.fromisoformat(passed[-1]["calibrated_on"]) if passed else None

    def maintenance_entries(self, sensor_id: str) -> list[dict[str, Any]]:
        rows = [e for e in self._maintenance if e["sensor_id"] == sensor_id]
        return sorted(rows, key=lambda e: e["date"])

    def readings(self, sensor_id: str, start: datetime, end: datetime) -> list[tuple[datetime, float]]:
        series = self._series.get(sensor_id, {})
        return sorted((t, v) for t, v in series.items() if start <= t <= end)

    def data_range(self) -> tuple[datetime, datetime]:
        stamps = [t for s in self._series.values() for t in s]
        if not stamps:
            raise DataError("No usable readings in readings.json")
        return min(stamps), max(stamps)
