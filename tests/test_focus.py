"""The focus session: the one timer, the start card, and what a window is told."""

import json
import os
import threading
import time
from datetime import datetime, timedelta

import pytest

from core import cards, development, focus, gemini, open_items, projects, stopped_at
from core.day_sources import Event
from jarvis_core import focus_card
from memory import config_manager as c
from plugins import pomodoro
from tests.test_development import add_projects, own_settings, write  # noqa: F401
from tests.test_ipc_gateway import (  # noqa: F401 - fixtures
    Peer,
    _tools,
    core,
    endpoint,
    ui,
    world,
)


class Clock:
    def __init__(self, at=1_800_000_000.0):
        self.at = at

    def __call__(self):
        return self.at


@pytest.fixture(autouse=True)
def timer(tmp_path, monkeypatch):
    """One of its own for each test, and no earlier items, notes or cards."""
    one = focus.Timer(tmp_path / "focus.json", tmp_path / "stats.json")
    monkeypatch.setattr(focus, "_timer", one)
    monkeypatch.setattr(open_items, "_file", lambda: tmp_path / "open_items.json")
    monkeypatch.setattr("actions.reminder.list_reminders", list)
    monkeypatch.setattr(cards, "_board", cards.Board())
    yield one
    one.stop()


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    def asked(*_args, **_more):
        raise AssertionError("a model was asked")

    for name in ("call", "text", "as_json"):
        monkeypatch.setattr(gemini, name, asked)


def until(condition):
    deadline = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.01)


# ── the timer ────────────────────────────────────────────────────────────────


def test_it_starts_once_and_is_cancelled_at_once(timer, tmp_path):
    told = []
    timer.listen(lambda: told.append(timer.now()))
    assert timer.stop() is None
    assert timer.start(25, "web") and not timer.start(5)
    block = timer.now()
    assert (block.phase, block.task, block.left(time.time())) == ("focus", "web", 25)
    assert timer.stop() == 0
    assert timer.now() is None and timer.last().how == "cancelled"
    assert told == [block, None]
    assert timer.today()["sessions"] == 0, "it is not counted"
    assert not (tmp_path / "focus.json").exists()
    until(lambda: not any(t.name == "focus" for t in threading.enumerate()))
    assert timer.start(5) and timer.last() is None


def test_the_minutes_are_told_as_they_pass():
    block = focus.Block("focus", 25, "", 0.0, 1500.0)
    left = {at: block.left(at) for at in (0, 0.5, 59, 60, 61, 1439, 1441, 1499, 1500)}
    assert left == {
        0: 25, 0.5: 25, 59: 25, 60: 24, 61: 24, 1439: 2, 1441: 1, 1499: 1, 1500: 0
    }  # fmt: skip


def test_a_finished_block_is_counted_and_told_on_a_quiet_card(tmp_path, monkeypatch):
    clock = Clock()
    timer = focus.Timer(tmp_path / "f", tmp_path / "s", clock)
    monkeypatch.setattr(focus, "_timer", timer)
    real = timer._count
    # The time passes at once, and not in real minutes.
    monkeypatch.setattr(
        timer,
        "_count",
        lambda run, block: (setattr(clock, "at", block.ends), real(run, block))[1],
    )
    for _ in range(2):  # the same twice a day is told twice
        assert timer.start(25, "web", teller=focus_card.Quiet())
        until(lambda: timer.now() is None and cards.board().keys("focus"))
        assert timer.last().how == "finished"
        cards.board().tick(idle=5)
        (id, card), _ = cards.board().view()
        assert card.title == "Focus session finished" and card.lines[0] == "web"
        monkeypatch.setattr(focus_card.focus, "clock_time", lambda at: "another")
        cards.board().dismiss(id)
    assert timer.today()["tasks"] == {"web": 50} and timer.today()["sessions"] == 2


def test_what_ended_while_nobody_watched_is_not_counted(tmp_path, monkeypatch):
    clock = Clock()
    timer = focus.Timer(tmp_path / "f", tmp_path / "s", clock)
    real = timer._count

    def slept(run, block):
        clock.at = block.ends + focus.LATE + 1
        return real(run, block)

    monkeypatch.setattr(timer, "_count", slept)
    timer.start(25)
    until(lambda: timer.now() is None)
    assert timer.last().how == "missed" and timer.today()["sessions"] == 0


