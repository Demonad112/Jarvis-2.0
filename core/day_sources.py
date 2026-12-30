"""What the cards about the day read: the calendar, one mail, the reminders.

It is read to be drawn, never for a model, and nobody has asked for it at that
moment. So it runs in the gateway's channel "card", where a call that would need
a question is refused. A source that is connected and does not answer raises
`Unread`; None means that nothing of the kind is connected.

The first calendar that answers is used: Google's own connection, the native
app, then the older plugin. The same goes for mail, without a native app.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any

from core import tool_policy
from core.i18n import t
from core.tool_gateway import Caller, Refused, Tool, ToolGateway

_CARD = "card"
_DAY = timedelta(days=1)
# Notes in the calendar that nobody has to go to.
_NO_APPOINTMENT = {"workinglocation", "birthday"}
_NO_MEETING = {"focustime", "outofoffice"}
_ADDRESS = re.compile(r"[\w.+-]{1,64}@[\w-]+(\.[\w-]+)+")


class Unread(Exception):
    """Connected, but not read. The text says why, for the person, or nothing."""


@dataclass(frozen=True)
class Person:
    name: str
    address: str = ""


@dataclass(frozen=True)
class Event:
    """Times are local, like those of the open items."""

    id: str
    title: str
    start: datetime
    end: datetime
    all_day: bool = False
    meeting: bool = True
    people: tuple[Person, ...] = ()
    about: str = ""


@dataclass(frozen=True)
class Mail:
    sender: str
    subject: str
    at: datetime | None = None


# ── the calendar ─────────────────────────────────────────────────────────────


def events(start: datetime, end: datetime) -> list[Event] | None:
    """What is not cancelled or declined and is not over at `start`."""
    rows = _first(_calendars(start, end), "calendar")
    if rows is None:
        return None
    found = [event for row in rows if (event := _event(row))]
    found = [e for e in found if e.start < end and (e.end > start or e.start >= start)]
    return sorted(found, key=lambda e: (not e.all_day, e.start, e.title))


def _calendars(start: datetime, end: datetime) -> Iterator[Callable[[], Any]]:
    # Google's connection takes times without a zone and reads them in the
    # calendar's own, so a day more on both sides is asked for.
    wide = {
        "startTime": f"{start - _DAY:%Y-%m-%dT%H:%M:%S}",
        "endTime": f"{end + _DAY:%Y-%m-%dT%H:%M:%S}",
        "orderBy": "startTime",
        "pageSize": 100,
    }
    exact = {
        "time_min": start.astimezone().isoformat(timespec="seconds"),
        "time_max": end.astimezone().isoformat(timespec="seconds"),
        "limit": 100,
    }
    from core.connected_apps.service import service

    for cid in _connections(service, "calendar"):
        yield lambda cid=cid: _answer(
            service.call_tool(cid, "list_events", wide, channel=_CARD)
        ).get("events", [])
    for row in service.connections():
        native = (row.get("metadata") or {}).get("native")
        if native and row.get("app_id") == "google_calendar" and row.get("enabled", True):
            yield lambda cid=row["id"]: service.call_native_tool(
                cid, "google_calendar_list_events", exact, channel=_CARD
            ).get("items", [])
    if _plugin_ready("calendar_control", "calendar"):
        from plugins.calendar_control import events as read

        yield lambda: _by_plugin(
            "calendar_control",
            {"action": "agenda"},
            lambda: read(exact["time_min"], exact["time_max"]),
        )


def _event(row: dict) -> Event | None:
    kind = str(row.get("eventType") or "").replace("_", "").casefold()
    if str(row.get("status") or "").casefold() == "cancelled" or kind in _NO_APPOINTMENT:
        return None
    start, all_day = _moment(row.get("start"))
    if start is None:
        return None
    end, _ = _moment(row.get("end"))
    people = []
    for one in row.get("attendees") or ():
        if one.get("self"):
            if str(one.get("responseStatus") or "").casefold() == "declined":
                return None
        elif not one.get("resource"):  # a room
            address = str(one.get("email") or "")
            name = _line(one.get("displayName")) or address.partition("@")[0]
            people.append(Person(name, address))
    return Event(
        str(row.get("id") or ""),
        _line(row.get("summary")) or t("(no title)"),
        start,
        end or start,
        all_day,
        not all_day and kind not in _NO_MEETING,
        tuple(people),
        _line(re.sub(r"<[^>]{0,500}>", " ", str(row.get("description") or "")[:5000])),
    )


def _moment(value: Any) -> tuple[datetime | None, bool]:
    """Local time, and whether it is a whole day."""
    value = value if isinstance(value, dict) else {}
    if at := value.get("dateTime"):
        return _local(datetime.fromisoformat(str(at)), value.get("timeZone")), False
    if day := value.get("date"):
        return datetime.fromisoformat(str(day)[:10]), True
    return None, False


def _local(at: datetime, zone: Any = None) -> datetime:
    if at.tzinfo is None and zone:
        from zoneinfo import ZoneInfo

        try:
            at = at.replace(tzinfo=ZoneInfo(str(zone)))
        except (KeyError, ValueError, OSError):
            return at
    return at.astimezone().replace(tzinfo=None) if at.tzinfo else at


# ── mail ─────────────────────────────────────────────────────────────────────


def mail_query(event: Event) -> str:
    """One search for the last mail with these people, or about this title. The
    invitation itself is left out. "" when there is nothing to search for."""
    addresses = [p.address for p in event.people if _ADDRESS.fullmatch(p.address)]
    if addresses:
        who = " ".join(f"from:{one} to:{one}" for one in addresses[:5])
        return f"{{{who}}} -filename:invite.ics newer_than:1y"
    words = re.findall(r"\w+", event.title)
    if len(words) < 2:
        return ""
    return f'subject:"{" ".join(words[:12])}" -filename:invite.ics newer_than:1y'


def last_mail(event: Event) -> Mail | None:
    """None when no mail is connected, and also when none was found."""
    query = mail_query(event)
    found = _first(_mailboxes(query), "mail") if query else None
    if not found:
        return None
    return Mail(
        _line(parseaddr(str(found.get("sender") or ""))[0] or found.get("sender")),
        _line(found.get("subject")),
        _mail_time(found.get("date")),
    )


def _mailboxes(query: str) -> Iterator[Callable[[], Any]]:
    from core.connected_apps.service import service

    def newest(cid):
        asked = {"query": query, "pageSize": 1}
        answer = _answer(service.call_tool(cid, "search_threads", asked, channel=_CARD))
        threads = answer.get("threads") or [{}]
        return (threads[0].get("messages") or [{}])[-1]

    for cid in _connections(service, "gmail"):
        yield lambda cid=cid: newest(cid)
    if _plugin_ready("gmail_control", "gmail"):
        from plugins.gmail_control import newest as read

        yield lambda: _by_plugin(
            "gmail_control", {"action": "search"}, lambda: read(query)
        )


def _mail_time(value: Any) -> datetime | None:
    for read in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            return _local(read(str(value)))
        except (ValueError, TypeError):
            continue
    return None


# ── what is on this computer ─────────────────────────────────────────────────


def open_items(now: datetime) -> list[dict]:
    """Everything that is open, the earliest due first."""
    from core import open_items as items

    found = items.listing()
    if items.damaged_on(now.date()):
        raise Unread(t("The list was damaged and is kept in a file of its own."))
    return found


def reminders(now: datetime) -> list[tuple[datetime, str]]:
    """Those still to come today that are not the alarm of an open item."""
    from actions.reminder import list_reminders
    from core import open_items as items

    alarms = {item.get("alarm") for item in items.listing()}
    found = []
    for row in list_reminders():
        at = datetime.fromtimestamp(float(row.get("due") or 0))
        if at.date() == now.date() and at >= now and row.get("id") not in alarms:
            found.append((at, _line(row.get("message"))))
    return found


def stopped_at() -> dict[str, str] | None:
    from core import stopped_at as note

    found = note.stopped_at()
    if found is None and note.exists():
        raise Unread("")
    return found


# ── reading ──────────────────────────────────────────────────────────────────


def _first(sources: Iterator[Callable[[], Any]], what: str) -> Any:
    """The answer of the first source that has one; None when there is none."""
    problem: Exception | None = None
    try:
        for read in sources:
            try:
                return read()
            except Exception as exc:  # noqa: BLE001 - the next one may answer
                print(f"[Day] {what}: {type(exc).__name__}")
                problem = problem or exc
    except Exception as exc:  # noqa: BLE001 - the list of connections itself
        print(f"[Day] {what}: {type(exc).__name__}")
        problem = problem or exc
    if problem is None:
        return None
    raise Unread(_reason(problem)) from problem


def _reason(problem: Exception) -> str:
    from core.connected_apps.google import lost_message

    if isinstance(problem, Refused):
        return t("JARVIS may not read it by itself.")
    return lost_message() if str(problem) == lost_message() else ""


def _connections(service, app: str) -> list[str]:
    from core.connected_apps.google import google_app

    return [
        row["id"]
        for row in service.connections()
        if row.get("enabled", True)
        and not (row.get("metadata") or {}).get("native")
        and google_app(row) == app
    ]


def _answer(result: Any) -> dict:
    """The JSON object in what a server sent."""
    for part in result if isinstance(result, list) else ():
        if part.get("type") == "structured" and isinstance(part.get("data"), dict):
            return part["data"]
    for part in result if isinstance(result, list) else ():
        if part.get("text"):
            value = json.loads(part["text"])
            if isinstance(value, dict):
                return value
    raise ValueError("no JSON object in the answer")


def _plugin_ready(name: str, namespace: str) -> bool:
    from memory.config_manager import get_plugin_enabled, get_plugins_subsystem_enabled

    if not get_plugins_subsystem_enabled() or not get_plugin_enabled(name):
        return False
    from plugins._google_core import is_configured

    return is_configured(namespace)


def _by_plugin(name: str, args: dict, read: Callable[[], Any]) -> Any:
    """The plugin's own reading, by the rules for that action of the plugin."""
    gateway = ToolGateway(
        lambda tool: Tool(tool, lambda _args: read(), source="plugin"),
        tool_policy.decide,
    )
    return gateway.call(name, args, Caller(_CARD))


def _line(value: Any) -> str:
    return " ".join(str(value or "").split())
