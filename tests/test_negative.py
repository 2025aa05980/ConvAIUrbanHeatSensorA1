"""Negative and edge cases: graceful recovery, no false success."""
import json
import shutil

import pytest

from src import config
from src.actions import TICKET, ActionSimulator, ActionStatus
from src.dialogue_manager import DialogueManager
from src.repository import DataError, Repository
from tests.conftest import statuses


def test_confirm_with_nothing_pending(chat):
    assert statuses(chat("confirm")) == ["FAILED"]


def test_confirmation_cannot_be_replayed(chat, app):
    chat("Log a recalibration check for HS-201")
    chat("confirm")
    assert statuses(chat("confirm")) == ["FAILED"]
    assert len(app.extensions["dialogue"].actions.records) == 1


@pytest.mark.parametrize("reply", ["no", "cancel", "don't confirm", "no, confirm nothing",
                                   "yes but not now", "confirm?? not sure", "maybe"])
def test_non_approval_never_creates_record(chat, app, reply):
    chat("Log a recalibration check for HS-201")
    chat(reply)
    assert app.extensions["dialogue"].actions.records == []


def test_approval_expires_after_other_turn(chat, app):
    chat("Log a recalibration check for HS-201")
    chat("Check HS-101 today")
    assert statuses(chat("confirm")) == ["FAILED"]
    assert app.extensions["dialogue"].actions.records == []


def test_confirm_for_wrong_sensor_is_rejected(chat, app):
    chat("Log a recalibration check for HS-201")
    assert statuses(chat("confirm for HS-101")) == ["FAILED"]
    assert app.extensions["dialogue"].actions.records == []


@pytest.mark.parametrize("approval", [False, None, "true", 1])
def test_only_boolean_true_is_approval(approval):
    simulator = ActionSimulator({"HS-201"})
    result = simulator.execute(TICKET, "HS-201", "test", approval_confirmed=approval)
    assert result.status is ActionStatus.PENDING_APPROVAL
    assert simulator.records == []


def test_data_gap_is_inconclusive(chat):
    body = chat("Check HS-501 today")
    assert body["data"]["decision"]["classification"] == "INCONCLUSIVE_INSUFFICIENT_DATA"
    empty = chat("last 6 hours")
    assert empty["data"]["decision"]["metrics"]["readings_in_window"] == 0
    assert statuses(chat("neighbors")) == ["FAILED"]


def test_isolated_spike_on_healthy_sensor_is_not_called_drift(chat):
    body = chat("Check HS-301 today")
    assert body["data"]["decision"]["classification"] == "INCONCLUSIVE_INSUFFICIENT_DATA"


def test_faulty_sensor(chat):
    assert chat("Check HS-302 today")["data"]["decision"]["classification"] == "SENSOR_DRIFT"


@pytest.mark.parametrize("message", ["Check HS-201 on 2020-01-01", "Check HS-201 on 2026-13-45",
                                     "Check HS-201 last 0 hours"])
def test_bad_time_window(chat, message):
    body = chat(message)
    assert statuses(body) == ["FAILED"]
    assert body["context"]["time_window"] is None


def test_huge_window_does_not_crash(chat):
    assert chat("Check HS-201 last 9999 days")["response_type"] == "answer"


@pytest.mark.parametrize("message", ["", "   ", "x" * 501, "<script>alert(1)</script>",
                                     "'; DROP TABLE sensors; --", "book me a flight"])
def test_odd_input_is_handled(chat, app, message):
    body = chat(message)
    assert "SIMULATED" not in statuses(body)
    assert app.extensions["dialogue"].actions.records == []


def test_two_sensors_prompts_for_one(chat):
    assert chat("Check HS-101 and HS-201 today")["response_type"] == "clarification"


@pytest.mark.parametrize("payload", [None, [], {"msg": "hi"}, {"message": 5},
                                     {"message": "hi", "session_id": 7}])
def test_api_rejects_bad_payload(client, payload):
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 400
    assert response.get_json()["status"] == "FAILED"


def test_corrupt_rows_are_skipped(tmp_path):
    shutil.copytree(config.DATA_DIR, tmp_path, dirs_exist_ok=True)
    path = tmp_path / "readings.json"
    document = json.loads(path.read_text())
    document["readings"] += [{"sensor_id": "HS-101", "timestamp": "bad", "temperature_c": 1},
                             {"sensor_id": "HS-101", "timestamp": "2026-07-15T10:00:00",
                              "temperature_c": "ERR"}, "junk"]
    path.write_text(json.dumps(document))
    repo = Repository(tmp_path)
    assert repo.rejected_rows == {"HS-101": 2, "?": 1}
    assert DialogueManager(repo).handle("Check HS-101 today")["response_type"] == "answer"


def test_missing_dataset_raises_clear_error(tmp_path):
    with pytest.raises(DataError, match="sensors.json"):
        Repository(tmp_path)
