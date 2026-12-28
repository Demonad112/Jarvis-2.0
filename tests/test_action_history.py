"""JARVIS answers "did that work?" from its record, and does not embellish it."""

import json
import time
from datetime import datetime, timedelta

import pytest

from actions.action_history import TOOL
from core import approval_log


def ask(**arguments):
    return TOOL["handler"](arguments)


def note(event="ran", tool="open_app", ago=0, **more):
    at = (datetime.now().astimezone() - timedelta(minutes=ago)).strftime(
        "%Y-%m-%dT%H:%M:%S%z"
    )
    path = approval_log.path().with_name("tool_calls.jsonl")
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"at": at, "event": event, "tool": tool, **more}) + "\n")
    return path


def test_an_empty_record_is_said_to_be_empty():
    assert "no such actions" in ask()


def test_the_newest_comes_first_and_the_rest_is_counted():
    for number in range(12):
        note(tool=f"tool_{number}", ago=20 - number)
    said = ask()
    assert said.index("tool_11") < said.index("tool_2:")
    assert "10 of 12" in said and "2 older" in said and "tool_1:" not in said
    assert "tool_0:" in ask(limit=500)


@pytest.mark.parametrize(
    "entry, words",
    [
        ({"status": "done"}, "open_app: done"),
        ({"status": "unverified"}, "could not be confirmed"),
        ({"status": "started"}, "whether it finished is not"),
        ({"status": ""}, "the result was not checked"),
        ({"status": "something new"}, "the result was not checked"),
        ({"event": "failed", "error": "TimeoutError"}, "failed (TimeoutError)"),
        ({"event": "asked"}, "waited for the user's approval"),
        ({"event": "denied"}, "not done"),
        ({"event": "blocked"}, "not done"),
    ],
)
def test_an_outcome_is_not_made_better_than_it_was(entry, words):
    note(**entry)
    said = ask()
    assert words in said
    assert ("open_app: done" in said) == (entry.get("status") == "done")


def test_only_what_was_asked_for():
    note(tool="web_search", ago=90, status="done")
    note(tool="open_app", ago=5, status="failed")
    note(tool="open_app", ago=1, status="done", action="launch", ms=1500)
    assert "web_search" not in ask(minutes=60) and "web_search" in ask(minutes=100)
    assert "open_app" not in ask(tool="web search")
    problems = ask(only_problems=True)
    assert "1 of 1" in problems and "failed" in problems
    assert "open_app (launch): done, 1.5 s" in ask()


def test_steps_repeats_and_its_own_calls_are_left_out():
    for event, tool in (
        ("trusted", "send_message"),
        ("step", "screen_agent"),
        ("ran", "action_history"),
    ):
        note(event, tool)
    assert "no such actions" in ask()


def test_older_file_and_damaged_lines(monkeypatch):
    path = note(tool="older", ago=3)
    path.replace(path.with_suffix(".jsonl.1"))
    with note(tool="newer").open("a", encoding="utf-8") as stream:
        stream.write('{"at": "2026-\n[1]\n{"event": "ran", "tool": "undated"}\n')
    said = ask()
    assert said.index("newer") < said.index("older")
    assert "2 of 2" in said


def test_it_reads_what_the_gateway_writes():
    from core.tool_gateway import Caller, Tool, ToolGateway
    from core.tool_policy import ALLOW, Decision

    tool = Tool("open_app", lambda _args: "status=done opened")
    gateway = ToolGateway(lambda _name: tool, lambda *_: Decision(ALLOW))
    gateway.call("open_app", {"app_name": "Private diary"}, Caller("conversation"))
    said = ask(minutes=1)
    assert "open_app: done" in said and time.strftime("%Y-%m-%d") in said
    assert "diary" not in said
