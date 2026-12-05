"""Per-conversation dialogue state, held in memory only."""
from __future__ import annotations

import threading
import uuid
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from datetime import datetime

from . import config


@dataclass
class TimeWindow:
    label: str
    start: datetime
    end: datetime

    def to_dict(self) -> dict:
        return {"label": self.label, "start": self.start.isoformat(), "end": self.end.isoformat()}


@dataclass
class SessionState:
    session_id: str
    sensor_id: str | None = None
    zone_id: str | None = None
    time_window: TimeWindow | None = None
    pending_intent: str | None = None          # intent waiting for missing slots
    awaiting: list[str] = field(default_factory=list)
    pending_action: dict | None = None         # action waiting for approval
    last_decision: dict | None = None
    turns: int = 0

    def snapshot(self) -> dict:
        data = asdict(self)
        data.pop("last_decision")
        data["time_window"] = self.time_window.to_dict() if self.time_window else None
        data["last_classification"] = (self.last_decision or {}).get("classification")
        return data


class SessionStore:
    """Thread-safe LRU store so memory use stays bounded."""

    def __init__(self, capacity: int = config.MAX_SESSIONS) -> None:
        self._capacity = capacity
        self._items: OrderedDict[str, SessionState] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, session_id: str | None) -> SessionState:
        """Return the named session, or a fresh one with a server-generated ID."""
        with self._lock:
            if session_id and session_id in self._items:
                self._items.move_to_end(session_id)
                return self._items[session_id]
            state = SessionState(uuid.uuid4().hex)
            self._items[state.session_id] = state
            while len(self._items) > self._capacity:
                self._items.popitem(last=False)
            return state
