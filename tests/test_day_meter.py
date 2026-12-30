import inspect
import json
from types import SimpleNamespace as NS

from core import day_meter


class Time:
    def __init__(self):
        self.now = 1_798_000_000.0  # December 2026

    def __call__(self):
        return self.now


def make(tmp_path, limit=10, on=True):
    clock = Time()
    meter = day_meter.Meter(
        tmp_path / "meter.json",
        clock=clock,
        monotonic=clock,
        settings=lambda: (on, limit),
        threaded=False,
    )
    return meter, clock


def tokens(sent, got, **more):
    return NS(prompt_token_count=sent, response_token_count=got, **more)


def test_no_text_can_enter_the_file(tmp_path, monkeypatch):
    meter, _ = make(tmp_path)
    day_meter.know_tools(["web_search"])
    secret = "call Ana about the invoice"
    meter.tool(secret, 1.0, "done")
    meter.tool("web_search", 2.0, secret)
    meter.tool("web_search", secret, "done")
    meter.usage(secret, tokens(1, 1))
    meter.usage("gemini-live-1", tokens(secret, secret))
    meter.save()
    stored = meter.path.read_text(encoding="utf-8")
    assert secret not in stored
    month = json.loads(stored)["months"]["2026-12"]
    assert set(month["tools"]) == {"web_search", "other"}
    assert set(month["tokens"]) == {"other", "gemini-live-1"}
    # No recording function has a place for words.
    for name in ("asked", "first_word", "first_sound", "ready", "handover"):
        assert not inspect.signature(getattr(meter, name)).parameters


def test_sums(tmp_path):
    meter, clock = make(tmp_path)
    day_meter.know_tools(["web_search"])
    for seconds in (1.0, 3.0):
        meter.asked()
        clock.now += seconds
        meter.first_word()
        meter.first_word()
        meter.turn_over(spoke=True)
    meter.turn_over(spoke=True)
    meter.tool("web_search", 1.5, "done")
    meter.tool("web_search", 0.5, "failed")
    sound = [NS(modality="MediaModality.AUDIO", token_count=1_000_000)]
    meter.usage(
        "models/gemini-live-1",
        tokens(2_000_000, 1_000_000, prompt_tokens_details=sound),
    )
    month = meter.month()
    assert month["first_word"] == [1.0, 3.0]
    assert month["unasked"] == 1
    assert month["tools"]["web_search"] == {"n": 2, "failed": 1, "seconds": 2.0}
    assert day_meter.spending(month) == (3.00 + 0.75 + 4.50, 0)


def test_a_missing_token_count_is_unknown_not_zero(tmp_path):
    meter, _ = make(tmp_path)
    meter.usage("gemini-3.8-flash", None, expected=True)
    assert day_meter.spending(meter.month()) == (None, 1)
    meter.usage("some-new-model", tokens(5, 5))
    assert day_meter.spending(meter.month()) == (None, 2)


def test_warnings_once_each_and_the_limit(tmp_path):
    meter, _ = make(tmp_path, limit=10)
    said = []
    meter.notify = said.append
    half = tokens(0, 250_000)  # $5 of gemini-4-carbon output
    meter.usage("gemini-4-carbon", half)
    assert not meter.over_limit()
    meter.usage("gemini-4-carbon", tokens(0, 150_000))
    meter.usage("gemini-4-carbon", tokens(0, 1))
    meter.usage("gemini-4-carbon", half)
    meter.drain()
    assert [line.split("%")[0][-3:].strip() for line in said] == ["50", "80", "100"]
    assert meter.over_limit()


def test_switched_off_records_nothing(tmp_path):
    meter, _ = make(tmp_path, on=False)
    meter.usage("gemini-live-1", tokens(1, 1))
    meter.save()
    assert not meter.path.exists()
    assert not meter.over_limit()


def test_background_work_pauses_at_the_limit(monkeypatch):
    import pytest

    from core.tasks import brain

    monkeypatch.setattr(day_meter, "over_limit", lambda: True)
    with pytest.raises(brain.NoModel) as refused:
        brain.ask("system", [], None)
    assert refused.value.transient


def test_the_page_lists_the_figures(tmp_path, monkeypatch):
    from jarvis_core.records import Records

    meter, _ = make(tmp_path)
    meter.usage("gemini-live-1", tokens(1_000_000, 0))
    monkeypatch.setattr(day_meter, "METER", meter)
    rows = {r.id: r.note for r in Records(NS()).sheet("meter").records}
    assert rows["money"].startswith("$0.75")
    assert "sound" in rows and "saved" in rows
