"""Context retention across turns."""
from tests.conftest import statuses


def test_sensor_and_window_retained(chat):
    chat("Check HS-101 today")
    why = chat("Why?")
    calibration = chat("Show its calibration history")
    for body in (why, calibration):
        assert body["context"]["sensor_id"] == "HS-101"
        assert body["context"]["time_window"]["label"] == "today"
        assert body["response_type"] == "answer"


def test_new_window_reuses_sensor(chat):
    chat("Check HS-101 today")
    body = chat("What about yesterday?")
    assert body["context"]["sensor_id"] == "HS-101"
    assert body["data"]["decision"]["classification"] == "NORMAL"


def test_new_sensor_reuses_window(chat):
    chat("Check HS-101 today")
    body = chat("What about HS-202?")
    assert body["data"]["decision"]["sensor_id"] == "HS-202"
    assert body["context"]["time_window"]["label"] == "today"


def test_pending_intent_resumes_after_clarification(chat):
    chat("Show me the neighbors")
    body = chat("HS-201 today")
    assert body["intent"] == "NEIGHBORS"
    assert "neighbors" in body["data"]


def test_switching_zone_drops_old_sensor(chat):
    chat("Check HS-201 today")
    body = chat("Check the central zone")
    assert body["response_type"] == "clarification"
    assert body["context"]["sensor_id"] is None
    assert "HS-101" in body["reply"]


def test_sessions_are_isolated(client):
    a = client.post("/api/chat", json={"message": "Check HS-201 today"}).get_json()
    b = client.post("/api/chat", json={"message": "What about its neighbors?"}).get_json()
    assert a["session_id"] != b["session_id"]
    assert b["response_type"] == "clarification"


def test_reset_clears_context(chat):
    chat("Check HS-201 today")
    assert chat("reset")["context"]["sensor_id"] is None
    assert statuses(chat("confirm")) == ["FAILED"]
