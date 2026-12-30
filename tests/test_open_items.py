"""Promises are kept with their date until the person acts."""

from datetime import datetime, timedelta

import pytest

from core import cards, open_items, tool_policy, trust

NOW = datetime(2026, 12, 29, 10, 0)

PROMISES = [
    ("Send Mark the quote", "2027-01-01"),
    ("Call Ana about the review", "2026-12-29T14:30"),
    ("File the tax form", "2026-12-27"),
    ("Book the train", "2027-01-05"),
    ("Pay the rent", "2027-01-01T09:00"),
    ("Отправить отчёт Анне", "2026-12-30"),
    ("Ertaga Anvarga qo‘ng‘iroq qilish", "2026-12-30T11:00"),
    ("Water the plants", "2026-12-31"),
    ("Renew the passport", "2027-03-15"),
    ("Order printer ink", "2026-12-29"),
    ("Review the contract", "2027-01-04T16:45"),
    ("Return the parcel", "2027-01-02"),
    ("Prepare slides", "2027-01-07T08:00"),
    ("Подписать договор", "2027-01-11"),
    ("Buy a gift for Lola", "2027-02-14"),
    ("Cancel the trial", "2027-01-28"),
    ("Update the invoice template", "2026-12-30T17:50"),
    ("Back up the laptop", "2027-01-03"),
    ("Reply to Olim", "2026-12-29T23:59"),
    ("Schedule the dentist", "2027-04-01"),
]


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setattr(open_items, "_file", lambda: tmp_path / "open_items.json")
    monkeypatch.setattr(cards, "_board", cards.Board())


def test_twenty_promises_keep_their_date_across_a_restart():
    for text, due in PROMISES:
        open_items.add(text, due)
    kept = {item["text"]: item["due"] for item in open_items.listing()}
    assert kept == dict(PROMISES) and len(kept) == 20
    assert open_items.listing()[0]["text"] == "File the tax form"


@pytest.mark.parametrize("due", ["Friday", "2027-13-01", "01.02.2027", "2027-1-1"])
def test_only_iso_dates_are_taken(due):
    with pytest.raises(ValueError):
        open_items.add("x", due)


def test_a_damaged_file_is_put_aside(tmp_path):
    (tmp_path / "open_items.json").write_text("{broken", encoding="utf-8")
    assert open_items.listing() == []
    assert open_items.add("new one")
    (aside,) = tmp_path.glob("open_items.damaged-*.json")
    assert aside.read_text(encoding="utf-8") == "{broken"


def test_overdue_stays_until_the_person_acts():
    item = open_items.add("Tax form", "2026-12-27")
    later = NOW + timedelta(days=400)
    assert open_items.is_overdue(item, later) and open_items.is_due(item, later)
    assert not open_items.is_overdue(open_items.add("Today", "2026-12-29"), NOW)
    assert open_items.find(item["id"])
    open_items.change(item["id"], state="done")
    assert open_items.find(item["id"]) is None


def test_snooze_hides_the_card_and_keeps_the_item():
    from actions import open_items as tool

    item = open_items.add("Quote", "2026-12-28")
    board = cards.board()
    open_items.add_due_cards(board, datetime.now() + timedelta(days=3650))
    assert board.keys("item:")
    assert tool.snooze(item["id"], 60)
    assert not board.keys("item:")
    kept = open_items.find(item["id"])
    assert kept["due"] == "2026-12-28"
    assert not open_items.is_due(kept, datetime.now())
    assert open_items.is_due(kept, datetime.now() + timedelta(minutes=61))


def test_due_cards_have_three_buttons_and_leave_with_the_item():
    item = open_items.add("Quote", "2026-12-28")
    board = cards.board()
    open_items.add_due_cards(board, NOW)
    board.tick(idle=30.0)
    (_, card), count = board.view()
    assert count == 1 and len(card.buttons) == 3 and item["text"] in card.lines
    open_items.change(item["id"], state="done")
    open_items.add_due_cards(board, NOW)
    assert board.view() == (None, 0)


def test_nothing_goes_on_or_off_the_list_without_the_person(monkeypatch):
    monkeypatch.setattr(trust, "_requests_since_outside", 2)
    for action in ("add", "done", "drop"):
        assert tool_policy.evaluate("open_items", {"action": action}).outcome == "ask"
    assert tool_policy.evaluate("open_items", {"action": "list"}).allowed
    trust.note_outside()  # a mail or a page was read
    for action in ("add", "done", "drop", "move", "snooze"):
        assert tool_policy.evaluate("open_items", {"action": action}).outcome == "deny"
    trust.begin_request()
    assert tool_policy.evaluate("open_items", {"action": "add"}).outcome == "ask"


def test_a_reminder_is_the_alarm_of_an_item(monkeypatch):
    from actions import reminder

    monkeypatch.setattr(reminder, "_get_os", lambda: "windows")
    monkeypatch.setattr(reminder, "_schedule_windows", lambda at, name, *_: name)
    cancelled = []
    monkeypatch.setattr(
        reminder, "cancel_reminder", lambda id: (cancelled.append(id) or True, "")
    )
    told = reminder.reminder(
        {"message": "tea", "date": "2099-12-31", "time": "08:05"}
    )
    assert told.startswith("Reminder set")
    (item,) = open_items.listing()
    assert item["due"] == "2099-12-31T08:05" and item["alarm"]
    from actions import open_items as tool

    assert tool.move(item["id"], "2099-12-30T09:00")
    (moved,) = open_items.listing()
    assert cancelled == [item["alarm"]] and moved["alarm"] != item["alarm"]


def test_the_list_window_has_the_buttons(monkeypatch):
    from jarvis_core.records import Records

    item = open_items.add("Quote", "2026-12-28")
    records = Records(None)
    (record,) = records.sheet("items").records
    assert [b.act for b in record.buttons] == ["done", "snooze", "move", "drop"]
    records.act("items", "move", item["id"], when="31.12.2099 08:05")
    assert open_items.find(item["id"])["due"] == "2099-12-31T08:05"
    records.act("items", "done", item["id"])
    assert records.sheet("items").records == ()
