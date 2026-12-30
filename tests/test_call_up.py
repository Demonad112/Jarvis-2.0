"""The key for the input line, the chat of the day and where the person stopped."""

from datetime import datetime

import pytest

from core import stop, stopped_at
from core.chat_store import ChatStore
from core.system import shortcut
from jarvis_core import callup
from jarvis_core.setting import Refused
from memory import config_manager as c


@pytest.mark.parametrize(
    "keys", ["Ctrl+Alt+J", "ctrl+alt+space", "Ctrl+Shift+7", "Alt+F12", stop.SHORTCUT]
)
def test_combinations_that_may_be_taken(keys):
    assert shortcut.parse(keys)


@pytest.mark.parametrize(
    "keys",
    ["", "J", "Ctrl+J", "Ctrl+Space", "F9", "Win+Alt+J", "Ctrl+Ctrl+J", "Ctrl+Alt+F25"],
)
def test_combinations_that_would_take_keys_from_other_programs(keys):
    assert shortcut.parse(keys) is None


class _System:
    """What is registered; a key in `taken` belongs to another program."""

    def __init__(self, *taken):
        self.taken, self.held = set(taken), set()

    def listen(self, keys, pressed, hand_to=0):
        if keys in self.taken | self.held:
            return False
        self.held.add(keys)
        return lambda: self.held.discard(keys)


def _call_up(system, told):
    return callup.CallUp(lambda: None, told.append, listen=system.listen)


def test_a_taken_key_offers_another():
    c.save_call_up_key("")
    system, told = _System("Ctrl+Alt+J"), []
    one = _call_up(system, told)
    one.start()
    assert one.keys == c.get_call_up_key() == "Ctrl+Alt+K"
    assert "Ctrl+Alt+K" in told[0]


def test_a_chosen_key_that_is_taken_is_said_and_the_old_one_stays():
    c.save_call_up_key("Ctrl+Alt+J")
    system, told = _System("Ctrl+Alt+K"), []
    one = _call_up(system, told)
    one.start()
    with pytest.raises(Refused):
        one.change("Ctrl+Alt+K")
    with pytest.raises(Refused):
        one.change(stop.SHORTCUT)
    assert system.held == {"Ctrl+Alt+J"} and c.get_call_up_key() == "Ctrl+Alt+J"
    one.change("off")
    assert not system.held and c.get_call_up_key() == "off"
    again = _call_up(system, told)
    again.start()
    assert not system.held


def test_the_chat_of_the_day_continues_and_the_next_day_starts_new(tmp_path):
    store = ChatStore(tmp_path / "chats.json")
    first = store.get_active_chat_id()
    store.record_line("You: fix the invoice template", first)
    today = store.get_chat(first)["updated_at"][:10]
    for _ in range(10):
        assert ChatStore(tmp_path / "chats.json").resume_or_start(today)["id"] == first
    assert store.resume_or_start("2999-01-01")["id"] != first


def test_the_note_survives_and_is_kept_until_replaced():
    stopped_at.forget()
    at = datetime(2026, 1, 2, 17, 50)
    stopped_at.note(topic="fix the invoice template", now=at)
    stopped_at.note(file="/work/invoice.py", now=at)
    stopped_at.note(topic="back", now=at)
    stopped_at.note(topic="where was I now then", now=at)
    for _ in range(2):  # reading does not use it up
        assert stopped_at.stopped_at() == {
            "time": "2026-01-02T17:50",
            "topic": "fix the invoice template",
            "file": "/work/invoice.py",
        }
    assert "invoice.py" in stopped_at.describe(stopped_at.stopped_at())


def test_a_damaged_note_is_replaced(tmp_path):
    stopped_at._path().parent.mkdir(parents=True, exist_ok=True)
    stopped_at._path().write_text("{half", encoding="utf-8")
    assert stopped_at.stopped_at() is None
    stopped_at.note(topic="send the quote to Mark")
    assert stopped_at.stopped_at()["topic"] == "send the quote to Mark"


def test_deleting_chats_forgets_the_note(tmp_path):
    store = ChatStore(tmp_path / "chats.json")
    stopped_at.note(topic="send the quote to Mark")
    store.clear_all()
    assert stopped_at.stopped_at() is None