def test_a_restart_goes_on_to_the_same_end(tmp_path):
    clock = Clock()
    files = tmp_path / "f", tmp_path / "s"
    first = focus.Timer(*files, clock)
    first.start(25, "web", rest=5)
    block, kept = first.now(), files[0].read_text()
    first.stop()
    files[0].write_text(kept)  # as after a crash
    clock.at += 600
    again = focus.Timer(*files, clock)
    again.take_up()
    assert again.now() == block and again.now().left(clock()) == 15
    again.stop()
    files[0].write_text(kept)
    clock.at += 3600
    late = focus.Timer(*files, clock)
    late.take_up()
    assert late.now() is None and late.last().how == "missed"
    assert late.last().at == block.ends and not files[0].exists()


@pytest.mark.parametrize(
    "kept", ["", "[]", '{"minutes": 25}', '{"minutes":9999,"task":"","began":0,"ends":1e99}']
)
def test_a_damaged_note_starts_nothing(tmp_path, kept):
    (tmp_path / "f").write_text(kept)
    timer = focus.Timer(tmp_path / "f", tmp_path / "s")
    timer.take_up()
    assert timer.now() is None and timer.last() is None


def test_the_timer_of_the_voice_is_the_same_one(timer):
    assert "Starting a 50-minute" in pomodoro.run({"work_minutes": 50, "task": "books"})
    assert timer.now().minutes == 50 and timer.now().task == "books"
    assert not timer.start(25), "there is one of it"
    timer.stop()
    assert "No pomodoro" in pomodoro.run({"action": "status"})
    timer.start(25, "web")
    assert "focus block with 2" in pomodoro.run({"action": "status"})
    assert "already running" in pomodoro.run({"action": "start"})
    assert "stopped" in pomodoro.run({"action": "stop"}) and timer.now() is None


def test_by_voice_a_break_follows_and_then_the_next_block(tmp_path, monkeypatch):
    clock = Clock()
    timer = focus.Timer(tmp_path / "f", tmp_path / "s", clock)
    real, seen = timer._count, []

    def quick(run, block):
        seen.append((block.phase, block.minutes))
        if len(seen) == 9:
            timer.stop()
        clock.at = block.ends
        return real(run, block) if timer.now() else "cancelled"

    monkeypatch.setattr(timer, "_count", quick)
    timer.start(25, rest=5)
    until(lambda: timer.now() is None)
    work, rest = ("focus", 25), ("break", 5)
    assert seen == [work, rest, work, rest, work, rest, work, ("break", 15), work]


# ── the start card ───────────────────────────────────────────────────────────


def test_an_empty_card_says_so():
    write()
    empty = focus_card.card("", None)
    assert empty.stopped == "No earlier work is noted yet."
    assert empty.due == "Nothing with a date is known."
    assert (empty.timer, empty.last, empty.shortcut) == ([], "", "")
    assert "this project" in focus_card.card("web", None).stopped


def test_the_card_shows_the_project_and_what_is_due_first():
    write()
    now = datetime.now().replace(second=0, microsecond=0)
    stopped_at.note(topic="fix the front page", project="web")
    stopped_at.note(topic="count the old books", project="books")
    assert "fix the front page" in focus_card.card("web", None).stopped
    assert "count the old books" in focus_card.card("", None).stopped
    later = now + timedelta(days=3)
    open_items.add("no date at all")
    open_items.add("Send the quote", due=f"{later:%Y-%m-%d}")
    assert focus_card.card("", None).due == f"Next: Send the quote ({later:%d.%m.%Y})"
    start = now + timedelta(minutes=5)
    meeting = Event("1", "Call with Ana", start, start + timedelta(hours=1))
    assert focus_card.card("", meeting).due == f"Next: Call with Ana ({start:%H:%M})"
    past = open_items.add("Pay the bill", due=f"{now - timedelta(days=1):%Y-%m-%d}")
    assert focus_card.card("", meeting).due == "Next: Pay the bill (1 day late)"
    open_items.change(past["id"], snoozed=f"{later:%Y-%m-%dT%H:%M}")
    assert "Ana" in focus_card.card("", meeting).due


def test_a_list_that_cannot_be_read_is_named(monkeypatch):
    write()

    def broken(_now):
        raise RuntimeError("no")

    monkeypatch.setattr("core.day_sources.open_items", broken)
    assert focus_card.card("", None).due == "Open items: could not be read."


def test_the_calendar_is_not_asked_for_the_next_appointment():
    from core.day_brief import Day

    now = datetime(2027, 1, 2, 9)
    hour = timedelta(hours=1)

    class Nobody:
        def __getattr__(self, name):
            raise AssertionError(name)

    day = Day(
        cards.Board(), show=None, ask=None, open_list=None, now=lambda: now, sources=Nobody()
    )
    assert day.next_event() is None
    later, sooner = (
        Event(str(n), str(n), now + n * hour, now + (n + 1) * hour) for n in (3, 2)
    )
    whole_day = Event("d", "d", now, now + 9 * hour, all_day=True)
    day._events = [whole_day, Event("o", "o", now - hour, now + hour), later, sooner]
    assert day.next_event() is sooner


