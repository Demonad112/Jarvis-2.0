"""Typed messages carry the time, the prompt promises only what tools take, and
the log holds no words of the conversation."""

import asyncio
import re
from datetime import datetime
from types import SimpleNamespace

import pytest

import main
from actions import reminder as reminder_module
from actions import routines
from core.action_loader import discover_actions
from core.routines.host import JarvisRoutineHost
from core.runtime_paths import PATHS
from memory import config_manager
from tests import test_live_session as base
from tests.test_live_session import core, run, world  # noqa: F401
from tests.test_tool_lanes import Model, message


def clock(at):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return at

    return Clock


def test_a_reminder_in_20_minutes_50_minutes_after_connecting(monkeypatch):
    later = datetime(2030, 5, 1, 9, 50, 30)
    monkeypatch.setattr(main, "datetime", clock(later))
    assert main._time_stamp() == "[NOW Wednesday 2030-05-01 09:50]"

    monkeypatch.setattr(reminder_module, "datetime", clock(later))
    due = []
    monkeypatch.setattr(reminder_module, "_write_notify_script", lambda *a: None)
    for name in ("_schedule_windows", "_schedule_mac", "_schedule_linux"):
        monkeypatch.setattr(
            reminder_module, name, lambda when, *a: due.append(when) or "job"
        )
    told = reminder_module.reminder({"minutes": 20, "message": "tea"})
    assert told.startswith("Reminder set"), told
    assert due == [datetime(2030, 5, 1, 10, 11)]  # rounded up, never early
    assert "above zero" in reminder_module.reminder({"minutes": -5})


def test_the_brief_is_changed_by_words(monkeypatch):
    monkeypatch.setattr(routines, "get_engine", lambda: SimpleNamespace())
    told = routines._handler(
        {
            "operation": "update",
            "builtin": "briefing",
            "news": False,
            "extra": "say what is on my calendar",
        }
    )
    assert "News: no" in told
    assert config_manager.get_brief_options() == {
        "news": False,
        "extra": "say what is on my calendar",
    }

    sent = []
    host = JarvisRoutineHost(None, loop_getter=lambda: None)
    host._require_delivery = sent.append
    host.builtin("briefing", {})
    assert "Leave the news out" in sent[0] and "my calendar" in sent[0]


def test_the_startup_brief_leaves_the_news_out(world, core, monkeypatch):  # noqa: F811
    config_manager.save_brief_options(news=False, extra="open the blinds")
    monkeypatch.setattr(main, "_fetch_news_sync", lambda *a: pytest.fail("fetched"))
    session = base.Session(world, base.quiet)

    async def go():
        core._live.current = session
        await core._send_startup_briefing()
        for _ in range(400):
            if len(session.sent) > 1:
                return
            await asyncio.sleep(0.01)

    asyncio.run(go())
    assert "news" not in session.sent[0]
    assert "open the blinds" in session.sent[1]


def test_no_spoken_or_typed_words_in_the_log(world, core, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(base, "Session", Model)
    monkeypatch.setattr(Model, "batches", [])

    def act():
        world.sessions[0].say(
            message(said="my secret plan", out="a private reply", complete=True)
        )
        core._on_text_command("typed confidence", core._live.chat_id)

    run(
        core,
        lambda: "private reply" in str(core.ui.calls)
        and bool(world.sessions[0].sent),
        act=act,
    )
    (typed,) = world.sessions[0].sent
    assert re.fullmatch(r"typed confidence\n\[NOW \w+ [\d-]+ [\d:]+\]", typed)
    printed = capsys.readouterr().out
    assert "[LiveDiag][USER_TRANSCRIPT] 14 characters" in printed
    for words in ("secret plan", "private reply", "typed confidence"):
        assert words not in printed


def test_the_prompt_names_only_arguments_its_tools_have():
    registry = discover_actions(PATHS.resource_root / "actions", logger=print)
    declared = [*main.TOOL_DECLARATIONS, *registry.get_tool_declarations()]
    tools = {d["name"]: d["parameters"].get("properties", {}) for d in declared}
    prompt = (PATHS.resource_root / "core" / "promt.txt").read_text(encoding="utf-8")

    tool, checked = None, set()
    # An argument belongs to the tool named last before it.
    pattern = r"\b(?P<tool>%s)\b|\b(?P<name>[a-z_]+) ?= ?(?P<value>'[a-z_]+')?" % (
        "|".join(sorted(tools, key=len, reverse=True))
    )
    prompt = re.sub(r"<<<[^>]*>>>", "", prompt)  # the markers of outside text
    for found in re.finditer(pattern, prompt):
        if found["tool"]:
            tool = found["tool"]
            continue
        name, value = found["name"], (found["value"] or "").strip("'")
        assert name in tools[tool], f"{tool} has no argument {name!r}"
        allowed = tools[tool][name].get("enum")
        assert not (value and allowed) or value in allowed, f"{tool} {name}={value}"
        checked.add((tool, name))
    assert {("routines", n) for n in ("builtin", "news", "extra")} <= checked
