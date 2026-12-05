"""Natural-language rendering of structured results."""
from __future__ import annotations

HELP = ("I review urban heat-sensor anomalies on SYNTHETIC data. Try: "
        "'Check HS-201 today', 'What about its neighbors?', 'Why?', "
        "'Show calibration history', 'Log a recalibration check for it', 'reset'.")

VERDICTS = {
    "SENSOR_DRIFT": "likely SENSOR DRIFT / fault",
    "LOCAL_HEAT_EVENT": "likely a genuine LOCAL HEAT EVENT",
    "NORMAL": "NORMAL",
    "INCONCLUSIVE_INSUFFICIENT_DATA": "INCONCLUSIVE (insufficient or conflicting evidence)",
}

NEXT_STEP = {
    "SENSOR_DRIFT": "Suggested next step: say 'log a recalibration check for it'.",
    "LOCAL_HEAT_EVENT": "Suggested next step: say 'alert the field technician' if follow-up is needed.",
    "NORMAL": "No action suggested.",
    "INCONCLUSIVE_INSUFFICIENT_DATA": "Suggested next step: request a field check or widen the time window.",
}


def render_decision(decision: dict, window_label: str) -> str:
    kind = decision["classification"]
    lines = [f"{decision['sensor_id']} ({window_label}): {VERDICTS[kind]}. "
             f"Heuristic confidence {decision['confidence']:.2f}."]
    lines += [f"- {step}" for step in decision["reasoning"]]
    lines.append(NEXT_STEP[kind])
    return "\n".join(lines)


def render_neighbors(comparison: dict, target_delta: float) -> str:
    sid = comparison["sensor_id"]
    if not comparison["observations"]:
        return f"{sid} has no neighbouring sensor within range, so spatial corroboration is impossible."
    lines = [f"Neighbours of {sid} over the same peak period (target {target_delta:+.2f} degC):"]
    for o in comparison["observations"]:
        value = "no data" if o["delta_c"] is None else f"{o['delta_c']:+.2f} degC"
        if o["eligible"]:
            note = "corroborates" if o["corroborates"] else "does not corroborate"
        else:
            note = f"excluded: {o['excluded_reason']}"
        lines.append(f"- {o['sensor_id']} at {o['distance_km']} km: {value} ({note})")
    lines.append(f"{comparison['corroborating_count']} of {comparison['eligible_count']} eligible corroborate.")
    return "\n".join(lines)


def render_calibration(cal: dict, records: list[dict], maintenance: list[dict]) -> str:
    sid = cal["sensor_id"]
    if cal["last_calibrated_on"] is None:
        lines = [f"{sid}: no calibration record found; treated as unverifiable (overdue)."]
    else:
        lines = [f"{sid}: last calibrated {cal['last_calibrated_on']} "
                 f"({cal['days_since_calibration']} days ago, "
                 f"{'OVERDUE' if cal['overdue'] else 'in date'}); nominal drift "
                 f"{cal['expected_drift_c']:+.2f} degC."]
        lines += [f"- {r['record_id']} {r['calibrated_on']}: offset {r['offset_found_c']} degC, {r['result']}"
                  for r in records]
    lines.append(f"Status {cal['status']}; health flags: {', '.join(cal['health_flags']) or 'none'}.")
    lines += [f"- Maintenance {e['date']}: {e['note']}" for e in maintenance]
    return "\n".join(lines)