def test_how_the_last_one_ended_is_told_for_a_while():
    now = datetime.now()

    def last(how, hours=1.0):
        at = (now - timedelta(hours=hours)).timestamp()
        return focus_card._last(focus.Ended(how, 25, 3, "web", at), now)

    assert "25 min" in last("finished") and "after 3 min" in last("cancelled")
    assert "not counted" in last("missed") and last("finished", 13) == ""


# ── over the connection ──────────────────────────────────────────────────────


def card_of(peer):
    return peer.event("focus")["payload"]["now"]


def test_the_window_starts_and_cancels_it(endpoint, ui, tmp_path, timer):  # noqa: F811
    write()
    add_projects(tmp_path, "web")
    ui.core_started()
    peer = Peer(endpoint)
    peer.event("snapshot")
    peer.ask("development.enter", folder=str(tmp_path / "web"))
    (empty,) = card_of(peer)
    assert empty["timer"] == [] and "this project" in empty["stopped"]
    assert peer.ask("focus.start", minutes=empty["minutes"])["kind"] == "ok"
    (running,) = [e["payload"]["now"][0] for e in peer.events if e["type"] == "focus"]
    (shown,) = running["timer"]
    assert (shown["phase"], shown["title"], shown["share"]) == ("focus", "web", 0)
    assert shown["told"].startswith("25 min left, until ")
    answer = peer.ask("focus.start", minutes=5)
    assert answer["payload"]["message"] == "A focus session is running already."
    for wrong in (0, 181):
        assert peer.ask("focus.start", minutes=wrong)["payload"]["code"] == "bad_message"
    # Another window, or the same after a crash, sees the same time.
    peer.stream.close()
    peer = Peer(endpoint)
    assert card_of(peer)[0]["timer"][0]["told"] == shown["told"]
    peer.ask("focus.cancel")
    (over,) = [e["payload"]["now"][0] for e in peer.events if e["type"] == "focus"]
    assert over["timer"] == [] and over["last"].startswith("Ended early")
    assert timer.now() is None
    peer.ask("development.leave")
    assert card_of(peer) == []


def test_nothing_of_it_is_told_or_done_while_locked(endpoint, ui, timer):  # noqa: F811
    write()
    ui.core_started()
    peer = Peer(endpoint)
    peer.event("snapshot")
    peer.ask("development.enter", folder="")
    assert card_of(peer)
    ui.show_auth_lock(None)
    assert card_of(peer) == []
    for name, given in (("focus.start", {"minutes": 25}), ("focus.open", {})):
        assert peer.ask(name, **given)["payload"]["code"] == "locked"
    ui.show_receipt("volume up", "done", "Volume increased to 40%.")
    assert timer.now() is None
    peer.ask("focus.cancel")
    assert not [e for e in peer.events if e["type"] == "action"]


def test_what_is_due_changes_on_the_card_by_itself(
    endpoint,  # noqa: F811
    ui,  # noqa: F811
    monkeypatch,
):
    monkeypatch.setattr("jarvis_core.remote._FOCUS_SECONDS", 0.05)
    write()
    ui.core_started()
    peer = Peer(endpoint)
    peer.event("snapshot")
    peer.ask("development.enter", folder="")
    assert "Nothing" in card_of(peer)[0]["due"]
    open_items.add("Send the quote", due="2099-01-01")
    assert "Send the quote" in card_of(peer)[0]["due"]
    peer.ask("development.leave")
    until(lambda: not any(t.name == "focus-shown" for t in threading.enumerate()))


# ── the receipts of local actions, and the shortcut ──────────────────────────


@pytest.mark.parametrize(
    "answer, status, text",
    [
        ("status=done volume=30 verified=true", "done", "Volume set to 30%."),
        (
            'status=unverified reason="x" volume=12 asked=30',
            "unverified",
            "I asked for 30%, but the volume reads 12%.",
        ),
        ('status=failed reason="no device"', "failed", "That did not work: no device"),
    ],
)
def test_the_window_gets_the_receipt_before_the_line(core, answer, status, text):  # noqa: F811
    _tools(core, [answer])
    core.peer.ask("conversation.send", text="volume 30")
    kinds = [e["type"] for e in core.peer.events if e["type"] in ("action", "said")]
    assert kinds == ["said", "action", "said"]
    (told,) = [e["payload"] for e in core.peer.events if e["type"] == "action"]
    assert told == {"asked": "volume 30", "status": status, "text": text}


