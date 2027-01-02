"""The start card of the Development view: where the person stopped, what is due
next, and the focus timer (core/focus.py).

Every line comes from what is on this computer, without a model or a network. Of
the calendar only what was read last is known. A line says so when there is
nothing to tell, so that an empty card is not taken for a broken one.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from core import cards, day_sources, focus, stopped_at
from core.day_brief import _short, _stopped_line, _told, _try
from core.i18n import t
from core.ipc import messages as m


class Quiet(focus.Teller):
    """A card beside the drop says that the time is over, without a sound."""

    def finished(self, minutes: int, rest: int, long: bool) -> None:
        ended = focus.timer().last()
        now = time.time()
        # The time keeps two sessions of a day apart; see cards.Board.add.
        told = t("{minutes} min, until {time}", minutes=minutes, time=focus.clock_time(now))
        task = ended.task if ended else ""
        cards.add(
            cards.Card(
                "focus",
                t("Focus session finished"),
                tuple(line for line in (task, told) if line),
                (cards.Button(t("Close")),),
                expires=now + 1800,
                key="focus",
                at_once=True,
            )
        )


def card(project: str, event: day_sources.Event | None) -> m.FocusInfo:
    from memory.config_manager import get_focus_shortcut

    now = datetime.now()
    block = focus.timer().now()
    return m.FocusInfo(
        stopped=_stopped(project, now),
        due=_due(now, event),
        timer=[_running(block, now.timestamp())] if block else [],
        last="" if block else _last(focus.timer().last(), now),
        minutes=focus.MINUTES,
        shortcut=focus.shortcut_name(get_focus_shortcut()),
    )


def _stopped(project: str, now: datetime) -> str:
    if line := _stopped_line(stopped_at.stopped_at(project), now):
        return line
    if project:
        return t("No earlier work on this project is noted yet.")
    return t("No earlier work is noted yet.")


def _due(now: datetime, event: day_sources.Event | None) -> str:
    """The first that is late or due, of the open items, today's reminders and
    the calendar."""
    from core import open_items

    items, trouble = _try(lambda: day_sources.open_items(now), t("Open items"))
    alarms, problem = _try(lambda: day_sources.reminders(now), t("Reminders"))
    found: list[tuple[datetime, str]] = []
    for item in items or ():
        due = open_items.when(item)
        if due is None or _put_off(item, now):
            continue
        told = _told(item, now)
        if due.date() > now.date():
            told += f" ({due:%d.%m.%Y}{f' {due:%H:%M}' if 'T' in item['due'] else ''})"
        found.append((due, told))
    found += [(at, f"{_short(text)} ({at:%H:%M})") for at, text in alarms or ()]
    if event:
        found.append((event.start, f"{_short(event.title)} ({event.start:%H:%M})"))
    if found:
        return t("Next: {what}", what=min(found)[1])
    return trouble or problem or t("Nothing with a date is known.")


def _put_off(item: dict, now: datetime) -> bool:
    try:
        return datetime.fromisoformat(item.get("snoozed") or "0001-01-01") > now
    except ValueError:
        return False


def _running(block: focus.Block, now: float) -> m.FocusTimer:
    told = t(
        "{minutes} min left, until {time}",
        minutes=block.left(now),
        time=focus.clock_time(block.ends),
    )
    whole = block.ends - block.began
    # In steps of a minute, as it is told.
    over = 100 * (1 - block.left(now) * 60 / whole)
    return m.FocusTimer(
        phase=block.phase,
        title=block.task[:1000],
        told=told,
        share=min(100.0, max(0.0, over)),
    )


def _last(ended: focus.Ended | None, now: datetime) -> str:
    if ended is None or now - datetime.fromtimestamp(ended.at) > timedelta(hours=12):
        return ""
    at = focus.clock_time(ended.at)
    if ended.how == "finished":
        return t("Finished at {time}: {minutes} min.", time=at, minutes=ended.minutes)
    if ended.how == "cancelled":
        return t(
            "Ended early at {time}, after {minutes} min. It was not counted.",
            time=at,
            minutes=ended.spent,
        )
    return t(
        "A session was to end at {time}, but JARVIS was closed or the computer "
        "slept. It was not counted.",
        time=at,
    )
