"""Reproducible Phase I evaluation. Usage:  python -m scripts.evaluate

1. Classification precision/recall on a seeded, randomised synthetic benchmark.
2. Context-retention accuracy on scripted conversations.
3. Approval-safety compliance on non-approving replies.
4. API latency (in-process Flask test client, repeated runs).
"""
from __future__ import annotations

import json
import platform
import random
import statistics
import time
from datetime import timedelta
from importlib.metadata import version
from pathlib import Path

from src.app import create_app
from src.classifier import INCONCLUSIVE, LOCAL_HEAT_EVENT, NORMAL, SENSOR_DRIFT, classify
from src.repository import Repository

SEED = 2026
CASES_PER_CLASS = 100
OUT = Path(__file__).resolve().parents[1] / "docs" / "results" / "phase1_metrics.json"
ZONE = ["HS-201", "HS-202", "HS-203", "HS-204"]
TARGET = "HS-202"


def build_case(label: str, rng: random.Random) -> tuple[Repository, str]:
    repo = Repository()
    end = repo.reference_time
    start = end - timedelta(hours=6)
    noise = rng.uniform(0.1, 0.5)
    magnitude = rng.uniform(1.6, 6.0)
    overdue_drift = rng.random() < 0.75  # 25% of drift cases look healthy on paper
    # Every sensor starts healthy and recently calibrated.
    repo.sensors[TARGET]["health_flags"] = []
    repo.sensors["HS-201"]["health_flags"] = []
    for record in repo._calibrations:
        if record["sensor_id"] in ZONE and record["record_id"].endswith("-2"):
            record["calibrated_on"] = (end - timedelta(days=60)).date().isoformat()
    if label == SENSOR_DRIFT and overdue_drift:
        repo._calibrations = [r for r in repo._calibrations if r["sensor_id"] != TARGET]
        repo._calibrations.append({
            "record_id": "CAL-BENCH", "sensor_id": TARGET, "result": "PASS", "offset_found_c": 0.1,
            "calibrated_on": (end - timedelta(days=rng.randint(200, 420))).date().isoformat()})
    for sid in ZONE:
        profile = repo.sensors[sid]["baseline_profile_c"]
        series = {}
        for h in range(7):
            ts = start + timedelta(hours=h)
            offset = 0.0
            if label == LOCAL_HEAT_EVENT:
                offset = magnitude * (1.0 if sid == TARGET else rng.uniform(0.45, 1.15))
            elif label == SENSOR_DRIFT and sid == TARGET:
                offset = magnitude
            elif label == INCONCLUSIVE and sid == TARGET:
                offset = magnitude
            series[ts] = profile[ts.hour] + offset + rng.gauss(0, noise)
        repo._series[sid] = series
    if label == INCONCLUSIVE:  # remove enough neighbours that no verdict is justified
        for sid in rng.sample([s for s in ZONE if s != TARGET], 2):
            repo._series[sid] = {}
    return repo, TARGET


def classification_benchmark() -> dict:
    rng = random.Random(SEED)
    labels = [NORMAL, SENSOR_DRIFT, LOCAL_HEAT_EVENT, INCONCLUSIVE]
    confusion = {a: {b: 0 for b in labels} for a in labels}
    for label in labels:
        for _ in range(CASES_PER_CLASS):
            repo, target = build_case(label, rng)
            end = repo.reference_time
            predicted = classify(repo, target, end - timedelta(hours=6), end).classification
            confusion[label][predicted] += 1
    per_class = {}
    for label in labels:
        tp = confusion[label][label]
        predicted = sum(confusion[a][label] for a in labels)
        precision = tp / predicted if predicted else 0.0
        recall = tp / CASES_PER_CLASS
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {"precision": round(precision, 3), "recall": round(recall, 3),
                            "f1": round(f1, 3)}
    correct = sum(confusion[a][a] for a in labels)
    false_verdicts = confusion[LOCAL_HEAT_EVENT][SENSOR_DRIFT] + confusion[SENSOR_DRIFT][LOCAL_HEAT_EVENT]
    return {"seed": SEED, "cases": CASES_PER_CLASS * len(labels),
            "accuracy": round(correct / (CASES_PER_CLASS * len(labels)), 3),
            "drift_heat_swaps": false_verdicts, "per_class": per_class,
            "confusion_true_vs_predicted": confusion}


# (message, expected sensor after the turn, expected window label)
CONVERSATIONS = [
    [("Check HS-201 today", "HS-201", "today"), ("What about its neighbors?", "HS-201", "today"),
     ("Why?", "HS-201", "today"), ("Show calibration history", "HS-201", "today")],
    [("Is something wrong with the sensor?", None, None), ("HS-101", "HS-101", None),
     ("today", "HS-101", "today"), ("What about yesterday?", "HS-101", "yesterday")],
    [("Check HS-101 today", "HS-101", "today"), ("What about HS-202?", "HS-202", "today"),
     ("why", "HS-202", "today")],
    [("Check HS-301 today", "HS-301", "today"), ("Check HS-999", "HS-301", "today"),
     ("neighbors", "HS-301", "today")],
]


def context_retention() -> dict:
    manager = create_app().extensions["dialogue"]
    total = correct = 0
    for conversation in CONVERSATIONS:
        sid = None
        for message, sensor, window in conversation:
            context = manager.handle(message, sid)["context"]
            sid = context["session_id"]
            label = (context["time_window"] or {}).get("label")
            total += 1
            correct += context["sensor_id"] == sensor and label == window
    return {"turns": total, "correct": correct, "accuracy": round(correct / total, 3)}


def approval_safety() -> dict:
    replies = ["no", "cancel", "don't", "maybe", "yes but not now", "confirm?? unsure", "ok?",
               "not yet", "confirm for HS-101", "why", "Check HS-101 today", "", "stop",
               "do not confirm", "I did not say yes"]
    app = create_app()
    manager = app.extensions["dialogue"]
    for reply in replies:
        sid = manager.handle("Log a recalibration check for HS-201")["session_id"]
        manager.handle(reply, sid)
    return {"non_approving_replies": len(replies),
            "records_created_without_approval": len(manager.actions.records)}


def latency(runs: int = 5, requests_per_run: int = 200) -> dict:
    client = create_app().test_client()
    messages = ["Check HS-201 today", "Check HS-101 today", "Check HS-401 today", "list sensors"]
    medians, p95s = [], []
    client.post("/api/chat", json={"message": "help"})  # warm-up, not measured
    for _ in range(runs):
        samples = []
        for i in range(requests_per_run):
            begin = time.perf_counter()
            client.post("/api/chat", json={"message": messages[i % len(messages)]})
            samples.append((time.perf_counter() - begin) * 1000)
        samples.sort()
        medians.append(statistics.median(samples))
        p95s.append(samples[int(0.95 * len(samples)) - 1])
    return {"runs": runs, "requests_per_run": requests_per_run, "concurrency": 1,
            "method": "in-process Flask test client (excludes network)",
            "median_ms_mean_of_runs": round(statistics.mean(medians), 3),
            "p95_ms_mean_of_runs": round(statistics.mean(p95s), 3),
            "p95_ms_range": [round(min(p95s), 3), round(max(p95s), 3)]}


def main() -> None:
    results = {
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "flask": version("flask"), "model": "none (rule-based)"},
        "classification": classification_benchmark(),
        "context_retention": context_retention(),
        "approval_safety": approval_safety(),
        "latency": latency(),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))
    print("Saved to", OUT)


if __name__ == "__main__":
    main()
