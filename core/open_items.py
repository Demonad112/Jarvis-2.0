"""Promises and deadlines of the person, in one local file.

An item stays until the person marks it done or drops it. `due` is a date
(2026-12-31) or a date with a time (2026-12-31T18:30), in local time. A file
that cannot be read is put aside, not lost.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from core.i18n import t
from core.runtime_paths import PATHS

_LOCK = threading.RLock()
_MOST = 500
_KEEP_CLOSED = 30 * 24 * 3600
_DUE = re.compile(r"\d{4}-\d\d-\d\d(T\d\d:\d\d)?")


def _file() -> Path:
    return PATHS.config_dir / "open_items.json"


def clean_due(value: str) -> str:
    """The stored form of an ISO date or date and time; ValueError otherwise."""
    value = str(value or "").strip().replace(" ", "T")[:16]
    if not value:
        return ""
    if not _DUE.fullmatch(value):
        raise ValueError("Use YYYY-MM-DD or YYYY-MM-DDTHH:MM.")
    datetime.fromisoformat(value)
    return value


def _read() -> list[dict]:
    path = _file()
    try:
        if not path.exists():
            return []
        rows = json.loads(path.read_text(encoding="utf-8"))["items"]
        if not isinstance(rows, list):
            raise ValueError("not a list")
    except OSError as exc:
        # Unreadable now is not damaged: writing over it would lose everything.
        raise RuntimeError(f"Open items cannot be read: {exc}") from exc
    except (ValueError, TypeError, KeyError) as exc:
        aside = path.with_name(f"open_items.damaged-{int(time.time())}.json")
        path.replace(aside)
        print(f"[Items] The list was damaged and is kept as {aside.name}: {exc}")
        return []
    return [r for r in rows if isinstance(r, dict) and r.get("id") and r.get("text")]


def _write(rows: list[dict]) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps({"items": rows}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    tmp.replace(path)


def add(
    text: str, due: str = "", person: str = "", source: str = "said", alarm: str = ""
) -> dict:
    text = " ".join(str(text or "").split())[:300]
    if not text:
        raise ValueError("Say what the item is.")
    item = {
        "id": uuid.uuid4().hex[:10],
        "text": text,
        "due": clean_due(due),
        "person": " ".join(str(person or "").split())[:80],
        "source": source,
        "state": "open",
        "snoozed": "",
        "alarm": alarm,
        "created": time.time(),
    }
    with _LOCK:
        old = time.time() - _KEEP_CLOSED
        rows = [
            r for r in _read() if r.get("state") == "open" or r.get("closed", 0) > old
        ]
        if sum(r.get("state") == "open" for r in rows) >= _MOST:
            raise ValueError("The list is full.")
        _write([*rows, item])
    return item


def listing() -> list[dict]:
    """What is open, the earliest due first, then what has no date."""
    with _LOCK:
        rows = [r for r in _read() if r.get("state") == "open"]
    return sorted(
        rows, key=lambda r: (not r.get("due"), r.get("due", ""), r.get("created", 0))
    )


def done_on(day: date) -> list[dict]:
    """What the person marked as done on this day, in that order."""
    with _LOCK:
        rows = [r for r in _read() if r.get("state") == "done"]
    rows = [r for r in rows if isinstance(r.get("closed"), (int, float))]
    rows = [r for r in rows if datetime.fromtimestamp(r["closed"]).date() == day]
    return sorted(rows, key=lambda r: r["closed"])


def damaged_on(day: date) -> bool:
    """Whether the list could not be read on this day and was put aside."""
    times = (
        path.stem.rpartition("-")[2]
        for path in _file().parent.glob("open_items.damaged-*.json")
    )
    return any(
        datetime.fromtimestamp(int(at)).date() == day for at in times if at.isdigit()
    )


def find(id: str) -> dict | None:
    return next((r for r in listing() if r["id"] == id), None)


def change(id: str, **values) -> dict | None:
    """The item as it is now, or None when it is not open."""
    with _LOCK:
        rows = _read()
        row = next(
            (r for r in rows if r["id"] == id and r.get("state") == "open"), None
        )
        if row is None:
            return None
        if "due" in values:
            values["due"] = clean_due(values["due"])
            values["snoozed"] = ""
        if values.get("state") in ("done", "dropped"):
            values["closed"] = time.time()
        row.update(values)
        _write(rows)
        return dict(row)


def when(item: dict) -> datetime | None:
    """When it asks for attention: its time, or the start of its day."""
    try:
        return datetime.fromisoformat(item["due"]) if item.get("due") else None
    except (ValueError, TypeError):
        return None


def is_overdue(item: dict, now: datetime) -> bool:
    due = when(item)
    if due is None:
        return False
    if "T" not in item["due"]:
        return now.date() > due.date()
    return now > due


def is_due(item: dict, now: datetime) -> bool:
    due = when(item)
    if due is None or now < due:
        return False
    try:
        return (
            not item.get("snoozed")
            or datetime.fromisoformat(item["snoozed"]) <= now
        )
    except ValueError:
        return True


def tomorrow(item: dict, now: datetime) -> str:
    day = f"{now + timedelta(days=1):%Y-%m-%d}"
    return day + item.get("due", "")[10:]


def add_due_cards(board, now: datetime) -> None:
    """A card for each due item; those of items no longer due go."""
    from core.cards import Button, Card

    keys = set()
    for item in listing():
        if not is_due(item, now):
            continue
        key = f"item:{item['id']}"
        keys.add(key)
        args = {"id": item["id"]}
        due = item["due"].replace("T", " ")
        board.add(
            Card(
                "due",
                t("Overdue") if is_overdue(item, now) else t("Due now"),
                (item["text"], t("Due: {when}", when=due)),
                (
                    Button(t("Done"), command="items.done", args=args),
                    Button(t("Snooze 1 hour"), command="items.snooze", args=args),
                    Button(t("Move to tomorrow"), command="items.tomorrow", args=args),
                ),
                t("It is on your list of open items."),
                key=key,
            )
        )
    for key in set(board.keys("item:")) - keys:
        board.drop(key)
