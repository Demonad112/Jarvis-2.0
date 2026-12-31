"""A short list of tools, and a way to find the others.

The declarations of all tools took about 25,000 tokens of every session. With
this the model gets the everyday ones (`BASE`) in full and the rest by name:

    find_tools(query)             the full declarations of what fits
    use_tool(name, arguments)     calls one of them

NOTHING GETS EASIER TO RUN
    `use_tool` is no tool of its own. `unwrap` turns it into the call that was
    meant before core/tool_gateway sees it, so the policy, the question, the
    session trust and the record are about the real tool, under its own name.
    `find_tools` only reads declarations that this session was offered anyway.

    A call by name can be made without having read the declaration. If it names
    an argument that the tool does not have, or leaves out one that it needs,
    nothing runs and the answer is the declaration. Otherwise a guessed argument
    would be ignored and the tool would do whatever it does by default.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping

from core.action_loader import strip_meta

FIND, USE = "find_tools", "use_tool"

# What people ask for every day, what the prompt tells the model to use, and
# what has to work at once: looking, remembering, stopping, going back.
BASE = frozenset(
    {
        "action_history",
        "browser_control",
        "cancel_pending_action",
        "close_camera",
        "computer_control",
        "computer_settings",
        "file_controller",
        "file_processor",
        "open_app",
        "recall_conversation",
        "recall_memory",
        "reminder",
        "save_memory",
        "screen_process",
        "send_message",
        "show_jarvis_settings",
        "shutdown_jarvis",
        "system_status",
        "task_engine",
        "undo",
        "use_skill",
        "video_player",
        "weather_report",
        "web_search",
        "workspace_files",
    }
)

DECLARATIONS = [
    {
        "name": FIND,
        "tier": "core",
        "description": (
            "Finds more of your tools. Your list holds only the everyday ones; the "
            "prompt names the others. Call this before you say that something is not "
            "possible, and before the first use of a tool that is not in your list. "
            "It answers with full descriptions; then call the one that fits with "
            f"{USE}. Do not mention the search to the user."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {
                    "type": "STRING",
                    "description": "The tool's name, or what it should do in a few "
                    "English words, whatever language the user speaks",
                }
            },
            "required": ["query"],
        },
    },
    {
        "name": USE,
        "tier": "core",
        "description": (
            f"Calls a tool that is not in your list, as {FIND} described it. It is "
            "the same as calling that tool directly, questions to the user included."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING", "description": "The exact name"},
                "arguments": {
                    "type": "STRING",
                    "description": "Its arguments as one JSON object, for example "
                    '{"action": "list"}',
                },
            },
            "required": ["name", "arguments"],
        },
    },
]

_MOST_FOUND = 4
_MOST_CHARACTERS = 10_000
_WEAK = 0.35  # of the best score; what is below is only named
_NO_MEANING = frozenset(
    "a an and are for from in is it me my of on or please the this to tool tools use "
    "user what with".split()
)


def _words(text: object) -> list[str]:
    words = re.findall(r"[^\W_]+", str(text or "").casefold())
    return [_stem(word) for word in words if word not in _NO_MEANING]


def _stem(word: str) -> str:
    """Enough to match "emails" with "email" and "changing" with "change".
    Short words keep their end: "notes" must not become "not"."""
    for ending in ("ing", "ies", "ed", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            word = word[: -len(ending)] + ("y" if ending == "ies" else "")
            break
    return word[:-1] if word.endswith("e") and len(word) > 4 else word


def _arguments_text(schema: object) -> str:
    if not isinstance(schema, Mapping):
        return ""
    parts = [str(schema.get("description") or "")]
    parts += [str(value) for value in schema.get("enum") or ()]
    for name, inner in (schema.get("properties") or {}).items():
        parts += [str(name), _arguments_text(inner)]
    parts.append(_arguments_text(schema.get("items")))
    return " ".join(parts)


class ToolSearch:
    """The tools of one session. ``offered`` are the declarations that it would
    have been given in full."""

    def __init__(
        self,
        offered: Iterable[Mapping],
        *,
        active_extra_tools: Iterable[str] = (),
    ) -> None:
        self._all = {str(tool["name"]): dict(tool) for tool in offered}
        # A tool that lets the model talk on while it works has to be declared:
        # the Live API knows that only of declared ones.
        self._others = {
            name: tool
            for name, tool in self._all.items()
            if name not in BASE and tool.get("behavior") != "NON_BLOCKING"
        }
        self.declared = [
            tool for name, tool in self._all.items() if name not in self._others
        ] + DECLARATIONS
        self.active_extra_tools: set[str] = {
            name for name in (active_extra_tools or ()) if name in self._others
        }
        # Everything can be found, also what is declared: a small model may get
        # even less than `declared` (providers/schema.py, budget).
        self._weights = {name: self._weigh(tool) for name, tool in self._all.items()}
        seen = Counter(word for words in self._weights.values() for word in words)
        self._rare = {
            word: math.log(1 + len(self._all) / count) for word, count in seen.items()
        }

    @staticmethod
    def _weigh(tool: Mapping) -> dict[str, float]:
        weights: dict[str, float] = {}
        for text, weight in (
            (_arguments_text(tool.get("parameters")), 1.0),
            (tool.get("description"), 2.0),
            (tool.get("brief"), 3.0),
            (tool["name"], 5.0),
        ):
            for word in _words(text):
                weights[word] = max(weight, weights.get(word, 0.0))
        return weights

    def prompt(self, apps: Iterable[str] = (), connected: Iterable[str] = ()) -> str:
        """The list of abilities for the prompt. The tools of connected apps can
        be hundreds with long names, so only their apps are named."""
        hidden = set(connected)
        text = ", ".join(tool["name"] for tool in self.declared)
        more = []
        for name, tool in self._others.items():
            if name in hidden:
                continue
            brief = str(tool.get("brief") or "").strip()
            more.append(f"{name} ({brief})" if brief else name)
        if apps := sorted(set(apps)):
            more.append(f"the tools of the connected apps {', '.join(apps)}")
        if more:
            text += (
                f"\nYou can do these too. Look them up with {FIND}, then call them "
                f"with {USE}: {', '.join(more)}"
            )
        return text

    def find(self, query: object) -> str:
        """For the model: full declarations of the best, names of the next."""
        ranked = self._ranked(str(query or ""))
        if not ranked:
            return (
                "No tool fits. Try once more with other English words or with a name "
                "from the list in your instructions."
            )
        full, named, size = [], [], 0
        for score, name in ranked:
            text = self.describe(name)
            fits = len(full) < _MOST_FOUND and size + len(text) <= _MOST_CHARACTERS
            if not full or (fits and score >= ranked[0][0] * _WEAK):
                full.append(text)
                size += len(text)
            elif len(named) < 5:
                named.append(name)
        for item in full:
            try:
                found_name = json.loads(item).get("name")
                if found_name in self._others:
                    self.active_extra_tools.add(found_name)
            except ValueError:
                pass
        answer = f"Call the one that fits with {USE}:\n" + "\n".join(full)
        return answer + (f"\nAlso: {', '.join(named)}" if named else "")

    def activate(self, names: Iterable[str]) -> set[str]:
        """Mark discovered non-core tools active for this chat/reconnect."""
        for name in names:
            if name in self._others:
                self.active_extra_tools.add(name)
        return set(self.active_extra_tools)

    def declared_for_session(self) -> list[dict]:
        """Core declarations + find/use + any tools activated in this chat."""
        if not self.active_extra_tools:
            return list(self.declared)
        extras = [
            self._others[name]
            for name in self._others
            if name in self.active_extra_tools
        ]
        return [
            tool for name, tool in self._all.items() if name not in self._others
        ] + extras + DECLARATIONS

    def schema_token_estimate(self) -> int:
        """Estimated token count of the active session's tool declarations."""
        from providers.schema import estimate_tokens

        return estimate_tokens(self.declared_for_session())

    def _ranked(self, query: str) -> list[tuple[float, str]]:
        asked = set(_words(query))
        exact = set(re.findall(r"\w+", query.casefold()))
        ranked = []
        for name, weights in self._weights.items():
            score = sum(
                weights[word] * self._rare[word] for word in asked if word in weights
            )
            if name.casefold() in exact:
                score += 1000.0
            if score:
                ranked.append((score, name))
        return sorted(ranked, key=lambda one: (-one[0], one[1]))

    def describe(self, name: str) -> str:
        (tool,) = strip_meta([self._all[name]])
        shown = {k: tool[k] for k in ("name", "description", "parameters") if k in tool}
        return json.dumps(shown, ensure_ascii=False)

    def unwrap(self, args: object) -> tuple[str, dict]:
        """The call that `use_tool` stands for. ValueError tells the model why
        there is none."""
        if not isinstance(args, Mapping):
            raise ValueError(f"{USE} needs a name and arguments. Nothing was done.")
        name = str(args.get("name") or "").strip()
        tool = self._all.get(name)
        if tool is None:
            raise ValueError(
                f"There is no tool '{name[:80]}'. Nothing was done. Look for the "
                f"right name with {FIND}."
            )
        given = args.get("arguments")
        if isinstance(given, str):
            try:
                given = json.loads(given) if given.strip() else {}
            except ValueError:
                given = "?"
        given = {} if given is None else given
        if not isinstance(given, Mapping) or set(args) - {"name", "arguments"}:
            raise ValueError(
                "Nothing was done: 'arguments' has to be one JSON object with all "
                f"arguments of the tool in it. {self.describe(name)}"
            )
        schema = tool.get("parameters") or {}
        known = schema.get("properties") or {}
        wrong = sorted(str(key) for key in given if known and key not in known)
        missing = [key for key in schema.get("required") or () if key not in given]
        if wrong or missing:
            problem = ", ".join(
                [f"no argument '{key[:40]}'" for key in wrong[:5]]
                + [f"'{key}' is missing" for key in missing]
            )
            raise ValueError(
                f"Nothing was done: {problem}. Read this and call again: "
                f"{self.describe(name)}"
            )
        return name, dict(given)
