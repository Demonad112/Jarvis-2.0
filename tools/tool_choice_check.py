"""Does the short list of tools still pick the right one?

Run with ``python -m tools.tool_choice_check``. It needs the Gemini key of the
profile and spends some of its quota: up to about four requests for each of the
sentences in tools/tool_requests.py. No tool is run, only the choice is looked at.
It asks a text model; the Live model of the conversation may choose differently.

The short list may be switched on by default when it is right about as often as
the full one.
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from core.action_loader import strip_meta
from core.tool_search import FIND, USE, ToolSearch
from tools.tool_requests import REQUESTS

_TIMEOUT_MS = 30_000
_STEPS = 4  # calls of a model for one sentence with the short list
_WAITS = (20, 40, 60)  # seconds, after the rate limit was reached


def choose(ask, said: str, search: ToolSearch | None) -> str:
    """The first real tool the model calls, "" for none. ``ask(contents)`` gives
    the next (name, arguments) or None."""
    contents: list = [("user", said)]
    for _ in range(_STEPS):
        call = ask(contents)
        if call is None:
            return ""
        name, args = call
        if search is None or name not in (FIND, USE):
            return name
        if name == FIND:
            answer = search.find(args.get("query"))
        else:
            try:
                return search.unwrap(args)[0]
            except ValueError as problem:
                answer = str(problem)
        contents += [("call", call), ("answer", (name, answer))]
    return ""


def _asker(client, model: str, prompt: str, tools: list):
    from google.genai import types

    # Talking on during a call exists only in the Live API.
    tools = [{k: v for k, v in t.items() if k != "behavior"} for t in strip_meta(tools)]
    config = types.GenerateContentConfig(
        system_instruction=prompt,
        temperature=0,
        tools=[{"function_declarations": tools}],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    def ask(contents):
        turns = []
        for kind, what in contents:
            if kind == "user":
                part = types.Part(text=what)
            elif kind == "call":  # the model's own part, with its signature
                part = what[2]
            else:
                part = types.Part.from_function_response(
                    name=what[0], response={"result": what[1]}
                )
            role = "model" if kind == "call" else "user"
            turns.append(types.Content(role=role, parts=[part]))
        for wait in (*_WAITS, None):
            try:
                reply = client.models.generate_content(
                    model=model, contents=turns, config=config
                )
                break
            except Exception as error:
                # Retry rate limits and transient 5xx server errors so one
                # flaky response does not invalidate the whole comparison.
                if wait is None or getattr(error, "code", None) not in (429, 500, 502, 503, 504):
                    raise
                time.sleep(wait)
        for candidate in reply.candidates or ():
            for part in (candidate.content and candidate.content.parts) or ():
                if part.function_call:
                    call = part.function_call
                    return _Call((call.name, dict(call.args or {}), part))
        return None

    return ask


class _Call(tuple):
    """(name, arguments, part); unpacks as the first two."""

    def __iter__(self):
        return iter(tuple.__getitem__(self, slice(0, 2)))


def main_() -> int:
    import main
    from core import gemini
    from providers.schema import payload_size
    from tools.tool_list_size import declarations

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gemini-3.5-flash-lite")
    parser.add_argument("--only", type=int, default=len(REQUESTS))
    asked = parser.parse_args()
    if not gemini.api_key():
        print("No Gemini key in this profile: nothing was checked.")
        return 2
    offered = [tool for group in declarations() for tool in group]
    search = ToolSearch(offered)
    names = {tool["name"] for tool in offered}
    requests = [r for r in REQUESTS[: asked.only] if names & set(r[1])]
    client = gemini.client(timeout_ms=_TIMEOUT_MS)
    wrong_of, unanswered = {}, 0
    for label, tools, abilities, by in (
        ("full", offered, main._describe_tools(offered), None),
        ("short", search.declared, search.prompt(), search),
    ):
        prompt = main._render_prompt(
            main._load_system_prompt(),
            {
                "assistant_name": "JARVIS",
                "platform": "Windows 11",
                "capabilities": abilities,
                "limits": main._describe_limits(has_vision=True, has_mic=True),
            },
        )
        ask = _asker(client, asked.model, prompt, tools)

        def one(request, ask=ask, by=by):
            try:
                return choose(ask, request[0], by)
            except Exception as error:  # noqa: BLE001 - counted, not hidden
                return f"!{type(error).__name__}"

        started = time.monotonic()
        with ThreadPoolExecutor(4) as pool:
            chosen = list(pool.map(one, requests))
        broken = sum(name.startswith("!") for name in chosen)
        unanswered += broken
        wrong = [(r[0], r[1], n) for r, n in zip(requests, chosen) if n not in r[1]]
        wrong_of[label] = len(wrong)
        print(
            f"{label}: {len(tools)} tools, about {payload_size(tools) // 4:,} tokens: "
            f"{len(requests) - len(wrong)} of {len(requests)} right, "
            f"{broken} not answered, {time.monotonic() - started:.0f} s"
        )
        for said, right, name in wrong:
            print(f"  {said}  wanted {' or '.join(right)}, got {name or 'no tool'}")
    if unanswered:
        print("Some requests were not answered, so this decides nothing.")
        return 2
    return 0 if wrong_of["short"] <= wrong_of["full"] else 1


if __name__ == "__main__":
    sys.exit(main_())
