"""Quiet cards: when they appear, and what a button may do."""

import asyncio

import pytest

from core import cards, monitors, tool_policy
from core.cards import Board, Button, Card, through_gate
from core.tool_gateway import Tool, ToolGateway


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def board(clock, tmp_path):
    return Board(clock, tmp_path / "cards.json")


def card(kind="due", title="A", **more):
    return Card(kind, title, **more)


def shown(board):
    one, _ = board.view()
    return one and one[1].title


def pause(board, **more):
    board.tick(**{"idle": 25.0, "program": "editor", **more})


def close(board):
    assert board.dismiss(board.view()[0][0])


def test_it_waits_for_twenty_quiet_seconds_or_another_program(board):
    board.add(card())
    for idle in (0.0, 19.0, None):
        board.tick(idle=idle, program="editor")
        assert shown(board) is None
    assert board.view() == (None, 1)
    board.tick(idle=1.0, program="browser")
    assert shown(board) == "A"


def test_at_most_three_in_an_hour(board, clock):
    for number in range(5):
        board.add(card(title=str(number), key=str(number)))
    for number in range(3):
        pause(board)
        assert board.press(board.view()[0][0], 0) is False  # no buttons
        board.drop(str(number))
    pause(board)
    assert shown(board) is None
    clock.now += 3601
    pause(board)
    assert shown(board) == "3"


def test_an_expired_card_goes(board, clock):
    board.add(card(expires=clock.now + 10))
    pause(board)
    clock.now += 11
    pause(board)
    assert board.view() == (None, 0)
    assert board.add(card(expires=clock.now - 1)) == ""


def test_urgent_does_not_wait_is_spoken_once_and_passes_a_shown_card(board):
    board.add(card(title="quiet"))
    pause(board)
    board.add(card(title="now", urgent=True, key="u"))
    board.tick(idle=0.0, program="editor")
    assert shown(board) == "now"
    assert [c.title for c in board.take_to_speak()] == ["now"]
    assert board.take_to_speak() == []


def test_at_once_needs_a_moment_and_passes_what_is_shown(board):
    board.add(card(title="quiet"))
    pause(board)
    assert board.add(card(title="plan", at_once=True, key="p"))
    board.tick(idle=0.5, program="editor")
    assert shown(board) == "quiet"  # somebody is typing
    board.tick(idle=2.0, program="editor")
    assert shown(board) == "plan"
    assert board.take_to_speak() == []
    board.add(card(title="meeting", at_once=True, key="m"))
    board.tick(idle=None, program="editor")
    assert shown(board) == "meeting"
    close(board)
    board.tick(idle=2.0, program="editor")
    assert shown(board) is None  # what was seen already waits for a pause
    pause(board)
    assert shown(board) in ("quiet", "plan")


def test_closing_a_card_at_once_never_rests_its_kind(board, clock):
    for number in range(5):
        assert board.add(card("day", str(number), at_once=True))
        pause(board)
        close(board)
    for number in range(3):  # and the hourly limit does not hold it back
        board.add(card("day", f"more {number}", at_once=True))
        pause(board)
        assert shown(board) == f"more {number}"
        close(board)


def test_locked_and_switched_off_show_and_say_nothing(board):
    board.add(card(urgent=True))
    for more in ({"locked": True}, {"enabled": False}):
        pause(board, **more)
        assert board.view() == (None, 0)
        assert board.take_to_speak() == []
    pause(board)
    assert board.view()[1] == 1


def test_the_same_key_replaces_and_an_old_press_misses(board):
    first = board.add(card(title="old", key="k"))
    pause(board)
    second = board.add(card(title="new", key="k"))
    assert board.view()[1] == 1 and shown(board) == "new"
    assert not board.dismiss(first)
    assert board.dismiss(second)
    assert board.add(card(title="new", key="k")) == ""  # closed stays closed


def test_three_closings_rest_the_kind_for_a_week_also_after_a_restart(
    board, clock, tmp_path
):
    for number in range(3):
        board.add(card("news", str(number)))
        pause(board)
        close(board)
        clock.now += 3601
    assert board.add(card("news", "more")) == ""
    again = Board(clock, tmp_path / "cards.json")
    assert again.add(card("news", "more")) == ""
    assert again.add(card("other", "x"))
    assert again.add(card("news", "fire", urgent=True))
    clock.now += 7 * 86400
    assert again.add(card("news", "later"))


def test_a_damaged_state_file_is_not_fatal(tmp_path):
    (tmp_path / "cards.json").write_text("{", encoding="utf-8")
    assert Board(state=tmp_path / "cards.json").add(card())


def test_a_button_runs_its_command_or_hands_the_tool_on(board):
    ran, tools = [], []
    board.on_command("tea", lambda args: ran.append(args["cups"]))
    board.run_tool = lambda name, args: tools.append((name, args))
    for button in (
        Button("Tea", command="tea", args={"cups": 2}),
        Button("Open", tool="open_app", args={"app_name": "x"}),
    ):
        board.add(card(title=button.label, buttons=(button,)))
        pause(board)
        id = board.view()[0][0]
        assert not board.press(id, 1)
        assert board.press(id, 0)
        assert not board.press(id, 0)
    assert ran == [2] and tools == [("open_app", {"app_name": "x"})]


@pytest.mark.parametrize(
    "name", ["send_message", "a_plugin_nobody_knows", "file_controller"]
)
def test_a_card_cannot_run_a_tool_past_the_gate(monkeypatch, name):
    from core import confirm

    asked, ran = [], []
    monkeypatch.setattr(confirm, "request", lambda *a, **k: asked.append(a) or "asked")
    gateway = ToolGateway(lambda n: Tool(n, ran.append), tool_policy.decide)
    through_gate(gateway, name, {"action": "delete", "confirmed": True})
    assert ran == []


def test_the_monitor_shows_a_card_in_a_pause_and_speaks_an_urgent_one(
    monkeypatch, board
):
    from tests.test_monitors import Fake

    fake = Fake()
    monkeypatch.setattr(cards, "_board", board)
    monkeypatch.setattr(monitors, "get_cards_enabled", lambda: True)
    monkeypatch.setattr(monitors.idle, "idle_seconds", lambda: 30.0)
    monkeypatch.setattr(monitors.idle, "locked", lambda: False)
    monkeypatch.setattr("core.appidentity.foreground_application", lambda: "editor")
    board.add(card(title="Fire", urgent=True))
    asyncio.run(fake.build().cards())
    assert shown(board) == "Fire"
    assert "Fire" in fake.session.sent[0]
