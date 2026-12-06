"""LLM NLU tests (Member 3). No GPU or Ollama needed: the LLM call is faked."""
import pytest

from src import config, nlu
from src.dialogue_manager import DialogueManager
from src.repository import Repository


@pytest.fixture(scope="module")
def ctx():
    repo = Repository()
    start, end = repo.data_range()
    return {"repo": repo, "now": end, "start": start, "zones": repo.zones()}


def run(ctx, text):
    return nlu.llm_parse(text, ctx["now"], ctx["start"], ctx["zones"])


def fake_reply(**overrides):
    reply = {"intent": "ANALYZE", "sensor_ids": ["HS-303"], "zone_id": None, "time_phrase": None}
    reply.update(overrides)
    return lambda text: reply


def test_valid_llm_reply_is_used(monkeypatch, ctx):
    monkeypatch.setattr(nlu, "_call_ollama", fake_reply(time_phrase="last 6 hours"))
    parsed = run(ctx, "Is 303 ok over the last six hours?")
    assert parsed.source == "llm"
    assert parsed.intent == "ANALYZE"
    assert parsed.sensor_ids == ["HS-303"]
    assert (parsed.window.end - parsed.window.start).total_seconds() == 6 * 3600


def test_llm_down_falls_back_to_regex(monkeypatch, ctx):
    def down(text):
        raise OSError("connection refused")
    monkeypatch.setattr(nlu, "_call_ollama", down)
    parsed = run(ctx, "Check HS-201 today")
    assert parsed.source == "regex"
    assert parsed.intent == "ANALYZE"
    assert parsed.sensor_ids == ["HS-201"]


@pytest.mark.parametrize("bad", [
    {"intent": "DELETE_ALL"},          # not in the closed intent list
    {"zone_id": "Riverside"},          # zone name, not a zone ID
    {"sensor_ids": "HS-303"},          # string, not a list
    {"sensor_ids": ["303"]},           # wrong ID format
])
def test_invalid_llm_reply_falls_back(monkeypatch, ctx, bad):
    monkeypatch.setattr(nlu, "_call_ollama", fake_reply(**bad))
    assert run(ctx, "Is 303 ok?").source == "regex"


@pytest.mark.parametrize("text", ["confirm", "yes", "cancel"])
def test_confirm_and_cancel_never_reach_the_llm(monkeypatch, ctx, text):
    def must_not_be_called(text):
        raise AssertionError("CONFIRM/CANCEL must be decided by regex")
    monkeypatch.setattr(nlu, "_call_ollama", must_not_be_called)
    parsed = run(ctx, text)
    assert parsed.intent in ("CONFIRM", "CANCEL")
    assert parsed.source == "regex"


def test_use_llm_switch_routes_dialogue_manager(monkeypatch, ctx):
    monkeypatch.setattr(config, "USE_LLM", True)
    monkeypatch.setattr(nlu, "_call_ollama", fake_reply(sensor_ids=["HS-201"]))
    reply = DialogueManager(ctx["repo"]).handle("Why don't you check HS-201?", "t1")
    assert reply["intent"] == "ANALYZE"      # regex alone would say EXPLAIN


def test_warm_up_reports_failure_instead_of_crashing(monkeypatch):
    def unreachable(*args, **kwargs):
        raise OSError("no server")
    monkeypatch.setattr(nlu.urllib.request, "urlopen", unreachable)
    assert nlu.warm_up() is False



@pytest.mark.parametrize("text", ["Show its calibration history", "Check the central zone"])
def test_invented_sensor_ids_are_dropped(monkeypatch, ctx, text):
    monkeypatch.setattr(nlu, "_call_ollama", fake_reply(sensor_ids=["HS-102"]))
    parsed = run(ctx, text)
    assert parsed.source == "llm"
    assert parsed.sensor_ids == []


def test_shorthand_sensor_id_is_kept(monkeypatch, ctx):
    monkeypatch.setattr(nlu, "_call_ollama", fake_reply(sensor_ids=["HS-303"]))
    assert run(ctx, "Is 303 ok?").sensor_ids == ["HS-303"]
