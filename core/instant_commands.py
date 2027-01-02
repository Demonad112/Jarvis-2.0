"""Zero-LLM instant command fast-path for unambiguous local commands.

Matches strictly anchored, single-intent commands (media, volume, brightness,
time/date, verified installed apps, lock screen) and dispatches every tool
invocation exclusively through ``core/tool_gateway.py``.

Multi-clause, conversational, or ambiguous inputs always return ``None`` so
they fall through to the LLM unchanged.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from core import confirm, outcome
from core.tool_gateway import BLOCKED, Caller, PENDING, Permit


@dataclass(frozen=True)
class FastMatch:
    """Result of a strict local command match."""

    tool_name: str | None
    args: dict[str, Any]
    ack_key: str
    ack_params: dict[str, Any] = field(default_factory=dict)


# Multi-clause markers that disqualify an input from fast-path execution.
_COMPOUND_RE = re.compile(
    r"\b(?:and|then|also|after|before|because|but|while|plus|explain|tell me why)\b|[;\n]"
)

# Leading wake-word / polite prefixes stripped before anchored matching.
_WAKE_PREFIX_RE = re.compile(
    r"^(?:(?:hey|ok|okay|yo|hi)\s+)?(?:jarvis|jarviz)\b[\s,.:!-]*",
    re.IGNORECASE,
)
_POLITE_PREFIX_RE = re.compile(r"^(?:please|can you|could you)\s+", re.IGNORECASE)
_POLITE_SUFFIX_RE = re.compile(r"\s+(?:please|now)$", re.IGNORECASE)

# Anchored command patterns.
_MEDIA_PAUSE_RE = re.compile(
    r"^(?:pause|resume|play music|pause music|resume music|play pause|pause playback)$"
)
_MEDIA_NEXT_RE = re.compile(
    r"^(?:next song|next track|skip song|skip track|skip this song|skip this track)$"
)
_MEDIA_PREV_RE = re.compile(
    r"^(?:previous song|previous track|prev song|prev track|last song|last track)$"
)

_VOL_MUTE_RE = re.compile(r"^(?:mute|mute volume|mute sound|mute audio)$")
_VOL_UNMUTE_RE = re.compile(r"^(?:unmute|unmute volume|unmute sound|unmute audio)$")
_VOL_UP_RE = re.compile(
    r"^(?:volume up|turn volume up|turn up(?: the)? volume|increase(?: the)? volume|louder)$"
)
_VOL_DOWN_RE = re.compile(
    r"^(?:volume down|turn volume down|turn down(?: the)? volume|decrease(?: the)? volume|quieter)$"
)
_VOL_SET_RE = re.compile(
    r"^(?:(?:set\s+)?(?:the\s+)?volume(?:\s+to)?)\s+(\d{1,3})\s*%?$"
)

_BRIGHT_UP_RE = re.compile(
    r"^(?:brightness up|turn brightness up|turn up(?: the)? brightness|increase(?: the)? brightness|brighter)$"
)
_BRIGHT_DOWN_RE = re.compile(
    r"^(?:brightness down|turn brightness down|turn down(?: the)? brightness|decrease(?: the)? brightness|dimmer)$"
)
_BRIGHT_SET_RE = re.compile(
    r"^(?:(?:set\s+)?(?:the\s+)?brightness(?:\s+to)?)\s+(\d{1,3})\s*%?$"
)

_TIME_RE = re.compile(
    r"^(?:time|what time is it|whats the time|what is the time|current time|tell me the time)$"
)
_DATE_RE = re.compile(
    r"^(?:date|whats the date|what is the date|todays date|what day is it|current date)$"
)

_LOCK_RE = re.compile(
    r"^(?:lock pc|lock my pc|lock the pc|lock screen|lock the screen|lock my screen|lock computer|lock my computer)$"
)

_OPEN_APP_RE = re.compile(r"^(?:open|launch|start)\s+([a-z0-9][a-z0-9 .+\-]{0,38})$")
_WEB_DISQUALIFIERS = frozenset(
    {"youtube", "google", "website", "web", "url", "http", "https", "search", "tab"}
)


def normalize(text: str, *, assistant_name: str = "") -> str:
    """Strip wake-word prefix, normalize whitespace/case, and trim punctuation."""
    s = str(text or "").strip()
    if not s:
        return ""
    s = _WAKE_PREFIX_RE.sub("", s).strip()
    if assistant_name:
        custom = re.compile(
            rf"^(?:(?:hey|ok|okay|yo|hi)\s+)?{re.escape(assistant_name.strip())}\b[\s,.:!-]*",
            re.IGNORECASE,
        )
        s = custom.sub("", s).strip()
    s = s.lower()
    s = s.replace("'", "").replace("\u2019", "")
    s = re.sub(r"[?!.,]+$", "", s).strip()
    s = re.sub(r"\s+", " ", s)
    s = _POLITE_PREFIX_RE.sub("", s).strip()
    s = _POLITE_SUFFIX_RE.sub("", s).strip()
    return s


def _default_app_resolver(query: str) -> str | None:
    """Return canonical installed app name only on a high-confidence catalog match."""
    try:
        from core import installed_apps

        app = installed_apps.find(query)
        if app is None:
            return None
        if installed_apps.score(query, app) >= 80:
            return app.name
    except Exception:
        return None
    return None


def match(
    text: str,
    *,
    now: datetime | None = None,
    assistant_name: str = "",
    app_resolver: Callable[[str], str | None] | None = None,
) -> FastMatch | None:
    """Match an unambiguous local command, or return ``None`` to fall through to the LLM."""
    norm = normalize(text, assistant_name=assistant_name)
    if not norm or len(norm) > 80:
        return None
    if _COMPOUND_RE.search(norm):
        return None

    # Media control
    if _MEDIA_PAUSE_RE.match(norm):
        return FastMatch("computer_settings", {"action": "media_play_pause"}, "Done.")
    if _MEDIA_NEXT_RE.match(norm):
        return FastMatch(
            "computer_settings",
            {"action": "media_next"},
            "Skipping to the next track.",
        )
    if _MEDIA_PREV_RE.match(norm):
        return FastMatch(
            "computer_settings",
            {"action": "media_prev"},
            "Going to the previous track.",
        )

    # Volume
    if _VOL_MUTE_RE.match(norm):
        return FastMatch("computer_settings", {"action": "mute"}, "Muted.")
    if _VOL_UNMUTE_RE.match(norm):
        return FastMatch("computer_settings", {"action": "unmute"}, "Unmuted.")
    if _VOL_UP_RE.match(norm):
        return FastMatch(
            "computer_settings", {"action": "volume_up"}, "Volume increased."
        )
    if _VOL_DOWN_RE.match(norm):
        return FastMatch(
            "computer_settings", {"action": "volume_down"}, "Volume decreased."
        )
    m = _VOL_SET_RE.match(norm)
    if m:
        val = int(m.group(1))
        if 0 <= val <= 100:
            return FastMatch(
                "computer_settings",
                {"action": "volume_set", "value": val},
                "Volume set to {value}%.",
                {"value": val},
            )
        return None

    # Brightness
    if _BRIGHT_UP_RE.match(norm):
        return FastMatch(
            "computer_settings", {"action": "brightness_up"}, "Brightness increased."
        )
    if _BRIGHT_DOWN_RE.match(norm):
        return FastMatch(
            "computer_settings", {"action": "brightness_down"}, "Brightness decreased."
        )
    m = _BRIGHT_SET_RE.match(norm)
    if m:
        val = int(m.group(1))
        if 0 <= val <= 100:
            return FastMatch(
                "computer_settings",
                {"action": "brightness_set", "value": val},
                "Brightness set to {value}%.",
                {"value": val},
            )
        return None

    # Time / Date (pure local formatter, no tool needed)
    if _TIME_RE.match(norm):
        dt = now or datetime.now()
        return FastMatch(None, {}, "It is {time}.", {"time": dt.strftime("%I:%M %p").lstrip("0")})
    if _DATE_RE.match(norm):
        dt = now or datetime.now()
        return FastMatch(None, {}, "Today is {date}.", {"date": dt.strftime("%A, %B %d, %Y")})

    # Lock PC (follows core/tool_policy.py)
    if _LOCK_RE.match(norm):
        return FastMatch(
            "computer_settings", {"action": "lock_screen"}, "Locking the screen."
        )

    # Open installed app (high-confidence match only)
    m = _OPEN_APP_RE.match(norm)
    if m:
        candidate = m.group(1).strip()
        words = candidate.split()
        if (
            1 <= len(words) <= 3
            and "." not in candidate
            and not any(w in _WEB_DISQUALIFIERS for w in words)
        ):
            resolver = app_resolver or _default_app_resolver
            resolved = resolver(candidate)
            if resolved:
                return FastMatch(
                    "open_app",
                    {"app_name": resolved},
                    "Opening {app}.",
                    {"app": resolved},
                )

    return None


def format_ack(
    fast_match: FastMatch,
    translate: Callable[[str], str] | None = None,
) -> str:
    """Format the localized acknowledgment string for a ``FastMatch``."""
    template = translate(fast_match.ack_key) if translate else fast_match.ack_key
    if fast_match.ack_params:
        try:
            return template.format(**fast_match.ack_params)
        except Exception:
            return fast_match.ack_key.format(**fast_match.ack_params)
    return template


PENDING_TEXT = "This waits for your approval."
_REFUSED_TEXT = "Not done: it was not approved."
_UNVERIFIED_TEXT = "I asked for it, but I could not check that it worked."
# The change was done and read back: said with the value the computer reports.
_READ_BACK = {
    "volume_up": ("volume", "Volume increased to {value}%."),
    "volume_down": ("volume", "Volume decreased to {value}%."),
    "volume_set": ("volume", "Volume set to {value}%."),
    "brightness_up": ("brightness", "Brightness increased to {value}%."),
    "brightness_down": ("brightness", "Brightness decreased to {value}%."),
    "brightness_set": ("brightness", "Brightness set to {value}%."),
}
_STILL = {
    "volume": "The volume still reads {value}%. It may already be at its limit.",
    "brightness": "The brightness still reads {value}%. It may already be at its limit.",
}
_MISSED_TEXT = "I asked for {asked}%, but the volume reads {value}%."


@dataclass(frozen=True)
class Receipt:
    """What came of a local command: one of the words of core.outcome, or
    "pending" or "blocked", and the sentence for the person."""

    status: str
    text: str


def _say(
    translate: Callable[[str], str] | None, text: str, values: dict[str, Any]
) -> str:
    template = translate(text) if translate else text
    try:
        return template.format(**values)
    except (KeyError, IndexError, ValueError):
        return text.format(**values)


def receipt_of(
    fast_match: FastMatch,
    result: Any,
    translate: Callable[[str], str] | None = None,
) -> Receipt:
    """What a tool's result means for the person who gave this command."""
    text = str(result or "")

    def told(status: str, words: str, **values: Any) -> Receipt:
        return Receipt(status, _say(translate, words, values))

    if text.startswith("[CONFIRMATION_PENDING]"):
        return told(PENDING, PENDING_TEXT)
    cancelled = "Action cancelled: "
    if text.startswith(cancelled):
        reason = text.removeprefix(cancelled)
        return told(BLOCKED, "Not done: {reason}", reason=reason)
    status, facts = outcome.status(text), outcome.facts(text)
    if status == outcome.ASK:
        reason = facts.get("question", text)
        return told(BLOCKED, "Not done: {reason}", reason=reason)
    if status == outcome.FAILED or (not status and outcome.reads_as_failure(text)):
        reason = facts.get("reason") or text or "?"
        return told(outcome.FAILED, "That did not work: {reason}", reason=reason[:300])
    action = str(fast_match.args.get("action", ""))
    kind, changed = _READ_BACK.get(action, ("", ""))
    if status == outcome.DONE:
        if value := facts.get(kind):
            return told(status, changed, value=value)
        return Receipt(status, format_ack(fast_match, translate))
    if status == outcome.STARTED:  # the tool itself says how it ends
        return Receipt(status, format_ack(fast_match, translate))
    # Unverified, or a tool that says nothing about its outcome.
    if (value := facts.get("volume")) and (asked := facts.get("asked")):
        return told(outcome.UNVERIFIED, _MISSED_TEXT, value=value, asked=asked)
    if kind and (value := facts.get("value")):
        return told(outcome.UNVERIFIED, _STILL[kind], value=value)
    return told(outcome.UNVERIFIED, _UNVERIFIED_TEXT)


