"""NLU evaluation: score a parser against tests/data/nlu_eval.json.

Usage:  python -m scripts.evaluate_nlu --parser regex
Owner:  Member 3 (Kishore Namala)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src import nlu
from src.repository import Repository

ROOT = Path(__file__).resolve().parents[1]
EVAL_FILE = ROOT / "tests" / "data" / "nlu_eval.json"
OUT_DIR = ROOT / "docs" / "results"
FIELDS = ("intent", "sensor_ids", "zone_id", "window")


def window_to_pair(window) -> list[str] | None:
    if window is None:
        return None
    return [window.start.isoformat(timespec="minutes"), window.end.isoformat(timespec="minutes")]


def score_entry(entry: dict, parsed) -> dict:
    got = {
        "intent": parsed.intent,
        "sensor_ids": parsed.sensor_ids,
        "zone_id": parsed.zone_id,
        "window": window_to_pair(parsed.window)
    }
    wrong = [f for f in FIELDS if entry[f] != got[f]]
    return {
        "id": entry["id"],
        "text": entry["text"],
        "wrong": wrong,
        "got": got,
        "source": parsed.source,
    }


def summarise(results: list[dict], entries: list[dict]) -> dict:
    n = len(entries)
    field_accuracy = {
        f: round(sum(1 for r in results if f not in r["wrong"]) / n, 3)
        for f in FIELDS
    }
    exact = sum(1 for r in results if not r["wrong"])
    agree = sum(1 for r,e in zip(results,entries) if (not r["wrong"]) == e["regex_should_pass"])

    return {
        "n": n,
        "field_accuracy": field_accuracy,
        "exact_match": round(exact/n,3),
        "prediction_agreement": round(agree/n,3)
    }


def get_parser(name: str):
    if name == "regex":
        return nlu.parse
    if name == "llm":
        return nlu.llm_parse
    raise SystemExit(f"Unknown parser '{name}'. Use regex or llm.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--parser", default="regex")
    args = ap.parse_args()

    entries = json.loads(EVAL_FILE.read_text())
    repo = Repository()
    data_start, data_end = repo.data_range()
    zones = repo.zones()
    parse = get_parser(args.parser)

    results = [score_entry(e, parse(e["text"], data_end, data_start, zones)) for e in entries]
    print(f"Parsed by LLM: {sum(r['source'] == 'llm' for r in results)}/{len(results)}")
    summary = summarise(results, entries)

    print(json.dumps(summary, indent=2))
    print("\nFailures:")
    for r in results:
        if r["wrong"]:
            print(f"  #{r['id']:>2} {r['text'][:55]:<55} wrong={r['wrong']}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"nlu_eval_{args.parser}.json"
    out.write_text(json.dumps({"summary": summary, "results": results}, indent=2))
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
