"""A chore that worked, kept as a skill to be done again with other values.

    made = draft(title, steps, {"month": "March"})   what would be saved
    steps = read(skill.text)                         the same steps again
    fill(steps[0].args, {"month": "April"})

It is text, not a program. The text of the skill is all there is: the person is
shown it before it is saved, can change it in the settings, and what is repeated
is read from it. core/work_list runs the steps, each as a call of its own tool.

WHAT IS NEVER SAVED
    A value is replaced by a blank, and asked for each time, when its argument
    is named like a secret, when it looks like one, when it was typed into a
    program (it may be a password, and nobody could tell), and when it is long
    or was good for that one run only. The same value is then taken out of the
    other texts too. An answer such as confirmed=true is left out: it was given
    for that run. An ordinary word that is a secret, in an argument with an
    ordinary name, cannot be told apart. That is why the person sees the text.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from core import secret_filter
from core.tool_policy import action_of

MOST_SHOWN = 6000  # characters: more than this nobody reads before pressing
_LONG = 300  # characters of one value
_HEAD = "## Steps"

_BLANK = re.compile(r"\{\{\s*([^\W_][\w -]{0,38}?)\s*\}\}")
_NAME = re.compile(r"[^\W_][\w -]{0,38}")

# ── what is private ──────────────────────────────────────────────────────────

_SECRET_WORDS = frozenset(
    "password passwd passcode passphrase pwd pass pin otp cvv cvc secret token "
    "credential credentials auth authorization cookie cookies apikey "
    "пароль пин parol".split()
)
_SECRET_PAIRS = re.compile(
    r"(?:api|access|private|secret|session|license|recovery|security|sms"
    r"|verification|card) (?:key|code|id|number|phrase)"
)
_ONE_RUN = frozenset({"plan_id"})  # known only to the program that made it
_ANSWERS = frozenset({"confirm", "confirmed"})
# What an action does with the keyboard, and the arguments that are not typed.
_TYPING = frozenset({"type", "smart_type", "paste", "type_text", "fill_form"})
_NOT_TYPED = frozenset({"action", "selector", "browser", "app_name", "clear_first"})
_POINTING = frozenset(
    {"click", "left_click", "double_click", "right_click", "drag", "move"}
)
_KEY = re.compile(r"(?=.*[^\W\d_])(?=.*\d)(?=.*[!@#$^&+=~])\S{8,64}")
_RANDOM = re.compile(r"(?=(?:[a-z]*\d){3})(?=(?:\d*[a-z]){3})[a-z0-9]{20,}", re.I)
_PARTS = re.compile(r"[\s/\\?&=:;,\"'<>()\[\]{}|]+")
_ADDRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _names_a_secret(name: str) -> bool:
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    words = " ".join(re.split(r"[\W_]+", words)).casefold().strip()
    return bool(_SECRET_WORDS & set(words.split()) or _SECRET_PAIRS.search(words))


def looks_secret(value: Any) -> bool:
    text = str(value)
    if secret_filter.hide(text) != text or re.search(r"://[^/\s]*:[^/\s]*@", text):
        return True
    if any(
        _names_a_secret(name) for name in re.findall(r"[?&#]([\w.-]+)=[^&\s]", text)
    ):
        return True
    return any(_RANDOM.search(part) for part in _PARTS.split(text)) or any(
        _KEY.fullmatch(word) and "://" not in word and not _ADDRESS.fullmatch(word)
        for word in text.split()
    )


def _is_typed(tool: str, action: str, name: str, value: Any) -> bool:
    if action in _TYPING:
        # computer_settings may be given what to type in its description.
        aside = {"description"} if tool != "computer_settings" else set()
        return name not in _NOT_TYPED | aside
    # A password can also be pressed key by key.
    return name in ("key", "keys", "value") and bool(
        action in ("press", "press_key", "hotkey")
        and re.fullmatch(r"[^\W_]", str(value).strip())
    )


def _leaves(value: Any, name: str = "") -> Iterator[tuple[str, Any]]:
    """Every single value, with the names that lead to it."""
    if isinstance(value, Mapping):
        for key, item in value.items():
            yield from _leaves(item, f"{name} {key}".strip())
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _leaves(item, name)
    elif value is not None and not isinstance(value, bool):
        yield name, value


def _keys(value: Any) -> Iterator[str]:
    if isinstance(value, Mapping):
        yield from map(str, value)
        value = list(value.values())
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from _keys(item)


def private(tool: str, action: str, args: Mapping) -> list[tuple[str, Any]]:
    """(argument, value) of what must not be written down."""
    action = action_of(tool, {**args, "action": action or args.get("action")})
    return [
        (path.split()[-1], value)
        for name, whole in args.items()
        for path, value in _leaves(whole, str(name))
        if str(value).strip()
        and (
            _names_a_secret(path)
            or looks_secret(value)
            or _is_typed(tool, action, str(name), value)
        )
    ]


def without_private(text: str, tool: str, action: str, args: Mapping) -> str:
    """What a tool answered, which may repeat what it was given to type."""
    for _name, value in private(tool, action, args):
        # A tool may repeat only the beginning of it.
        for piece in (str(value), str(value)[:60]):
            if len(piece) > 2:
                text = text.replace(piece, secret_filter.MARKER)
    return text


# ── the steps ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Saved:
    what: str
    tool: str
    action: str
    check: str
    args: dict
    program: str = ""  # the one that the keys went to
    checked: bool = True  # whether the tool itself could confirm it


@dataclass(frozen=True)
class Chore:
    steps: tuple[Saved, ...]
    blanks: tuple[str, ...]  # what changes; the person says it
    private: tuple[str, ...]  # what was not saved; also asked for


@dataclass(frozen=True)
class Draft:
    name: str
    text: str
    chore: Chore


def draft(title: str, steps: Iterable[Any], values: Mapping[str, Any]) -> Draft:
    """`steps` are those of a work list that is over, `values` the blanks that
    the model names, each with its value in that run."""
    steps = list(steps)
    own = [title, *(text for s in steps for text in (s.what, s.check))]
    own += [str(text) for s in steps for _, text in _leaves(s.args)]
    if any(_BLANK.search(text) for text in own):
        raise ValueError("a step holds {{...}} itself, which is the sign for a blank.")
    named: dict[str, str] = {}
    for name, value in values.items():
        value = "" if isinstance(value, (Mapping, list)) else str(value).strip()
        if not _NAME.fullmatch(str(name)) or not value:
            raise ValueError("every blank needs a short name and the value it had.")
        named[str(name)] = value
    if len(set(named.values())) < len(named):
        raise ValueError("two blanks have the same value; give it one name.")

    hidden: dict[str, str] = {}  # value: its blank
    kept = []
    for number, step in enumerate(steps, 1):
        if step.tool == "computer_control" and _action(step) in _POINTING:
            raise ValueError(
                f"step {number} uses a fixed place on the screen, where something "
                "else may be next time. Do it with screen_click, which looks for "
                "the thing itself, and save that run."
            )
        if step.place == "":
            raise ValueError(
                f"step {number} used the keyboard in a program that JARVIS could "
                "not name, so it could not see whether it is the same next time."
            )
        args = {
            key: value
            for key, value in step.args.items()
            if key not in _ANSWERS and key != "action"
        }
        kept.append(args)
        one_run = [(k, v) for k, v in args.items() if k in _ONE_RUN]
        long = [
            (path.split()[-1], value)
            for path, value in _leaves(args)
            if len(str(value)) > _LONG
        ]
        for name, value in private(step.tool, step.action, args) + one_run + long:
            value = str(value)
            if value not in hidden:
                hidden[value] = _free(name, {*named, *hidden.values()})
    # What the person calls a blank anyway keeps that name, but stays private.
    for name, value in named.items():
        if value in hidden or looks_secret(value) or _names_a_secret(name):
            hidden[value] = name

    for name in _keys(kept):
        if looks_secret(name) or any(v in name for v in hidden if len(v) > 2):
            raise ValueError("the name of an argument looks like a secret.")
    swap = _Swap(named, hidden)
    saved = tuple(
        Saved(
            _line(swap(step.what)),
            step.tool,
            step.action,
            _line(swap(step.check)),
            swap.all(args),
            step.place or "",
            step.state == "done",
        )
        for step, args in zip(steps, kept)
    )
    used = open_blanks([one.args for one in saved])
    if missing := [name for name in named if name not in used]:
        raise ValueError(
            f"no step holds the value given for: {', '.join(missing)}. Give the "
            "value exactly as it was in the arguments."
        )
    private_names = tuple(name for name in used if name in hidden.values())
    chore = Chore(
        saved, tuple(n for n in used if n not in private_names), private_names
    )
    text = _write(chore)
    if secret_filter.hide(text) != text:
        raise ValueError("what would be saved still looks like it holds a secret.")
    if len(text) > MOST_SHOWN:
        raise ValueError("the steps are too long to be looked through and saved.")
    name = _BLANK.sub(r"(\1)", _line(swap(title))).replace('"', "'").replace("''", "'")
    return Draft(name[:80].strip(), text, chore)


def _action(step: Any) -> str:
    return action_of(step.tool, {**step.args, "action": step.action})


def _free(name: str, taken: set[str]) -> str:
    name = " ".join(re.sub(r"[^\w -]|_", " ", name).split())[:30] or "value"
    if not _NAME.fullmatch(name):
        name = "value"
    names = (name, *(f"{name} {n}" for n in range(2, 1000)))
    return next(one for one in names if one not in taken)


class _Swap:
    """Values out, blanks in, everywhere and in one go."""

    def __init__(self, named: Mapping[str, str], hidden: Mapping[str, str]) -> None:
        self._blank = {value: name for name, value in named.items()} | dict(hidden)
        parts = [
            # A secret also inside a word; an ordinary value only as a whole one.
            re.escape(value) if value in hidden else rf"(?<!\w){re.escape(value)}(?!\w)"
            for value in sorted(self._blank, key=len, reverse=True)
            if len(value) > 2
        ]
        self._any = re.compile("|".join(parts)) if parts else None

    def __call__(self, text: str) -> str:
        if text.strip() in self._blank:
            return f"{{{{{self._blank[text.strip()]}}}}}"
        if self._any is None:
            return text
        return self._any.sub(lambda m: f"{{{{{self._blank[m[0]]}}}}}", text)

    def all(self, value: Any) -> Any:
        if isinstance(value, Mapping):
            return {key: self.all(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.all(item) for item in value]
        if value is None or isinstance(value, bool):
            return value
        new = self(str(value))
        return value if new == str(value) else new


def _line(text: str) -> str:
    """One line in which nothing is invisible."""
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def _json(value: Any) -> str:
    def seen(char: str) -> str:
        return char if char.isprintable() else json.dumps(char)[1:-1]

    return "".join(map(seen, json.dumps(value, ensure_ascii=False)))


# ── the text ─────────────────────────────────────────────────────────────────


def _write(chore: Chore) -> str:
    lines = [
        "To do this again, call work_list with action=do_again, the id of this skill "
        "and arguments with a value for each blank. Ask the user for values they have "
        "not said. JARVIS then goes through exactly these steps: do not do them any "
        "other way.",
        "",
        f"Blanks: {', '.join(chore.blanks) or 'none'}",
        f"Not saved, asked for each time: {', '.join(chore.private) or 'none'}",
        "",
        _HEAD,
    ]
    for number, step in enumerate(chore.steps, 1):
        lines += ["", f"{number}. {step.what}", f"   - Tool: {step.tool}"]
        if step.action:
            lines.append(f"   - Action: {step.action}")
        if step.program:
            lines.append(f"   - Program: {step.program}")
        lines += [
            f"   - Check: {step.check}",
            f"   - Confirmed by the tool: {'yes' if step.checked else 'no'}",
            f"   - Arguments: {_json(step.args)}",
        ]
    return "\n".join(lines)


_STEP = re.compile(r"\d+\.\s+(\S.*)")
_FIELD = re.compile(
    r"-\s*(Tool|Action|Program|Check|Confirmed by the tool|Arguments):\s*(.*)"
)


def holds_steps(text: str) -> bool:
    return any(line.strip() == _HEAD for line in text.splitlines())


def read(text: str) -> Chore:
    """ValueError names the line that cannot be read: a step is never guessed."""
    lines = [line.strip() for line in text.splitlines()]
    if _HEAD not in lines:
        raise ValueError("This skill holds no steps that can be done again.")
    head, rows = lines[: lines.index(_HEAD)], lines[lines.index(_HEAD) + 1 :]
    shown = next(
        (line.partition(":")[2] for line in head if line.startswith("Blanks:")), ""
    )
    found: list[dict] = []
    for line in filter(None, rows):
        if match := _STEP.fullmatch(line):
            found.append({"what": match[1]})
        elif (match := _FIELD.fullmatch(line)) and found and match[1] not in found[-1]:
            found[-1][match[1]] = match[2].strip()
        else:
            raise ValueError(f"This line of the skill cannot be read: {line[:80]}")
    steps = tuple(_step(number, one) for number, one in enumerate(found, 1))
    if not steps:
        raise ValueError("This skill holds no steps that can be done again.")
    names = open_blanks([one.args for one in steps])
    listed = {" ".join(one.split()) for one in shown.split(",")}
    # Only what is listed as an ordinary blank may be shown and written down.
    blanks = tuple(n for n in names if n in listed and not _names_a_secret(n))
    return Chore(steps, blanks, tuple(n for n in names if n not in blanks))


def _step(number: int, row: Mapping[str, str]) -> Saved:
    try:
        args = json.loads(row.get("Arguments") or "{}")
    except (ValueError, RecursionError):
        args = None
    if not isinstance(args, dict) or not row.get("Tool") or not row.get("Check"):
        raise ValueError(
            f"Step {number} of the skill needs its tool, its check and the arguments "
            "as one JSON object."
        )
    return Saved(
        row["what"],
        row["Tool"],
        row.get("Action", ""),
        row["Check"],
        # Also when the person has written one in: it is asked anew each time.
        {key: value for key, value in args.items() if key not in _ANSWERS},
        row.get("Program", ""),
        row.get("Confirmed by the tool", "").casefold() != "no",
    )


# ── the values ───────────────────────────────────────────────────────────────


def open_blanks(args: Any) -> list[str]:
    """The blanks that still have no value, in their order."""
    texts = [str(value) for _, value in _leaves(args)]
    return list(dict.fromkeys(name for text in texts for name in _BLANK.findall(text)))


def shown(text: str, values: Mapping[str, Any]) -> str:
    """A text for the person, with the values that may be written down."""
    return _BLANK.sub(r"(\1)", fill(text, values))


def fill(value: Any, values: Mapping[str, Any]) -> Any:
    """Blanks without a value stay. A value goes into a text that was taken
    apart already, so it cannot bring an argument of its own."""
    if isinstance(value, Mapping):
        return {key: fill(item, values) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [fill(item, values) for item in value]
    if not isinstance(value, str):
        return value
    return _BLANK.sub(
        lambda m: str(values[m[1]]) if m[1] in values else m[0], value
    )


def given(chore_names: Iterable[str], values: Any) -> dict[str, str]:
    """The values for blanks of these names, as plain text."""
    names = list(chore_names)
    if not isinstance(values, Mapping):
        raise ValueError("Nothing was done: the values have to be one JSON object.")
    if wrong := [str(name)[:40] for name in values if name not in names]:
        raise ValueError(
            f"Nothing was done: there is no blank {', '.join(wrong)}. "
            f"The blanks are: {', '.join(names) or 'none'}."
        )
    if any(isinstance(v, (Mapping, list)) or v is None for v in values.values()):
        raise ValueError("Nothing was done: a value has to be a text or a number.")
    if any(_BLANK.search(str(value)) for value in values.values()):
        raise ValueError("Nothing was done: a value cannot hold a blank itself.")
    return {
        name: str(value).lower() if isinstance(value, bool) else str(value)
        for name, value in values.items()
    }
