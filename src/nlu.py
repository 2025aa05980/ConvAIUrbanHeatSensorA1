"""Input preprocessing, entity extraction and deterministic intent detection."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from .session import TimeWindow

SENSOR_RE = re.compile(r"\bhs[\s_-]?(\d{1,5})\b|\bsensor\s*#?\s*(\d{3,5})\b", re.I)
HOURS_RE = re.compile(r"\b(?:last|past|previous)\s+(\d{1,4})\s*(hours?|hrs?|h|days?|d)\b", re.I)
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

CONFIRM_RE = re.compile(r"(yes|y|confirm|confirmed|approve|approved|proceed|go ahead)"
                        r"(,? (please|it|that|this|the (ticket|alert|work order|request)))*"
                        r"( for (hs[\s_-]?\d{3}))?[.!]*", re.I)
CANCEL_RE = re.compile(r"(no|n|cancel|stop|abort|reject|discard|never ?mind|do not|don'?t)\b.*", re.I)

# Order matters: the first matching pattern wins.
INTENT_PATTERNS = [
    ("RESET", r"\b(reset|start over|clear context|new conversation)\b"),
    ("HELP", r"^(help|what can you do|how do i use)\b"),
    ("GREETING", r"^(hi|hello|hey|good (morning|afternoon|evening))\b[\s!.]*$"),
    ("LOG_TICKET", r"\b(log|create|raise|open|file|schedule|book|request|submit)\b.*"
                   r"\b(recalibration|recalibrate|calibration|ticket|work ?order|check)\b|^recalibrate\b"),
    ("ALERT", r"\b(alert|notify|page|dispatch|escalate)\b"),
    ("NEIGHBORS", r"\b(neighbou?rs?|neighbou?ring|nearby|adjacent|surrounding|around it)\b"),
    ("EXPLAIN", r"\b(why|explain|reason|reasoning|evidence|how sure|confidence|justify)\b"),
    ("CALIBRATION", r"\b(calibrat\w*|maintenance|service history|health)\b"),
    ("LIST", r"\b(list|show|which)\b.*\bsensors\b"),
    ("ANALYZE", r"\b(analy[sz]e|check|review|investigate|assess|diagnose|classify|drift\w*|"
                r"heat|spike|anomal\w*|reading\w*|hot|high|wrong|faulty|look at)\b"),
]


@dataclass
class ParsedInput:
    text: str
    intent: str
    sensor_ids: list[str] = field(default_factory=list)
    zone_id: str | None = None
    window: TimeWindow | None = None
    window_error: str | None = None


def preprocess(raw: str) -> str:
    cleaned = "".join(ch if ch.isprintable() else " " for ch in raw)
    return re.sub(r"\s+", " ", cleaned.replace("’", "'")).strip()


def extract_sensor_ids(text: str) -> list[str]:
    ids = [f"HS-{a or b}" for a, b in SENSOR_RE.findall(text)]
    return list(dict.fromkeys(ids))


def extract_zone(text: str, zones: dict[str, str]) -> str | None:
    lowered = text.lower()
    for zone_id, name in zones.items():
        short = zone_id.split("-", 1)[1].lower()
        aliases = {short, name.split()[0].lower()}
        if (zone_id.lower() in lowered or name.lower() in lowered
                or any(re.search(rf"\b{a}\b", lowered) for a in aliases if a != "outer")):
            return zone_id
    return None


def extract_window(text: str, now: datetime, data_start: datetime) -> tuple[TimeWindow | None, str | None]:
    """Resolve a time phrase against the dataset clock (not the wall clock)."""
    lowered = text.lower()
    midnight = datetime.combine(now.date(), time())
    window = None
    match = HOURS_RE.search(lowered)
    if match:
        amount = int(match.group(1))
        hours = amount * 24 if match.group(2).startswith("d") else amount
        if hours < 1:
            return None, "The time window must be at least 1 hour."
        span = timedelta(hours=min(hours, 24 * 366))
        window = TimeWindow(f"last {hours} hours", now - span, now)
    elif DATE_RE.search(lowered):
        try:
            day = datetime.fromisoformat(DATE_RE.search(lowered).group(1))
        except ValueError:
            return None, "That date is not a valid calendar date."
        window = TimeWindow(day.date().isoformat(), day, day + timedelta(hours=23))
    elif "yesterday" in lowered:
        start = midnight - timedelta(days=1)
        window = TimeWindow("yesterday", start, start + timedelta(hours=23))
    elif "this afternoon" in lowered:
        window = TimeWindow("this afternoon", midnight + timedelta(hours=12), now)
    elif "this morning" in lowered:
        window = TimeWindow("this morning", midnight + timedelta(hours=6), midnight + timedelta(hours=11))
    elif re.search(r"\btoday\b", lowered):
        window = TimeWindow("today", midnight, now)
    if window is None:
        return None, None
    if window.end < data_start or window.start > now:
        return None, (f"No synthetic data exists for {window.label}. Data covers "
                      f"{data_start:%Y-%m-%d %H:%M} to {now:%Y-%m-%d %H:%M}.")
    if window.start < data_start or window.end > now:
        window = TimeWindow(window.label + " (clipped to available data)",
                            max(window.start, data_start), min(window.end, now))
    return window, None


def detect_intent(text: str) -> str:
    stripped = text.lower().strip()
    if CONFIRM_RE.fullmatch(stripped):
        return "CONFIRM"
    if CANCEL_RE.fullmatch(stripped):
        return "CANCEL"
    for intent, pattern in INTENT_PATTERNS:
        if re.search(pattern, stripped):
            return intent
    return "UNKNOWN"


def parse(raw: str, now: datetime, data_start: datetime, zones: dict[str, str]) -> ParsedInput:
    text = preprocess(raw)
    window, error = extract_window(text, now, data_start)
    return ParsedInput(text, detect_intent(text), extract_sensor_ids(text),
                       extract_zone(text, zones), window, error)
