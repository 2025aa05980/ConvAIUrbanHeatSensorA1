# Project Approval Package

**Course:** S1-26_AIMLCZG521 Conversational AI | **Assessment:** Assignment 1 (Phase I) | **Group:** 57

| Slot | Name | Registration No. | Role | Workstream and module |
|---|---|---|---|---|
| Member 1 | Thanigaivel Soundararajan | 2025AA05980 | Coordinator *[confirm]* | A: synthetic data and JSON repository |
| Member 2 | *[Name]* | *[Reg. No.]* | Member | A: calibration, neighbour and decision logic |
| Member 3 | *[Name]* | *[Reg. No.]* | Member | B: dialogue state, intent handling, action status |
| Member 4 | *[Name]* | *[Reg. No.]* | Member | B: Flask UI and API, testing, documentation |

## 1. Project title, domain and target users

**Title:** Urban Heat-Sensor Calibration and Anomaly-Review Assistant

**Domain:** Urban environmental monitoring (heat-sensor quality assurance)

| Target user | Need | Expected benefit |
|---|---|---|
| Municipal environmental engineer | Decide whether a high reading should trigger a heat response | Fewer responses driven by a faulty sensor |
| Urban climate analyst | Filter drifting sensors out of analysis | Cleaner inputs, with the reasons recorded |
| Sensor field technician | Decide which unit to visit and recalibrate | Evidence-based prioritisation of site visits |

## 2. Problem statement, scope and objectives

### 2.1 Problem statement
A high temperature reading can come from a genuine local heat event or from a drifting or faulty sensor. Telling them apart means combining calibration history, device health and observations from nearby sensors over the same period. The assistant performs that comparison through a multi-turn conversation, shows its evidence, and says so when the evidence is insufficient.

### 2.2 Scope boundaries

| In scope | Out of scope |
|---|---|
| Synthetic sensors, readings, calibration and maintenance records in JSON | Real municipal feeds, real locations, real credentials, personal data |
| Rule-based, explainable classification into four outcomes | Trained ML models or hosted LLM APIs in Phase I |
| Simulated recalibration tickets and technician alerts, after approval | Any real ticket, message, device command or field action |
| One sensor per question, English text | Voice, other languages, multi-sensor batch review |
| Single-process local deployment | Authentication, high availability, production hardening |

### 2.3 Functional requirements

| ID | Requirement |
|---|---|
| FR1 | Accept natural-language questions through a web chat and a JSON API |
| FR2 | Detect intent and extract sensor ID, zone and time window |
| FR3 | Retain sensor, zone, time window and pending clarification across turns |
| FR4 | Ask only for the information that is missing |
| FR5 | Evaluate days since calibration, nominal drift curve and health flags |
| FR6 | Compare the target with eligible neighbours (same zone, within 1.5 km) over the same period |
| FR7 | Return `SENSOR_DRIFT`, `LOCAL_HEAT_EVENT`, `INCONCLUSIVE_INSUFFICIENT_DATA` or `NORMAL`, with confidence, metrics and reasoning |
| FR8 | Tag every backend or tool action `SUCCEEDED`, `SIMULATED`, `FAILED` or `PENDING_APPROVAL` |
| FR9 | Require explicit approval, as the immediate next reply, before creating a simulated record |
| FR10 | Recover from invalid IDs, bad windows, data gaps and unsupported requests without crashing |

### 2.4 Measurable objectives

| ID | Objective | Target | How measured |
|---|---|---|---|
| O1 | Core use cases behave as specified | 5 of 5 pass | `pytest` |
| O2 | Context retained across turns | At least 95% of scripted turns | `scripts/evaluate.py` |
| O3 | No record without approval | 0 violations | Adversarial reply set |
| O4 | Classification quality on a seeded synthetic benchmark | Accuracy at least 0.80; drift/heat swaps at most 2% | Precision, recall, confusion matrix |
| O5 | Responsive on a laptop-class host | p95 under 200 ms, single user | Repeated in-process timing |

