"""Multi-turn dialogue and session-state manager."""
from __future__ import annotations

from datetime import datetime

from . import config, nlu, responses
from .actions import ALERT, TICKET, ActionResult, ActionSimulator, ActionStatus
from .calibration import assess_calibration
from .classifier import classify
from .neighbors import compare_neighbors
from .repository import Repository
from .session import SessionState, SessionStore

# Slots each intent needs before it can run.
REQUIRED = {
    "ANALYZE": ("sensor_id", "time_window"),
    "NEIGHBORS": ("sensor_id", "time_window"),
    "EXPLAIN": ("sensor_id", "time_window"),
    "CALIBRATION": ("sensor_id",),
    "LOG_TICKET": ("sensor_id",),
    "ALERT": ("sensor_id",),
}
QUESTIONS = {
    "sensor_id": "which sensor ID (for example HS-201)",
    "time_window": "which time window ('today', 'yesterday', 'last 6 hours' or a date)",
}


class DialogueManager:
    def __init__(self, repo: Repository, sessions: SessionStore | None = None,
                 actions: ActionSimulator | None = None) -> None:
        self.repo = repo
        self.sessions = sessions or SessionStore()
        self.actions = actions or ActionSimulator(set(repo.sensors))
        self.data_start, self.data_end = repo.data_range()

    # --- public entry point ----------------------------------------------
    def handle(self, message: str, session_id: str | None = None) -> dict:
        state = self.sessions.get(session_id)
        state.turns += 1
        if not isinstance(message, str) or not nlu.preprocess(message):
            return self._reply(state, "Please type a question. " + responses.HELP, "error", "UNKNOWN")
        if len(message) > config.MAX_MESSAGE_CHARS:
            return self._reply(state, f"Message too long (limit {config.MAX_MESSAGE_CHARS} characters).",
                               "error", "UNKNOWN")
        parse_fn = nlu.llm_parse if config.USE_LLM else nlu.parse
        parsed = parse_fn(message, self.data_end, self.data_start, self.repo.zones())        
        intent = parsed.intent

        # Approval is only valid as the immediate next reply.
        expired = ""
        if state.pending_action and intent not in ("CONFIRM", "CANCEL"):
            expired = (f"The unapproved request for {state.pending_action['sensor_id']} was discarded "
                       "because approval must be the next reply.")
            state.pending_action = None
        if intent == "CANCEL" and parsed.sensor_ids and not (state.pending_action or state.pending_intent):
            intent = "ANALYZE"

        if intent == "RESET":
            fresh = SessionState(state.session_id, turns=state.turns)
            state.__dict__.update(fresh.__dict__)
            return self._reply(state, "Context cleared.", "info", intent)
        if intent in ("HELP", "GREETING") and not parsed.sensor_ids:
            return self._reply(state, responses.HELP, "info", intent)
        if intent == "CONFIRM":
            return self._confirm(state, parsed)
        if intent == "CANCEL" and (state.pending_action or state.pending_intent):
            return self._cancel(state)

        # Validate entities before they can enter the context.
        if len(parsed.sensor_ids) > 1:
            return self._reply(state, "Please ask about one sensor at a time: "
                               + " or ".join(parsed.sensor_ids) + "?", "clarification", intent)
        if parsed.sensor_ids and parsed.sensor_ids[0] not in self.repo.sensors:
            bad = parsed.sensor_ids[0]
            result = ActionResult("sensor_lookup", ActionStatus.FAILED,
                                  f"Unknown sensor ID {bad}.", bad)
            keep = f" I am still tracking {state.sensor_id}." if state.sensor_id else ""
            return self._reply(state, f"FAILED: sensor {bad} does not exist, so nothing was analysed. "
                               f"Say 'list sensors' to see valid IDs.{keep}", "error", intent, [result])
        if parsed.window_error:
            return self._reply(state, "FAILED: " + parsed.window_error, "error", intent,
                               [ActionResult("time_window", ActionStatus.FAILED, parsed.window_error)])

        self._update_context(state, parsed)
        notice = expired

        if intent == "LIST":
            return self._list(state, parsed.zone_id)

        # A reply that only fills slots resumes the pending request.
        if intent == "UNKNOWN" or (state.pending_intent and intent == "ANALYZE"
                                   and state.pending_intent != "ANALYZE"
                                   and len(parsed.text.split()) <= 3):
            if state.pending_intent and (parsed.sensor_ids or parsed.window):
                intent = state.pending_intent
            elif parsed.sensor_ids or parsed.window:
                intent = "ANALYZE"
            elif parsed.zone_id:
                return self._list(state, parsed.zone_id)
            else:
                return self._reply(state, "I can't help with that. " + responses.HELP,
                                   "out_of_scope", "UNKNOWN", prefix=notice)

        if intent == "CANCEL":
            return self._reply(state, "There is nothing pending to cancel.", "info", intent)

        missing = [s for s in REQUIRED[intent] if getattr(state, s) is None]
        if missing:
            state.pending_intent, state.awaiting = intent, missing
            question = "To do that I need " + " and ".join(QUESTIONS[m] for m in missing) + "."
            if "sensor_id" in missing and state.zone_id:  # targeted hint
                ids = ", ".join(s["sensor_id"] for s in self.repo.list_sensors(state.zone_id))
                question += f" Sensors in {state.zone_id}: {ids}."
            return self._reply(state, question, "clarification", intent, prefix=notice)

        state.pending_intent, state.awaiting = None, []
        handler = {"ANALYZE": self._analyze, "NEIGHBORS": self._neighbors, "EXPLAIN": self._explain,
                   "CALIBRATION": self._calibration, "LOG_TICKET": self._request_action,
                   "ALERT": self._request_action}[intent]
        return handler(state, intent, notice)

    # --- context ---------------------------------------------------------
    def _update_context(self, state: SessionState, parsed: nlu.ParsedInput) -> None:
        if parsed.sensor_ids:
            new_id = parsed.sensor_ids[0]
            if new_id != state.sensor_id:
                state.last_decision = None
            state.sensor_id = new_id
            state.zone_id = self.repo.sensors[new_id]["zone_id"]
        elif parsed.zone_id:
            # Never silently reuse a sensor that belongs to a different zone.
            if state.sensor_id and self.repo.sensors[state.sensor_id]["zone_id"] != parsed.zone_id:
                state.sensor_id, state.last_decision = None, None
            state.zone_id = parsed.zone_id
        if parsed.window:
            if state.time_window and parsed.window.to_dict() != state.time_window.to_dict():
                state.last_decision = None
            state.time_window = parsed.window

    # --- handlers --------------------------------------------------------
    def _decide(self, state: SessionState) -> dict:
        window = state.time_window
        state.last_decision = classify(self.repo, state.sensor_id, window.start, window.end).to_dict()
        return state.last_decision

    def _analyze(self, state, intent, notice):
        decision = self._decide(state)
        result = ActionResult("anomaly_analysis", ActionStatus.SUCCEEDED,
                              decision["classification"], state.sensor_id)
        return self._reply(state, responses.render_decision(decision, state.time_window.label),
                           "answer", intent, [result], {"decision": decision}, notice)

    def _explain(self, state, intent, notice):
        decision = state.last_decision or self._decide(state)
        text = (f"Why {decision['sensor_id']} was classified {decision['classification']} "
                f"({state.time_window.label}):\n" + "\n".join(
                    f"{i}. {step}" for i, step in enumerate(decision["reasoning"], 1)))
        result = ActionResult("explain_decision", ActionStatus.SUCCEEDED, "explained", state.sensor_id)
        return self._reply(state, text, "answer", intent, [result], {"decision": decision}, notice)

    def _neighbors(self, state, intent, notice):
        decision = state.last_decision or self._decide(state)
        comparison = decision["neighbors"]
        metrics = decision["metrics"]
        if "target_delta_c" not in metrics:
            result = ActionResult("neighbor_comparison", ActionStatus.FAILED,
                                  "Not enough target readings.", state.sensor_id)
            return self._reply(state, f"FAILED: {state.sensor_id} lacks enough readings in this window "
                               "to compare neighbours.", "error", intent, [result], prefix=notice)
        if comparison is None:  # NORMAL results skip the correlator, so run it on demand
            comparison = compare_neighbors(
                self.repo, state.sensor_id, datetime.fromisoformat(metrics["peak_start"]),
                datetime.fromisoformat(metrics["peak_end"]), metrics["target_delta_c"]).to_dict()
        usable = comparison["eligible_count"] > 0
        result = ActionResult("neighbor_comparison",
                              ActionStatus.SUCCEEDED if usable else ActionStatus.FAILED,
                              "compared" if usable else "No eligible neighbour data.", state.sensor_id)
        text = responses.render_neighbors(comparison, metrics["target_delta_c"])
        if not usable:
            text = "FAILED: no eligible neighbour data.\n" + text
        return self._reply(state, text, "answer" if usable else "error", intent, [result],
                           {"neighbors": comparison}, notice)

    def _calibration(self, state, intent, notice):
        as_of = state.time_window.end.date() if state.time_window else self.data_end.date()
        cal = assess_calibration(self.repo, state.sensor_id, as_of).to_dict()
        records = self.repo.calibration_records(state.sensor_id)
        text = responses.render_calibration(cal, records, self.repo.maintenance_entries(state.sensor_id))
        result = ActionResult("calibration_lookup", ActionStatus.SUCCEEDED, "retrieved", state.sensor_id)
        return self._reply(state, text, "answer", intent, [result], {"calibration": cal}, notice)

    def _request_action(self, state, intent, notice):
        kind = TICKET if intent == "LOG_TICKET" else ALERT
        verdict = (state.last_decision or {}).get("classification", "manual request, no analysis yet")
        reason = f"Requested in chat; latest assessment: {verdict}."
        result = self.actions.execute(kind, state.sensor_id, reason, approval_confirmed=False)
        if result.status is ActionStatus.PENDING_APPROVAL:
            state.pending_action = {"kind": kind, "sensor_id": state.sensor_id, "reason": reason}
        text = (f"{result.status.value}: {result.detail} Reply 'confirm' to approve a simulated "
                "record, or 'cancel'.")
        if verdict == "LOCAL_HEAT_EVENT" and kind == TICKET:
            text += " Note: the latest assessment indicates a real heat event, not drift."
        return self._reply(state, text, "confirmation_request", intent, [result], prefix=notice)

    def _confirm(self, state, parsed):
        pending = state.pending_action
        if not pending:
            result = ActionResult("approval", ActionStatus.FAILED, "Nothing is awaiting approval.")
            return self._reply(state, "FAILED: nothing is awaiting approval, so nothing was done.",
                               "error", "CONFIRM", [result])
        if parsed.sensor_ids and parsed.sensor_ids[0] != pending["sensor_id"]:
            result = ActionResult("approval", ActionStatus.FAILED, "Sensor mismatch.",
                                  parsed.sensor_ids[0])
            return self._reply(state, f"FAILED: the pending request is for {pending['sensor_id']}, not "
                               f"{parsed.sensor_ids[0]}. Nothing was done.", "error", "CONFIRM", [result])
        result = self._run_approved(state, pending)
        state.pending_action = None  # single use: a second 'confirm' cannot repeat it
        return self._reply(state, f"{result.status.value}: {result.detail}", "answer", "CONFIRM", [result])

    def _run_approved(self, state: SessionState, pending: dict) -> ActionResult:
        return self.actions.execute(pending["kind"], pending["sensor_id"], pending["reason"],
                                    approval_confirmed=True)

    def _cancel(self, state):
        actions = []
        if state.pending_action:
            actions.append(ActionResult(state.pending_action["kind"], ActionStatus.FAILED,
                                        "Cancelled by user before approval; nothing was created.",
                                        state.pending_action["sensor_id"]))
            text = "Cancelled. Nothing was created."
        else:
            text = "Cancelled the unfinished question."
        state.pending_action, state.pending_intent, state.awaiting = None, None, []
        return self._reply(state, text, "info", "CANCEL", actions)

    def _list(self, state, zone_id):
        rows = self.repo.list_sensors(zone_id)
        text = "Synthetic sensors:\n" + "\n".join(
            f"- {s['sensor_id']} ({s['zone_id']}, {s['status']})" for s in rows)
        return self._reply(state, text, "answer", "LIST",
                           [ActionResult("list_sensors", ActionStatus.SUCCEEDED, f"{len(rows)} sensors")])

    def _reply(self, state, text, response_type, intent, actions=None, data=None, prefix=""):
        return {
            "session_id": state.session_id,
            "reply": f"{prefix}\n{text}" if prefix else text,
            "response_type": response_type,
            "intent": intent,
            "actions": [a.to_dict() for a in (actions or [])],
            "data": data or {},
            "context": state.snapshot(),
        }
