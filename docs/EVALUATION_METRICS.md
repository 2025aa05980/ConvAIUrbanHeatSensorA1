# Evaluation metrics: definition, justification, results

Reproduce with `python -m scripts.evaluate` (writes `docs/results/phase1_metrics.json`).

| Metric | Definition | Why it matters here |
|---|---|---|
| Precision per class | Correct predictions of a class / all predictions of it | A false drift call hides a real heat event; a false heat call triggers a needless response |
| Recall per class | Correct predictions / all true cases | Shows how many real anomalies are missed or abstained on |
| Drift/heat swaps | Drift predicted as heat or the reverse | The most harmful error for this problem |
| Context retention accuracy | Turns where sensor and window match expectation / all scripted turns | Core conversational requirement |
| Approval violations | Records created without explicit approval | Action-status integrity |
| Latency median and p95 | Per-request time, 5 runs of 200 requests, concurrency 1 | Interactive usability |

## Measured results
Development-container run (Python 3.13.18, Flask 3.1.3). **Re-run on BITS Prayogshala and replace these figures with yours.**

| Class (100 cases each, seed 2026) | Precision | Recall | F1 |
|---|---|---|---|
| NORMAL | 0.800 | 1.000 | 0.889 |
| SENSOR_DRIFT | 1.000 | 0.670 | 0.802 |
| LOCAL_HEAT_EVENT | 1.000 | 0.780 | 0.876 |
| INCONCLUSIVE | 0.692 | 0.900 | 0.783 |

| Metric | Result | Target |
|---|---|---|
| Accuracy (400 cases) | 0.838 | at least 0.80 |
| Drift/heat swaps | 0 | at most 2% |
| Context retention | 14 of 14 turns | at least 95% |
| Approval violations (15 non-approving replies) | 0 | 0 |
| Latency (mean of run medians / run p95s) | 0.52 ms / 0.68 ms | p95 under 200 ms |

## Reading the results
- Drift recall is 0.67. About a quarter of drift cases are deliberately healthy on paper, and the engine abstains on isolated spikes without supporting evidence.
- Anomalies just under the 2.0 °C threshold, or pushed under it by noise, are reported normal. This lowers recall and NORMAL precision.
- The benchmark and the rules were written together on synthetic data. The figures show internal consistency, **not field accuracy**.
- Latency excludes network and browser time.

## Reproducibility record
| Item | Value |
|---|---|
| Model identifier | None (rule-based) |
| Quantization / inference framework / batch size | Not applicable; one request at a time |
| Library versions | `requirements.txt` |
| Seeds | Data 57, benchmark 2026 |
| Workload | 400 classification cases; 5 x 200 API requests |


## NLU evaluation (Member 3)
Reproduce with `python -m scripts.evaluate_nlu --parser regex|llm` and `python -m scripts.time_nlu` (results in `docs/results/`). Set: 42 hand-labelled utterances (`tests/data/nlu_eval.json`), written before the LLM prompt and not used to tune it.

| Metric | Regex | LLM (`qwen2.5:7b-instruct`, T=0, seed 57) |
|---|---|---|
| Exact match (all four fields right) | 0.429 | 0.714 (3 identical runs) |
| Intent accuracy | 0.452 | 0.762 |
| Sensor ID accuracy | 0.929 | 1.000 |
| Zone accuracy | 1.000 | 1.000 |
| Time-window accuracy | 0.929 | 0.929 |
| Use-case and multi-turn tests with `USE_LLM=1` | 13 of 13 | 13 of 13 |

| Latency, NVIDIA RTX PRO 4500 Blackwell, 42 x 3 turns | p50 | p95 | Target |
|---|---|---|---|
| Full turn, regex | 0.09 ms | 0.61 ms | under 200 ms |
| Full turn, LLM | 220 ms | 257 ms | under 5 s |
| Model load at start-up | 101 s first time; about 4 s when cached | | |

Reading the results:
- O6 (at least 0.90) is not met. Of 12 LLM failures, 5 come from the deliberate rule that CONFIRM/CANCEL stay regex, and 3 from time phrases outside the supported forms ("last night", "since 9").
- Items #17 and #25 carry inconsistent gold labels (group-condition questions labelled LIST and ANALYZE). They were left unchanged rather than tuned to.
- Temperature 0 is not fully deterministic on a GPU: one early run without a seed scored 0.738. With seed 57, three runs were identical.
