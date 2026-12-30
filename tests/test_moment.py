"""When JARVIS may speak unasked (core/moment.py), and what waits meanwhile."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core import moment
from core import monitors as module
from memory import config_manager

NOW = 10_000.0


def may(**change):
    state = dict(speaking=False, heard_at=0.0, typed_at=0.0, quiet_hours=False)
    return moment.may_speak(NOW, **{**state, **change})


@pytest.mark.parametrize(
    "why",
    [
        {"typed_at": NOW - 59},
        {"quiet_hours": True},
        {"speaking": True},
        {"heard_at": NOW - 5},
    ],
)
def test_not_a_good_moment(why):
    assert may()
    assert not may(**why)


def test_urgent_gets_through_but_never_over_a_voice():
    assert may(urgent=True, typed_at=NOW - 1, quiet_hours=True)
    assert not may(urgent=True, speaking=True)
    assert not may(urgent=True, heard_at=NOW - 2)


class Session:
    def __init__(self):
        self.sent = []

    async def send_client_content(self, turns, turn_complete):
        self.sent.append(turns["parts"][0]["text"])


@pytest.fixture
def jarvis(monkeypatch):
    now = [NOW]
    host = SimpleNamespace(
        session=Session(),
        ui=SimpleNamespace(auth_locked=False),
        awake=True,
        speaking=True,
        last_user_speech=0.0,
        last_typed=0.0,
        recent_turns=[],
    )
    routines = SimpleNamespace(quiet=False)
    routines.in_quiet_hours = lambda _: routines.quiet
    monitors = module.Monitors(
        host,
        presence=SimpleNamespace(away=False),
        system=None,
        topics=None,
        proactive=SimpleNamespace(should_trigger=Mock(return_value=True)),
        routines=routines,
        clock=lambda: now[0],
    )
    return SimpleNamespace(
        host=host, monitors=monitors, now=now, routines=routines, run=asyncio.run
    )


def test_what_was_held_is_told_later_one_at_a_time(jarvis):
    jarvis.run(jarvis.monitors.tell("background_task", "first"))
    jarvis.run(jarvis.monitors.tell("background_task", "second"))
    assert jarvis.host.session.sent == []  # a task that finished during speech

    jarvis.host.speaking = False
    jarvis.run(jarvis.monitors.held())
    jarvis.run(jarvis.monitors.held())
    assert jarvis.host.session.sent == ["first"]
    jarvis.now[0] += moment.BETWEEN_HELD_SECONDS
    jarvis.run(jarvis.monitors.held())
    assert jarvis.host.session.sent == ["first", "second"]


def test_quiet_hours_hold_all_but_the_urgent(jarvis):
    jarvis.host.speaking, jarvis.routines.quiet = False, True
    jarvis.run(jarvis.monitors.tell("background_task", "done"))
    jarvis.run(jarvis.monitors.tell("background_task", "failed", urgent=True))
    jarvis.run(jarvis.monitors.held())
    assert jarvis.host.session.sent == ["failed"]
    jarvis.routines.quiet = False
    jarvis.run(jarvis.monitors.held())
    assert jarvis.host.session.sent == ["failed", "done"]


def test_remarks_of_its_own_are_off_until_asked_for(jarvis):
    jarvis.host.speaking = False
    assert not config_manager.get_remarks_enabled()
    jarvis.run(jarvis.monitors.proactive())
    assert jarvis.host.session.sent == []


def test_typing_counts_as_activity_for_remarks(jarvis, monkeypatch):
    monkeypatch.setattr(module, "get_remarks_enabled", lambda: True)
    jarvis.host.speaking, jarvis.host.last_typed = False, NOW - 61
    jarvis.monitors._proactive.should_trigger.return_value = False
    jarvis.run(jarvis.monitors.proactive())
    jarvis.monitors._proactive.should_trigger.assert_called_once_with(NOW - 61)
