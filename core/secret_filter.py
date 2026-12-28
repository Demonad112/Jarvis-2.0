"""Keep secrets out of what the conversation model is given.

A tool may read a file, a mail or a page that holds a key, a card number or a
login code. The model rarely needs the value itself, and a cloud model is
somebody else's computer. ``for_model`` puts a marker in its place.

It works by patterns, so it lowers the risk and does not remove it. It is
careful with code: ``token = get_token()`` stays, since the model has to read
code. That is why this is not ``core.security_logging``, which may hide too
much because nobody works with a log line.
"""

from __future__ import annotations

import re
from typing import Any

from core.security_logging import _COMMON_SECRET

MARKER = "[hidden by JARVIS]"

_KEYS = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"[spr]k_(?:live|test)_[A-Za-z0-9]{16,}|"
    r"nvapi-[A-Za-z0-9_-]{20,}|"
    r"xox[abeoprs]-[A-Za-z0-9-]{10,}|"
    r"\d{8,10}:AA[A-Za-z0-9_-]{30,}"  # a Telegram bot
    r")(?![A-Za-z0-9])"
)
_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----"
    r"(?:[A-Za-z0-9+/=:,\s]|\\n|\\r|-(?!----)){40,}"
    r"(?:-----END [A-Z ]{0,30}PRIVATE KEY-----)?"
)

# ── cards ────────────────────────────────────────────────────────────────────

_CARD = re.compile(
    r"(?<![\w.-])(?:"
    r"3[47]\d{2}(?P<a>[ -]?)\d{6}(?P=a)\d{5}|"
    r"3\d{3}(?P<d>[ -]?)\d{6}(?P=d)\d{4}|"
    r"\d{4}(?P<c>[ -]?)\d{4}(?P=c)\d{4}(?P=c)\d{1,7}"
    r")(?![\w-])"
)
# (first and last beginning, lengths): most long numbers are not cards.
_ISSUERS = (
    ("4", "4", (13, 16, 19)),  # Visa
    ("51", "55", (16,)),  # Mastercard
    ("2221", "2720", (16,)),
    ("34", "34", (15,)),  # American Express
    ("37", "37", (15,)),
    ("300", "305", (14,)),  # Diners
    ("36", "36", (14,)),
    ("38", "39", (14,)),
    ("3528", "3589", (16,)),  # JCB
    ("6011", "6011", (16,)),  # Discover
    ("644", "659", (16,)),
    ("62", "62", (16, 17, 18, 19)),  # UnionPay
    ("2200", "2204", (16,)),  # Mir
    ("8600", "8600", (16,)),  # Uzcard
    ("5614", "5614", (16,)),
    ("9860", "9860", (16,)),  # Humo
)


def _is_card(digits: str) -> bool:
    if not any(
        len(digits) in lengths and first <= digits[: len(first)] <= last
        for first, last, lengths in _ISSUERS
    ):
        return False
    total = 0
    for place, digit in enumerate(reversed(digits)):
        number = int(digit) * (2 if place % 2 else 1)
        total += number - 9 if number > 9 else number
    return total % 10 == 0


def _card(match: re.Match) -> str:
    return MARKER if _is_card(re.sub(r"\D", "", match[0])) else match[0]


# ── codes that are sent to sign in ───────────────────────────────────────────

_CODE_NAME = (
    r"(?:\b(?:verification|security|log[- ]?in|sign[- ]?in|one[- ]time|confirmation"
    r"|authentication|access|2fa)[ -](?:code|password|passcode|pin)\b"
    r"|\botp(?: code)?\b|\byour code\b"
    r"|\bкод (?:подтверждения|безопасности|доступа|(?:для )?входа)\b"
    r"|\b(?:одноразовый|проверочный|ваш) (?:код|пароль)\b"
    r"|\b(?:tasdiqlash|tasdiq|kirish|xavfsizlik) kodi(?:ngiz)?\b"
    r"|\bbir martalik (?:kod|parol)(?:i|ingiz)?\b|\bkodingiz\b)"
)
_CODE = r"(?<![\w.,/-])(?:[A-Z]-)?(?:\d{3}[ -]\d{3}|\d{4,8})(?![\w/]|[.,-]\d)"
_CODE_AFTER = re.compile(
    rf"(?P<before>{_CODE_NAME}"
    r"(?:[^\d.\n]{0,40}?(?:\bis\b|:|=|—|–|\bэто\b))?"
    r"[\s:=*\"'—–-]{0,12})"
    rf"{_CODE}",
    re.IGNORECASE,
)
_CODE_BEFORE = re.compile(
    rf"{_CODE}(?P<after>\s*(?:[—–:-]|\bis\b|\bэто\b)?\s*"
    rf"(?:(?:your|the|sizning)\s+)?(?:[A-Z]\w+\s+)?{_CODE_NAME})",
    re.IGNORECASE,
)