def dispatch(
    fast_match: FastMatch,
    gateway: Any,
    *,
    caller: Caller | None = None,
    translate: Callable[[str], str] | None = None,
    later: Callable[[Receipt], None] | None = None,
) -> Receipt:
    """Execute a ``FastMatch`` strictly through ``ToolGateway`` and say what came
    of it. A command that matched is answered here whatever happens: asking the
    model as well could do it a second time.

    ``later`` hears the end of a command that first had to be approved.
    """
    if fast_match.tool_name is None:
        return Receipt(outcome.DONE, format_ack(fast_match, translate))

    def heard(result: Any) -> None:
        if later is None:
            return
        if result is None:  # refused, withdrawn or too late
            later(Receipt(BLOCKED, _say(translate, _REFUSED_TEXT, {})))
        else:
            later(receipt_of(fast_match, result, translate))

    who = caller or Caller("conversation")
    token = confirm.hearing.set(heard)
    try:
        decision = gateway.authorise(fast_match.tool_name, dict(fast_match.args), who)
        if isinstance(decision, Permit):
            return receipt_of(fast_match, gateway.execute(decision), translate)
    except Exception as exc:  # noqa: BLE001 - told, and never tried again
        print(f"[Instant] {fast_match.tool_name}: {type(exc).__name__}: {exc}")
        reason = {"reason": str(exc)[:300] or type(exc).__name__}
        words = _say(translate, "That did not work: {reason}", reason)
        return Receipt(outcome.FAILED, words)
    finally:
        confirm.hearing.reset(token)
    if decision.status == PENDING:
        return Receipt(PENDING, _say(translate, PENDING_TEXT, {}))
    words = _say(translate, "Not done: {reason}", {"reason": decision.text})
    return Receipt(BLOCKED, words)
