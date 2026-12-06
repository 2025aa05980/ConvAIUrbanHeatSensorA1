"""Latency check for objective O5: regex vs LLM, NLU only and full turn.
Usage:  python -m scripts.time_nlu            (warm the model first when timing the LLM)
Owner:  Member 3 (Kishore Namala)
"""
from __future__ import annotations

import json
import statistics
import subprocess
import time
from pathlib import Path

from src import config, nlu
from src.dialogue_manager import DialogueManager
from src.repository import Repository

ROOT = Path(__file__).resolve().parents[1]
EVAL_FILE = ROOT / "tests" / "data" / "nlu_eval.json"
OUT_FILE = ROOT / "docs" / "results" / "latency.json"
RUNS = 3


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))
    return ordered[index]


def summary(ms: list[float]) -> dict:
    return {"n": len(ms), "p50_ms": round(percentile(ms, 50), 2),
            "p95_ms": round(percentile(ms, 95), 2), "max_ms": round(max(ms), 2),
            "mean_ms": round(statistics.mean(ms), 2)}


def gpu_name() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "none"


def time_parser(parse, texts, now, start, zones) -> tuple[list[float], int]:
    ms, llm_count = [], 0
    for _ in range(RUNS):
        for text in texts:
            t0 = time.perf_counter()
            parsed = parse(text, now, start, zones)
            ms.append((time.perf_counter() - t0) * 1000)
            llm_count += parsed.source == "llm"
    return ms, llm_count


def time_full_turn(repo, texts, use_llm: bool) -> list[float]:
    config.USE_LLM = use_llm
    ms = []
    for run in range(RUNS):
        dm = DialogueManager(repo)
        for i, text in enumerate(texts):
            t0 = time.perf_counter()
            dm.handle(text, f"r{run}-{i}")
            ms.append((time.perf_counter() - t0) * 1000)
    return ms


def main() -> None:
    texts = [e["text"] for e in json.loads(EVAL_FILE.read_text())]
    repo = Repository()
    start, now = repo.data_range()
    zones = repo.zones()

    regex_ms, _ = time_parser(nlu.parse, texts, now, start, zones)
    llm_ms, llm_count = time_parser(nlu.llm_parse, texts, now, start, zones)
    report = {
        "gpu": gpu_name(),
        "model": nlu.OLLAMA_MODEL,
        "runs": RUNS,
        "llm_share": f"{llm_count}/{len(llm_ms)}",
        "nlu_regex": summary(regex_ms),
        "nlu_llm": summary(llm_ms),
        "full_turn_regex": summary(time_full_turn(repo, texts, use_llm=False)),
        "full_turn_llm": summary(time_full_turn(repo, texts, use_llm=True)),
    }
    print(json.dumps(report, indent=2))
    if llm_count < len(llm_ms):
        print(f"\nNote: {len(llm_ms) - llm_count} LLM calls used regex (CONFIRM/CANCEL bypass "
              "or fallback). If llm_share is 0, the model is not running or not warm.")
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(report, indent=2) + "\n")
    print(f"\nSaved to {OUT_FILE}")


if __name__ == "__main__":
    main()