# ── "password: ..." ──────────────────────────────────────────────────────────

_LABELLED = re.compile(
    r"(?P<label>"  # also inside a longer name: DB_PASSWORD
    r"(?P<name>password|passwd|passcode|passphrase|pwd|secret(?:[ _-]?key)?|api[ _-]?key"
    r"|access[ _-]?token|auth[ _-]?token|bot[ _-]?token|refresh[ _-]?token"
    r"|\bpin(?:[ -]code)?|\bcvv2?|\bcvc2?|пароль|пин-?код|\bparol(?:i|ingiz)?)"
    r"[\"']?(?:\s*[:=]\s*|\s+(?:is|это)\s*:?\s+))"
    r"(?:(?P<quote>[\"'])(?P<quoted>[^\s\"',+)](?:[^\"'\n]{0,200}[^\s\"'])?)(?P=quote)"
    r"|(?P<plain>[^\s\"'`]{3,200}))",
    re.IGNORECASE,
)
_NOT_A_VALUE = re.compile(
    r"(?i)^(?:[<{$%\[*•.x]|your[-_ ]|os\.|process\.|env\.|none$|null$|true$|false$"
    r"|(?:enter |new |old )?(?:password|secret|token|пароль|parol)$)"
)


def _labelled(match: re.Match) -> str:
    name = match["name"].lower()
    value = match["quoted"] or match["plain"]
    tail = ""
    if match["plain"]:
        value = value.rstrip(".,;)}]")
        tail = match["plain"][len(value) :]
    if not value or _NOT_A_VALUE.match(value):
        return match[0]
    if name.startswith(("pin", "пин", "cv")):
        # "pin = 13" is a microcontroller, "PIN: 4821" is a secret.
        wanted = r"\d{3,4}" if name.startswith("cv") else r"\d{4,8}"
        if not re.fullmatch(wanted, value):
            return match[0]
    elif match["plain"]:
        # Without quotes it may be code or a sentence: "password: str",
        # "password = ask()", "the password is wrong".
        if re.search(r"[()\[\]{}<>]", value) or not re.search(r"\d", value):
            return match[0]
    quote = match["quote"] or ""
    return f"{match['label']}{quote}{MARKER}{quote}{tail}"


def _hide_text(text: str) -> str:
    text = _PRIVATE_KEY.sub(MARKER, text)
    text = _COMMON_SECRET.sub(MARKER, text)
    text = _KEYS.sub(MARKER, text)
    text = _CARD.sub(_card, text)
    text = _CODE_AFTER.sub(lambda m: m["before"] + MARKER, text)
    text = _CODE_BEFORE.sub(lambda m: MARKER + m["after"], text)
    return _LABELLED.sub(_labelled, text)


# ── what the rest of the program uses ────────────────────────────────────────


def hide(value: Any) -> Any:
    """A copy without secrets. What holds none comes back equal."""
    if isinstance(value, str):
        return _hide_text(value)
    if isinstance(value, dict):
        return {key: hide(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)([hide(item) for item in value])
    return value


def for_model(value: Any) -> Any:
    """``hide``, unless the person has switched it off."""
    try:
        from memory.config_manager import get_hide_secrets_enabled

        wanted = get_hide_secrets_enabled()
    except Exception:  # noqa: BLE001 - unreadable settings do not uncover anything
        wanted = True
    return hide(value) if wanted else value


def holds_marker(value: Any) -> bool:
    """Whether a call would write the marker where the real value belongs."""
    if isinstance(value, str):
        return MARKER in value
    if isinstance(value, dict):
        return any(holds_marker(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(holds_marker(item) for item in value)
    return False
