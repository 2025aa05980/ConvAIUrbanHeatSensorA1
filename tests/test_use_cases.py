"""The five approved use cases (UC1-UC5)."""
from tests.conftest import statuses


def test_uc1_sensor_drift(chat):
    body = chat("Check HS-201 today")
    decision = body["data"]["decision"]
    assert decision["classification"] == "SENSOR_DRIFT"
    assert decision["calibration"]["overdue"] is True
    assert decision["metrics"]["corroborating_neighbors"] == 0
    assert decision["confidence"] >= 0.7
    assert statuses(body) == ["SUCCEEDED"]


def test_uc2_local_heat_event(chat):
    body = chat("Is HS-101 seeing a heat event this afternoon?")
    decision = body["data"]["decision"]
    assert decision["classification"] == "LOCAL_HEAT_EVENT"
    assert decision["metrics"]["eligible_neighbors"] == 3
    assert decision["metrics"]["corroboration_ratio"] == 1.0
    assert statuses(body) == ["SUCCEEDED"]


def test_uc3_follow_up_keeps_context(chat):
    chat("Check HS-201 today")
    neighbors = chat("What about its neighbors?")
    assert neighbors["response_type"] == "answer"
    assert neighbors["data"]["neighbors"]["sensor_id"] == "HS-201"
    ticket = chat("Log a recalibration check for it")
    assert statuses(ticket) == ["PENDING_APPROVAL"]
    assert ticket["actions"][0]["sensor_id"] == "HS-201"
    done = chat("confirm")
    assert statuses(done) == ["SIMULATED"]
    assert "No real ticket" in done["reply"]


def test_uc4_ambiguous_request_asks_only_for_missing_slots(chat):
    first = chat("Is something wrong with the sensor?")
    assert first["response_type"] == "clarification"
    assert first["context"]["awaiting"] == ["sensor_id", "time_window"]
    assert first["actions"] == []
    second = chat("HS-201")
    assert second["context"]["awaiting"] == ["time_window"]
    assert "which sensor ID" not in second["reply"]
    third = chat("last 6 hours")
    assert third["data"]["decision"]["classification"] == "SENSOR_DRIFT"


def test_uc5_invalid_sensor_fails_without_claiming_success(chat):
    body = chat("Check HS-999 today")
    assert statuses(body) == ["FAILED"]
    assert "does not exist" in body["reply"]
    assert body["context"]["sensor_id"] is None


def test_uc5_isolated_sensor_is_inconclusive(chat):
    body = chat("Check HS-401 today")
    assert body["data"]["decision"]["classification"] == "INCONCLUSIVE_INSUFFICIENT_DATA"
    assert body["data"]["decision"]["metrics"]["eligible_neighbors"] == 0
    assert statuses(chat("neighbors")) == ["FAILED"]
