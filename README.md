# Urban Heat-Sensor Calibration and Anomaly-Review Assistant

BITS Pilani WILP, S1-26_AIMLCZG521 Conversational AI, Group 57. Phase I.

## Purpose
Distinguish sensor drift from a genuine local heat event using calibration history and nearby observations, through a multi-turn chat. **All data is synthetic and all actions are simulated.**

## Architecture
`preprocess → intent/entities → dialogue state → JSON repository → calibration + neighbour analysis → decision engine → status-tagged response`. See `docs/ARCHITECTURE.md` and `docs/PROJECT_APPROVAL.md`.

## Prerequisites
Python 3.10 or later, `pip`. CPU only. No API keys or model downloads. Internet is needed only to install packages.

## Setup
```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run
```bash
python -m src.app
```
Open http://127.0.0.1:5000/. Set `HOST` or `PORT` in the shell if your lab environment requires it. Use `HOST=0.0.0.0` only on a trusted network, because there is no authentication.

## Optional: LLM-based NLU
By default the assistant uses the regex parser and needs no GPU. Setting `USE_LLM=1` makes it parse each message with a local LLM through [Ollama](https://ollama.com), and fall back to regex on any failure.

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama serve &                                  # no systemd in the lab container
ollama pull qwen2.5:7b-instruct                 # about 4.7 GB, 4-bit
USE_LLM=1 python -m src.app                     # warms the model at start-up
```
On a lab GPU node (e.g. BITS Prayogshala, no systemd; a restart may give a fresh node): `bash scripts/start_ollama.sh` does all of the above and is safe to re-run.

- CONFIRM and CANCEL are always decided by regex, so the approval gate never depends on the model.
- The model returns JSON (`intent`, `sensor_ids`, `zone_id`, `time_phrase`). It is validated against closed lists; sensor IDs not written in the message are dropped; Python converts the time phrase to timestamps.
- If Ollama is down, slow (3 s per turn) or returns invalid JSON, the turn uses the regex result. The app still starts if the warm-up fails.
- Optional variables: `OLLAMA_URL`, `OLLAMA_MODEL`.

## API

| Method and path | Purpose |
|---|---|
| `GET /`, `GET /chat` | Web chat |
| `POST /chat`, `POST /api/chat` | `{"message": "...", "session_id": "..."}`; omit `session_id` on the first turn and reuse the returned one |
| `GET /api/health` | Status and dataset clock |
| `GET /api/sensors?zone=Z-RIVER` | Sensor metadata |

```bash
curl -s -X POST http://127.0.0.1:5000/api/chat \
  -H "Content-Type: application/json" -d '{"message":"Check HS-201 today"}'
```

## Sample inputs and outputs

| Input | Output |
|---|---|
| Check HS-201 today | SENSOR_DRIFT (confidence 0.95) |
| Is HS-101 seeing a heat event this afternoon? | LOCAL_HEAT_EVENT (0.92) |
| What about its neighbors? | Neighbour table for the active sensor |
| Log a recalibration check for it | PENDING_APPROVAL |
| confirm | SIMULATED ticket; nothing real executed |
| Check HS-999 today | FAILED, unknown sensor |

Full outputs: `docs/SAMPLE_TRANSCRIPTS.md`.

## Action statuses

| Status | Meaning |
|---|---|
| SUCCEEDED | A local read or analysis actually completed (the verdict may still be inconclusive) |
| SIMULATED | An approved ticket or alert was recorded in memory only |
| FAILED | The operation did not happen (includes a user cancellation) |
| PENDING_APPROVAL | Waiting; nothing has been created |

## Tests and reproduction
```bash
python -m pytest -v
python -m scripts.evaluate           # metrics
python -m scripts.evaluate_nlu --parser llm   # NLU accuracy (needs Ollama)
python -m scripts.time_nlu           # NLU and full-turn latency
python -m scripts.make_transcripts   # transcripts
python -m scripts.make_test_report   # expected vs actual table
python scripts/generate_data.py      # regenerate datasets (seed 57)
```

## Current Phase I limitations
- Regex intent detection covers a limited set of English phrasings; one sensor per question. The optional LLM NLU raises exact match from 0.429 to 0.714 but needs a GPU and Ollama.
- "Today" is relative to the dataset clock (2026-07-15 18:00), not the real date.
- Thresholds are hand-set and checked only on synthetic data.
- Confidence is a heuristic score, not a probability.
- Fixed baseline profiles do not model seasons or weather.
- Sessions and simulated records are in memory and lost on restart; concurrent requests on one session are not locked.
- No authentication or TLS; development server only.

## Module ownership

| Workstream | Member | Modules |
|---|---|---|
| A: Backend, data, reasoning | 1 | Data generator, repository, config |
| A | 2 | Calibration, neighbours, classifier, evaluation |
| B: Dialogue, UI, tests, docs | 3 | NLU, dialogue manager, session, actions |
| B | 4 | Flask app, responses, UI, tests, docs |

## Submission
```bash
git tag -a assignment-1 -m "Phase I submission"
git push origin main --tags
```
Each member commits their own work from their own account. See `CONTRIBUTIONS.md`.

## References
1. Flask documentation, https://flask.palletsprojects.com/
2. pytest documentation, https://docs.pytest.org/
3. Python `statistics` and `datetime`, https://docs.python.org/3/library/
4. Ollama, https://ollama.com; Qwen2.5 model card, https://huggingface.co/Qwen/Qwen2.5-7B-Instruct
5. R. W. Sinnott, "Virtues of the Haversine", *Sky and Telescope*, 68(2), 1984.

AI assistance: `docs/AI_DISCLOSURE.md`.