def test_a_blocked_action_is_told_as_blocked(core):  # noqa: F811
    from core.tool_policy import DENY, Decision

    ran = _tools(core, [], Decision(DENY, "Computer control is Off."))
    core.peer.ask("conversation.send", text="volume 30")
    (told,) = [e["payload"] for e in core.peer.events if e["type"] == "action"]
    assert told["status"] == "blocked" and "Off" in told["text"] and not ran


@pytest.mark.parametrize("allowed", [True, False])
def test_the_shortcut_asks_like_any_action_and_tells_its_end(
    core,  # noqa: F811
    ui,  # noqa: F811
    tmp_path,
    monkeypatch,
    allowed,
):
    from core import approval_log, confirm, trust
    from core.tool_policy import ASK, Decision

    write()
    monkeypatch.setattr(trust, "_listeners", [])
    monkeypatch.setattr(approval_log, "path", lambda: tmp_path / "approvals.jsonl")
    ui.set_confirm_approver(confirm.bind(ui.show_confirm, ui.hide_confirm))
    done = "status=done action=open_app app=Notepad"
    asked = _tools(
        core, [done], Decision(ASK, title="Open Notepad?", risk=confirm.Risk.MEDIUM)
    )
    peer = core.peer
    peer.ask("focus.open")
    assert not asked, "nothing is saved"
    c.save_focus_shortcut("Notepad")
    peer.send("focus.open")
    question = peer.event("question")["payload"]
    assert peer.event("action")["payload"]["status"] == "pending" and not asked
    if allowed:
        answer = {"id": question["id"], "nonce": question["nonce"], "lasting": False}
        peer.send("question.approve", **answer)
    else:
        peer.send("question.cancel", id=question["id"])
    end = peer.event("action")["payload"]
    assert (end["asked"], end["status"]) == ("Notepad", "done" if allowed else "blocked")
    assert asked == ([{"app_name": "Notepad"}] if allowed else [])
    confirm.cancel()


def test_only_a_folder_that_the_person_named_is_opened(tmp_path, monkeypatch):
    from actions import open_app

    write()
    add_projects(tmp_path, "web")
    (tmp_path / "other").mkdir()
    opened = []
    monkeypatch.setattr(open_app, "open_target", opened.append)
    assert projects.own_folder(str(tmp_path / "other")) is None
    assert projects.own_folder("web") is None and projects.own_folder("") is None
    c.save_focus_shortcut(str(tmp_path / "other"))
    for name in ("web", "other"):
        told = open_app._open_folder(None, str(tmp_path / name))
        assert told.startswith("status=unverified")
    assert opened == [tmp_path / "web", tmp_path / "other"]
    c.save_focus_shortcut(str(tmp_path / "gone"))
    assert open_app._open_folder(None, str(tmp_path / "gone")) == ""


def test_the_setting_takes_a_program_or_a_folder_that_is_there(tmp_path):
    from jarvis_core.setting import Refused
    from jarvis_core.settings import Settings

    write()
    for good in ("Visual Studio Code", str(tmp_path), ""):
        Settings._focus_shortcut(good)
        assert c.get_focus_shortcut() == good
    for bad in (str(tmp_path / "gone"), "some/where", "calc.exe & del C:\\"):
        with pytest.raises(Refused):
            Settings._focus_shortcut(bad)
    c.save_focus_shortcut(str(tmp_path / "My site"))
    assert focus_card.card("", None).shortcut == "My site"
    assert json.loads(c.CONFIG_FILE.read_text("utf-8"))["focus_shortcut"]
    assert development.now() is None


@pytest.mark.parametrize("refusals", [3, None])
def test_a_save_waits_for_a_reader_of_the_settings(tmp_path, monkeypatch, refusals):
    """The card reads the settings again and again, and Windows refuses to replace
    a file that is open."""
    from core import user_data

    monkeypatch.setattr(user_data, "_PATIENCE", 0.2 if refusals is None else 5.0)
    path, replace, tries = tmp_path / "a.json", os.replace, []
    path.write_text("{}", encoding="utf-8")

    def held(new, old):
        tries.append(new)
        if refusals is None or len(tries) <= refusals:
            raise PermissionError(13, "Access is denied")
        replace(new, old)

    monkeypatch.setattr(user_data.os, "replace", held)
    if refusals is None:
        with pytest.raises(PermissionError):
            user_data.atomic_write_text(path, "new")
    else:
        user_data.atomic_write_text(path, "new")
        assert len(tries) == 4
    assert path.read_text("utf-8") == ("{}" if refusals is None else "new")
    assert list(tmp_path.iterdir()) == [path], "no half-written file is left"
