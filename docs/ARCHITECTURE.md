# Architecture overview (Phase I)

The component diagram (Figure 1), module interfaces, dialogue state and technology decision table are in [PROJECT_APPROVAL.md](PROJECT_APPROVAL.md), section 4.

## User-to-response sequence

**Figure 2. One chat turn**

```mermaid
sequenceDiagram
    participant U as User
    participant F as Flask
    participant D as DialogueManager
    participant E as Classifier
    participant R as Repository
    U->>F: POST /api/chat {message, session_id}
    F->>D: handle()
    D->>D: preprocess, intent, entities, validate, update context
    alt slot missing
        D-->>F: clarification (no action)
    else complete
        D->>E: classify(sensor, window)
        E->>R: readings, calibration, neighbours
        E-->>D: decision + reasoning
        D-->>F: reply + action status
    end
    F-->>U: JSON
```

## NLU step (regex by default, optional LLM)

```mermaid
flowchart LR
    M[message] --> R[regex parse]
    R -->|CONFIRM or CANCEL| OUT[parsed input]
    R -->|USE_LLM=0| OUT
    R -->|USE_LLM=1| L[Qwen 2.5 7B via Ollama, T=0, JSON]
    L --> V{valid JSON, closed lists, IDs present in text?}
    V -->|yes| OUT
    V -->|no, error or timeout| R2[use regex result] --> OUT
```

The LLM only reads the request. Every verdict still comes from the rule-based engine below, and every record still needs an explicit regex-matched approval.

## Decision rules

Delta = reading minus the sensor's calibrated baseline for that hour. The peak is the 3 consecutive hours with the largest absolute mean delta. Neighbours are measured over those same hours.

| Order | Condition | Result |
|---|---|---|
| 1 | Under 70% hourly coverage, or no 3 consecutive readings | Inconclusive |
| 2 | Peak magnitude under 2.0 °C | Normal |
| 3 | Fewer than 2 eligible neighbours | Inconclusive |
| 4 | Positive peak and at least 60% of neighbours corroborate | Local heat event |
| 5 | At most 34% corroborate, gap at least 2.0 °C, and calibration overdue, unhealthy, or drift curve explains at least 50% of the gap | Sensor drift or fault |
| 6 | Anything else | Inconclusive |

A neighbour corroborates when it moves in the same direction by at least max(2.0 °C, 50% of the target delta). Neighbours with gaps, health flags or overdue/missing calibration are excluded and listed.

Confidence is a documented heuristic capped at 0.95. It is **not** a calibrated probability.

## Data model

| File | Content |
|---|---|
| `sensors.json` | 16 sensors, 5 zones, coordinates, model, health flags, 24-hour baseline profile, drift curves |
| `readings.json` | Hourly readings, 13 to 15 July 2026 |
| `calibration_history.json` | Interval, grace period, calibration records |
| `maintenance_log.json` | Inspection, fault and calibration notes |

| Seeded scenario | Sensor |
|---|---|
| Heat-island spike | HS-101 to HS-104 |
| Gradual drift, overdue | HS-201 |
| Isolated spike, healthy on paper | HS-301 |
| Faulty unit | HS-302 |
| No neighbours | HS-401 |
| Data gap | HS-501 |
| No calibration history | HS-502 |

All data is synthetic (seed 57); coordinates are placed in open ocean.

## Deployment
A single Flask development server process, bound to 127.0.0.1 by default. This suits a course demonstration. It is not a production deployment: it has no authentication, TLS or multi-process session sharing.
