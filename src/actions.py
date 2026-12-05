"""Action simulator. Nothing here contacts a real system."""
from __future__ import annotations

import itertools
import threading
from dataclasses import asdict, dataclass
from enum import Enum


class ActionStatus(str, Enum):
    SUCCEEDED = "SUCCEEDED"
    SIMULATED = "SIMULATED"
    FAILED = "FAILED"
    PENDING_APPROVAL = "PENDING_APPROVAL"


@dataclass(frozen=True)
class ActionResult:
    name: str
    status: ActionStatus
    detail: str
    sensor_id: str | None = None
    reference: str | None = None

    def to_dict(self) -> dict:
        data = asdict(self)
        data["status"] = self.status.value
        return data


TICKET = "recalibration_ticket"
ALERT = "field_alert"
LABELS = {TICKET: "recalibration check ticket", ALERT: "field-technician alert"}


class ActionSimulator:
    """Two-step flow: request (PENDING_APPROVAL) then confirm (SIMULATED)."""

    def __init__(self, known_sensor_ids: set[str]) -> None:
        self._known = set(known_sensor_ids)
        self._counter = itertools.count(1)
        self._lock = threading.Lock()
        self.records: list[dict] = []

    def execute(self, kind: str, sensor_id: str, reason: str,
                approval_confirmed: bool = False) -> ActionResult:
        if kind not in LABELS:
            return ActionResult(kind, ActionStatus.FAILED, "Unsupported action.", sensor_id)
        if sensor_id not in self._known:
            return ActionResult(kind, ActionStatus.FAILED,
                                f"Unknown sensor {sensor_id}; nothing was created.", sensor_id)
        if approval_confirmed is not True:  # strict: truthy strings are not approval
            return ActionResult(kind, ActionStatus.PENDING_APPROVAL,
                                f"A {LABELS[kind]} for {sensor_id} awaits your approval. "
                                "Nothing has been created yet.", sensor_id)
        prefix = "SIM-TKT" if kind == TICKET else "SIM-ALT"
        with self._lock:
            reference = f"{prefix}-{next(self._counter):04d}"
            self.records.append({"reference": reference, "kind": kind,
                                 "sensor_id": sensor_id, "reason": reason})
        return ActionResult(kind, ActionStatus.SIMULATED,
                            f"{LABELS[kind].capitalize()} {reference} recorded for {sensor_id} as a "
                            "simulation. No real ticket, message or field action was executed.",
                            sensor_id, reference)
