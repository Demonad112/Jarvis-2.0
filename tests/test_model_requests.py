"""One-shot model requests: how an answer is read, and who may send one."""

import json
import re
from pathlib import Path

import pytest

from core import gemini
from plugins import chat_takeover, excel_writer

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "reply, value",
    [
        ('{"a": [1, 2]}', {"a": [1, 2]}),
        ('```json\n{"a": 1}\n```', {"a": 1}),
        ("[1, 2]", [1, 2]),
        ('Here it is: [{"a": 1}, {"a": 2}]', [{"a": 1}, {"a": 2}]),
        ('As asked [see below]: {"a": 1}', {"a": 1}),
        ("7", 7),
        ("I cannot do that.", None),
        ("", None),
        ("] {", None),
    ],
)
def test_the_json_in_a_reply_is_found(monkeypatch, reply, value):
    monkeypatch.setattr(gemini, "text", lambda *_a, **_k: reply)
    assert gemini.as_json("x") == value


# The conversation itself, and a chat that stays open for hours. Every wait in
# both has its own limit.
_OWN_CLIENT = {
    "core/gemini.py",
    "core/live_session.py",
    "plugins/chat_takeover.py",
    "tools/benchmarks/live_latency.py",
}


def test_nobody_else_builds_a_client():
    """Past core.gemini a request has no time limit and no second model."""
    found = set()
    for folder in ("actions", "core", "gui", "jarvis_core", "plugins", "tools"):
        for file in (ROOT / folder).rglob("*.py"):
            for line in file.read_text(encoding="utf-8-sig").splitlines():
                if re.match(r"\s*[^#`]*=\s*genai\.Client\(", line) or re.match(
                    r"\s*return genai\.Client\(", line
                ):
                    found.add(file.relative_to(ROOT).as_posix())
    assert found == _OWN_CLIENT


def test_a_spreadsheet_is_planned_through_core_gemini(monkeypatch):
    asked = {}

    def answer(contents, **kwargs):
        asked.update(kwargs)
        return {"headers": ["a"], "rows": [[1]]}

    monkeypatch.setattr(gemini, "as_json", answer)
    assert excel_writer._build_spec("numbers")["headers"] == ["a"]
    assert asked["timeout_ms"] >= gemini.MIN_TIMEOUT_MS


@pytest.mark.parametrize("answer", [None, [1]])
def test_a_spreadsheet_without_an_answer_says_so(monkeypatch, answer):
    monkeypatch.setattr(gemini, "as_json", lambda *_a, **_k: answer)
    assert "couldn't work out" in excel_writer.run({"request": "numbers"})


@pytest.mark.parametrize(
    "answer, verdict",
    [
        ({"chat_visible": False}, "NOSCREEN"),
        ({"chat_visible": True, "needs_reply": False}, "STANDBY"),
        ({"chat_visible": True, "needs_reply": True, "reply": " hi "}, "hi"),
    ],
)
def test_the_second_way_to_read_a_chat(monkeypatch, answer, verdict):
    monkeypatch.setattr(gemini, "text", lambda *_a, **_k: json.dumps(answer))
    assert chat_takeover._RestEngine("key", "").check(b"jpg", []) == verdict


def test_a_chat_nobody_could_read_is_an_error_not_an_answer(monkeypatch):
    monkeypatch.setattr(gemini, "text", lambda *_a, **_k: "")
    with pytest.raises(RuntimeError):
        chat_takeover._RestEngine("key", "").check(b"jpg", [])


def test_the_strong_model_of_the_build_guide_starts_as_healthy():
    """At 0 it had "failed recently" for ten minutes after the computer started."""
    from plugins import build_guide

    assert 30.0 - build_guide._last_strong_failure > build_guide._STRUGGLING_SECONDS