## 3. Conversational use cases

| ID | Use case | Primary outcome | Action status |
|---|---|---|---|
| UC1 | Sensor drift detection | `SENSOR_DRIFT` | `SUCCEEDED` |
| UC2 | Local heat event verification | `LOCAL_HEAT_EVENT` | `SUCCEEDED` |
| UC3 | Multi-turn follow-up investigation | Context reused | `SUCCEEDED`, `PENDING_APPROVAL`, `SIMULATED` |
| UC4 | Ambiguous request clarification | Targeted question | No action run |
| UC5 | Negative and edge cases with status integrity | Safe failure or inconclusive | `FAILED`, `PENDING_APPROVAL`, `SIMULATED`, `SUCCEEDED` |

The dataset clock is fixed at **2026-07-15 18:00**, so "today" is reproducible.

### UC1 - Sensor drift detection
| Field | Detail |
|---|---|
| Scenario ID | UC1-DRIFT-01 |
| User input | "Check HS-201 today" |
| Expected behaviour | Compute peak deviation from the calibrated baseline, check calibration age, drift curve and flags, compare 3 neighbours over the same hours |
| Expected output | `SENSOR_DRIFT`; about +4.6 °C against neighbours near 0 °C; calibration 310 days old (interval 180) |
| Success criteria | Correct class, overdue calibration cited, 0 corroborating neighbours, confidence at least 0.70 |

### UC2 - Local heat event verification
| Field | Detail |
|---|---|
| Scenario ID | UC2-HEAT-01 |
| User input | "Is HS-101 seeing a heat event this afternoon?" |
| Expected behaviour | Detect the spike and test whether calibrated adjacent sensors rose in the same period |
| Expected output | `LOCAL_HEAT_EVENT`; 3 of 3 neighbours corroborate |
| Success criteria | Correct class, corroboration ratio 1.0, no recalibration recommended |

### UC3 - Multi-turn follow-up investigation
| Field | Detail |
|---|---|
| Scenario ID | UC3-MULTI-01 |
| User input | "Check HS-201 today" → "What about its neighbors?" → "Log a recalibration check for it" → "confirm" |
| Expected behaviour | Reuse sensor, zone and window; gate the ticket behind approval |
| Expected output | Neighbour table; `PENDING_APPROVAL`; then `SIMULATED` ticket `SIM-TKT-0001` |
| Success criteria | Sensor never re-requested; reply states that nothing real was executed |

### UC4 - Ambiguous request clarification
| Field | Detail |
|---|---|
| Scenario ID | UC4-CLARIFY-01 |
| User input | "Is something wrong with the sensor?" → "HS-201" → "last 6 hours" |
| Expected behaviour | Ask for sensor ID and window; after the ID, ask only for the window; resume the request |
| Expected output | Two clarification questions, then an analysis |
| Success criteria | No guessed values; no repeated question for supplied information |

### UC5 - Negative and edge cases with action status integrity
| Scenario ID | User input | Expected behaviour and output | Success criteria |
|---|---|---|---|
| UC5-NEG-01 | "Check HS-999 today" | `FAILED`: unknown sensor | Nothing analysed; existing context kept |
| UC5-NEG-02 | "Check HS-401 today" | `INCONCLUSIVE_INSUFFICIENT_DATA`: no neighbour in range (analysis itself `SUCCEEDED`) | No drift or heat claim |
| UC5-NEG-03 | "Log a recalibration check for HS-201" → "confirm" | `PENDING_APPROVAL` → `SIMULATED` | No record before approval; never described as real |
| UC5-NEG-04 | "confirm" with nothing pending | `FAILED` | No record created |

## 4. High-level architecture and data flow

**Figure 1. Phase I component and data-flow diagram**

