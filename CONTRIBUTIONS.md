# Individual contributions (Group 57)

Fill every bracket from real work. Commit IDs must come from your own `git log`.

## Contribution matrix

| Member                                                 | Registration No. | Technical contribution               | Files / functions                                                                    | Video timestamp | Demonstrated component            | Repository evidence |
| ------------------------------------------------------ | ---------------- | ------------------------------------ | ------------------------------------------------------------------------------------ | --------------- | --------------------------------- | ------------------- |
| 1: Thanigaivel Soundararajan (coordinator _[confirm]_) | 2025AA05980      | Workstream A: data and repository    | `scripts/generate_data.py`, `data/`, `src/repository.py`, `src/config.py`            | _[mm:ss-mm:ss]_ | Data generation, corrupt-row test | _[commit IDs]_      |
| 2: Mehul Kumar Wani                                    | 2025AA05133    | Workstream A: anomaly reasoning      | `src/calibration.py`, `src/neighbors.py`, `src/classifier.py`, `scripts/evaluate.py` | _[mm:ss-mm:ss]_ | UC1, UC2, benchmark               | `9744792`           |
| 3: Kishore Namala                                      | 2025AA05452      | Workstream B: dialogue and actions   | `src/nlu.py`, `src/dialogue_manager.py`, `src/session.py`, `src/actions.py`          | _[mm:ss-mm:ss]_ | UC3, UC4, approval gate           | `d4c6b8e`, `91a59b0`, `f1d6e7f`, `4ece530`, `a5b41ba`, `1a0e5c7`, `5889e56`, `96d4b88`, `bd95326`, `b6ab975`, `1de2b09`; PR #9 |
| 4: Ved Prakash                                           | 2025AA05979        | Workstream B: interface, tests, docs | `src/app.py`, `src/responses.py`, `templates/`, `static/`, `tests/`, `docs/`         | _[mm:ss-mm:ss]_ | Startup, API, UC5, pytest         | _[commit IDs]_      |


## Challenge and resolution (each member writes their own)

| Member | Challenge | Resolution |
| ------ | --------- | ---------- |
| 1      | _[ ]_     | _[ ]_      |
| 2      | _[ ]_     | _[ ]_      |
| 3      | With USE_LLM=1 the LLM invented sensor IDs (e.g. HS-102 for "its"), which overwrote the session sensor and broke multi-turn context | Added a grounding check that keeps only IDs written in the message, and clarified ANALYZE vs LIST; live use-case tests 13/13; exact match 0.429 -> 0.714 |
| 4      | _[ ]_     | _[ ]_      |

## Declaration

We declare that the identified contributions are accurate, code and evaluation evidence are authentic, AI assistance is disclosed, and every member can explain and reproduce their own work.

| Member | Registration No. | Owned source files / tasks | Commit IDs / evidence | Signature / date |
| ------ | ---------------- | -------------------------- | --------------------- | ---------------- |
| 1      | 2025AA05980      | `scripts/generate_data.py`, `data/`, `src/repository.py`, `src/config.py` ; Data generation, corrupt-row test clean-up | 'd2bc7e4' | _[ ]_            |
| 2      | 2025AA05133      | `src/calibration.py`, `src/neighbors.py`, `src/classifier.py`, `scripts/evaluate.py`; UC1, UC2, benchmark | `9744792`             | _[ ]_            |
| 3      | 2025AA05452      | `src/nlu.py` (llm_parse, warm_up), `src/dialogue_manager.py` (USE_LLM), `tests/test_llm_nlu.py`, `scripts/evaluate_nlu.py`, `scripts/time_nlu.py`, `tests/data/nlu_eval.json`; LLM NLU with regex fallback, approval gate | `d4c6b8e`, `91a59b0`, `f1d6e7f`, `4ece530`, `a5b41ba`, `1a0e5c7`, `5889e56`, `96d4b88`, `bd95326`, `b6ab975`, `1de2b09`; PR #9 | Kishore Namala, 2026-12-06 |
| 4      | 2025AA05979      | _[ ]_                      | _[ ]_                 | _[ ]_            |
