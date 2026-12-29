"""What JARVIS did, from its own record of tool calls.

The record (core/approval_log) has the names of tools and what came of them,
never what was written, to whom or in which file. So this answers "did that
work?" and "what have you done since ten?", not "what did the mail say?".
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from core import approval_log

_MOST = 50

# What the tool said about itself (core/outcome) when it ran to its end.
_RAN = {
    "done": "done",
    "unverified": "ran, but it could not be confirmed that it worked",
    "failed": "failed",
    "started": "started; whether it finished is not in this record",
    "ask": "asked the user something first",
    "": "ran; the result was not checked",
}
_OTHER = {
    "failed": "failed",
    "asked": "waited for the user's approval",
    "denied": "not done: not allowed",
    "blocked": "not done: JARVIS was locked, stopped or only planning",
    "invalid": "not done: the call was wrong",
    "unknown": "not done: there is no such tool",
    "bypass": "not done: it did not come through the permission check",
}
# "trusted" is followed by its own "ran", and a "step" belongs to a longer task.

TOOL = {
    "name": "action_history",
    "description": (
        "Lists what you did on this computer and what came of it. Use it when the "
        "user asks what you just did or whether something worked. It knows tools, "
        "times and outcomes, not contents, recipients or files."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "minutes": {"type": "INTEGER", "description": "Only the last N minutes"},
            "tool": {"type": "STRING", "description": "Part of a tool's name"},
            "only_problems": {"type": "BOOLEAN"},
            "limit": {"type": "INTEGER", "description": "Default 10, at most 50"},
        },
    },
    "handler": lambda parameters, **_ctx: history(parameters),
}


# Looking this up, and looking for a tool (core/tool_search), did nothing.
_NOT_ACTIONS = (TOOL["name"], "find_tools")


def _outcome(entry: dict) -> str:
    event = str(entry.get("event") or "")
    if event == "ran":
        return _RAN.get(str(entry.get("status") or ""), _RAN[""])
    text = _OTHER.get(event, "")
    if event == "failed" and entry.get("error"):
        text += f" ({str(entry['error'])[:60]})"
    return text


def _is_problem(entry: dict) -> bool:
    if entry.get("event") == "ran":
        return entry.get("status") in ("failed", "unverified")
    return entry.get("event") != "asked"


def _when(entry: dict) -> datetime | None:
    try:
        when = datetime.fromisoformat(str(entry.get("at")))
    except ValueError:
        return None
    return when if when.tzinfo else when.astimezone()


def history(parameters: dict | None = None) -> str:
    asked = parameters or {}
    minutes = max(0, min(int(asked.get("minutes") or 0), 60 * 24 * 365))
    limit = max(1, min(int(asked.get("limit") or 10), _MOST))
    wanted = str(asked.get("tool") or "").strip().lower().replace(" ", "_")
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)

    found = []
    for entry in reversed(approval_log.read("tool_calls")):
        name, outcome, when = str(entry.get("tool") or "?"), _outcome(entry), _when(entry)
        if not outcome or when is None or name in _NOT_ACTIONS:
            continue
        if minutes and when < since:
            continue
        if wanted and wanted not in name.lower():
            continue
        if asked.get("only_problems") and not _is_problem(entry):
            continue
        found.append((when.astimezone(), name, entry, outcome))

    if not found:
        return "The record holds no such actions. Say so; do not guess."
    lines = []
    for when, name, entry, outcome in found[:limit]:
        action = f" ({entry['action']})" if entry.get("action") else ""
        took = entry.get("ms")
        took = f", {took / 1000:.1f} s" if isinstance(took, (int, float)) else ""
        lines.append(f"{when:%Y-%m-%d %H:%M:%S} {name}{action}: {outcome}{took}")
    more = len(found) - len(lines)
    return (
        f"Newest first, {len(lines)} of {len(found)}:\n"
        + "\n".join(lines)
        + (f"\n{more} older ones are not shown." if more else "")
        + "\nSay it in plain words, without names of tools. Never call something "
        "done that is not marked done."
    )