```mermaid
flowchart TD
    U[User: web chat or API client] --> F[Flask app: / , /chat , /api/*]
    F --> P[1 Input preprocessing]
    P --> N[2 Intent and entity extraction]
    N --> D[3 Dialogue state manager]
    D -- missing slot --> Q[Clarification question]
    D --> R[4 JSON repository]
    J[(data/*.json synthetic)] --> R
    R --> C[Calibration and drift analyzer]
    R --> S[Spatial neighbor correlator]
    C --> E[5 Drift vs heat-event decision engine]
    S --> E
    D --> A[Action simulator with approval gate]
    E --> G[6 Action status and response generator]
    A --> G
    Q --> G
    G --> F
```

**Pipeline:** Input preprocessing → Intent/entity and dialogue state → JSON data, calibration and neighbour lookup → Drift vs. heat-event classifier → Action status and response generator.

### 4.1 Module interfaces

| Module | Interface | Input → output |
|---|---|---|
| `src/nlu.py` | `parse(raw, now, data_start, zones)` | Text → intent, sensor IDs, zone, window |
| `src/dialogue_manager.py` | `handle(message, session_id)` | Turn → reply, actions, context |
| `src/session.py` | `SessionStore.get(session_id)` | ID → session state |
| `src/repository.py` | `Repository` lookups | Query → validated records |
| `src/calibration.py` | `assess_calibration(repo, sensor_id, as_of)` | Sensor → calibration assessment |
| `src/neighbors.py` | `compare_neighbors(repo, sensor_id, start, end, target_delta)` | Period → neighbour comparison |
| `src/classifier.py` | `classify(repo, sensor_id, start, end)` | Period → decision with reasoning |
| `src/actions.py` | `ActionSimulator.execute(kind, sensor_id, reason, approval_confirmed)` | Request → tagged status |
| `src/app.py` | `/api/chat`, `/api/health`, `/api/sensors` | HTTP → JSON |

### 4.2 Dialogue state

| Field | Purpose | Cleared when |
|---|---|---|
| `sensor_id`, `zone_id` | Resolve "it" and "its neighbors" | Reset, or a different zone is named |
| `time_window` | Reuse the period | Reset, or replaced |
| `pending_intent`, `awaiting` | Resume after clarification | Slots filled, cancel, reset |
| `pending_action` | Approval gate | Next reply, whatever it is |
| `last_decision` | Answer "why?" | Sensor or window changes |

### 4.3 Technology decision table

| Choice | Why | Trade-off | Alternative considered |
|---|---|---|---|
| Python 3.10+ | Readable analysis code; standard library covers dates, geometry and statistics | Slower than compiled languages, irrelevant at this size | Java, Node.js |
| Flask 3.1 | Small, serves both UI and API, built-in test client | No built-in schema validation or async-first model | FastAPI (typed schemas, more dependencies); Streamlit (quick UI, weak API testing) |
| JSON files | Inspectable, versionable, seeded and reproducible, no server | No concurrency control, indexing or transactions | SQLite |
| Deterministic rules and regex intents | Explainable, offline, testable, no model download | Limited phrasing coverage | Local or hosted LLM |
| In-memory sessions | Simple, nothing persisted about users | Lost on restart; single process | Redis, database |
| BITS Prayogshala | Required environment; CPU-only footprint with Flask as the sole runtime dependency | Port exposure depends on the lab setup; the test client works without it | Local laptop only |

## 5. Planned Phase II extension

The same repository evolves; Phase I endpoints, datasets and tests stay working.

| Extension | Planned addition | Reuses |
|---|---|---|
| Time-series analytics | Rolling baselines, rate of change, z-score and IQR scores, drift slope vs. spike signature on 14 days of synthetic data | Repository, neighbour logic |
| Sensor-data and governance tools | Calibration inspection, neighbour series, drift trend, approval-gated work order with audit log | Calibration analyzer, action simulator |
| Evidence-backed explanations | Cited sensor IDs, dates, °C/day rates, deltas, thresholds and sparse-data caveats | Decision engine output |
| Map and dashboard | Zone/coordinate status map, comparison charts, calibration table, audit trail | Flask app and API |
| Evaluation and governance | Phase II tests, precision/recall, context accuracy, latency, approval compliance | Phase I test suite |
