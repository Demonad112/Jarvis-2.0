"""The short list of tools: the others are found, and nothing gets easier to run."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from core import approval_log, confirm, outcome, secret_filter, trust
from core.tool_search import BASE, FIND, USE, ToolSearch
from tests.test_live_session import Ui, world  # noqa: F401
from tests.test_tool_policy import gate, jarvis, settings  # noqa: F401
from tools.tool_requests import REQUESTS


@pytest.fixture(scope="module")
def shipped():
    from tools.tool_list_size import declarations

    return [tool for group in declarations(True) for tool in group]


@pytest.fixture(scope="module")
def search(shipped):
    return ToolSearch(shipped)


def found(search, query):
    """The tools that an answer describes in full."""
    lines = search.find(query).splitlines()
    return [json.loads(line)["name"] for line in lines if line.startswith("{")]


# ── the list ─────────────────────────────────────────────────────────────────


def test_the_short_list_stays_small(search):
    from providers.schema import payload_size

    assert payload_size(search.declared) // 4 < 8_000


def test_everything_is_either_declared_or_named(search, shipped):
    declared = {tool["name"] for tool in search.declared}
    names = {tool["name"] for tool in shipped}
    assert BASE <= names, "a tool of the base was renamed or removed"
    text = search.prompt()
    assert all(name in text for name in names)
    assert declared - names == {FIND, USE}
    for tool in shipped:  # these must be able to let the model talk on
        if tool.get("behavior") == "NON_BLOCKING":
            assert tool["name"] in declared


def test_apps_are_named_instead_of_their_tools():
    tools = [{"name": "undo"}, {"name": "mcp_1_list_ab"}, {"name": "pomodoro"}]
    text = ToolSearch(tools).prompt({"GitHub"}, {"mcp_1_list_ab"})
    assert "mcp_1" not in text and "GitHub" in text and "pomodoro" in text


# ── finding ──────────────────────────────────────────────────────────────────

LOOKED_FOR = [(query, right) for _, right, query in REQUESTS if query]


@pytest.mark.parametrize("query,right", LOOKED_FOR)
def test_the_right_tool_is_found(search, query, right):
    assert set(right) & set(found(search, query))


def test_short_words_keep_their_meaning():
    from core.tool_search import _words

    assert _words("notes") == _words("note") != _words("not")
    assert _words("emails changing") == _words("email change")


def test_every_tool_that_is_not_declared_has_a_request(search):
    asked = {name for _, right, query in REQUESTS if query for name in right}
    declared = {tool["name"] for tool in search.declared}
    assert set(search._all) - declared - asked == set()


def test_every_name_finds_itself_first_and_unchanged(search, shipped):
    for tool in shipped:
        assert found(search, tool["name"])[0] == tool["name"]
        text = search.describe(tool["name"])
        assert secret_filter.for_model(text) == text, "hidden from the model"
        assert json.loads(text)["parameters"] == tool["parameters"]


def test_a_search_without_a_match_says_what_to_do(search):
    for nothing in ("", None, "зщшг", "the of"):
        assert found(search, nothing) == []
        assert "No tool fits" in search.find(nothing)


def test_an_answer_stays_short(search):
    for query in ("control the computer", "show me everything live on the screen"):
        assert len(search.find(query)) < 11_000


# ── calling ──────────────────────────────────────────────────────────────────


TIMER = {
    "name": "pomodoro",
    "description": "A focus timer",
    "parameters": {
        "type": "OBJECT",
        "properties": {"action": {"type": "STRING"}, "minutes": {"type": "INTEGER"}},
        "required": ["action"],
    },
}
LOOSE = [{"name": n, "description": n} for n in ("my_tool", "web_search", "undo")]


@pytest.fixture
def short(jarvis):  # noqa: F811
    jarvis.live._tool_search = ToolSearch([TIMER, *LOOSE])
    return jarvis


def use(jarvis, name, arguments="{}", **more):  # noqa: F811
    args = {"name": name, "arguments": arguments, **more}
    request = SimpleNamespace(id="1", name=USE, args=args)
    return asyncio.run(jarvis.live._execute_tool(request)).response


def log():
    return [(e["event"], e["tool"]) for e in approval_log.read("tool_calls")]


def test_a_call_runs_as_the_real_tool(short):
    assert use(short, "pomodoro", '{"action": "start"}') == {"result": "ran"}
    assert short.ran == [("pomodoro", {"action": "start"})]
    assert log() == [("ran", "pomodoro")]


def test_the_answer_belongs_to_the_call_that_was_made(short):
    call = SimpleNamespace(id="7", name=USE, args={"name": "my_tool"})
    for args in (
        {"name": "pomodoro", "arguments": '{"action": "start"}'},
        {"name": "my_tool", "arguments": "{}"},  # asks
        {"name": "nothing", "arguments": "{}"},
    ):
        call.args = args
        answer = asyncio.run(short.live._execute_tool(call))
        assert (answer.id, answer.name) == ("7", USE)
    confirm.cancel()


def test_a_question_is_asked_as_for_a_direct_call(short, gate):  # noqa: F811
    short.call("my_tool", text="hello")
    direct = confirm._pending
    confirm.cancel()
    reply = use(short, "my_tool", '{"text": "hello", "confirmed": true}')
    assert "CONFIRMATION_PENDING" in reply["result"] and short.ran == []
    asked = confirm._pending
    assert (asked.title, asked.risk) == (direct.title, direct.risk)
    assert outcome.unwrap(gate.press(True)) == "ran"
    assert short.ran[0][0] == "my_tool" and "my_tool" in short.spoken[0]


@pytest.mark.parametrize("why", ["locked", "plan", "stopped"])
def test_nothing_runs_or_is_shown_when_nothing_may(short, why):
    short.ui.auth_locked = why == "locked"
    short.live._plan_mode_active = why == "plan"
    short.live._stopped = why == "stopped"
    for name, arguments in (("pomodoro", '{"action": "a"}'), ("pomodoro", "{}")):
        reply = str(use(short, name, arguments))
        assert "focus timer" not in reply and "ran" not in reply.split()
    assert short.ran == []


def test_a_tool_that_is_allowed_in_plan_mode_stays_so(short):
    short.live._plan_mode_active = True
    assert use(short, "web_search", '{"query": "x"}') == {"result": "ran"}
    assert "focus timer" in short.call(FIND, query="focus")["result"]


@pytest.mark.parametrize(
    "arguments,says",
    [
        ("{}", "'action' is missing"),
        ('{"action": "start", "length": 5}', "no argument 'length'"),
        ('{"action": ', "one JSON object"),
        ('["start"]', "one JSON object"),
        (5, "one JSON object"),
    ],
)
def test_a_guessed_call_gets_the_declaration_and_runs_nothing(short, arguments, says):
    error = use(short, "pomodoro", arguments)["error"]
    assert says in error and '"required": ["action"]' in error
    assert short.ran == []


def test_arguments_beside_the_name_are_not_dropped_silently(short):
    assert "Nothing was done" in use(short, "pomodoro", action="start")["error"]
    assert short.ran == []


def test_an_object_is_as_good_as_its_text(short):
    assert use(short, "pomodoro", {"action": "start"}) == {"result": "ran"}


@pytest.mark.parametrize("name", [USE, FIND, "calendar_control", "", "../undo"])
def test_only_what_this_session_offers_can_be_called(short, name):
    """calendar_control exists here but was withheld from this session."""
    assert "There is no tool" in use(short, name)["error"]
    assert short.ran == []


def test_a_hidden_secret_is_not_passed_on(short):
    text = json.dumps({"action": secret_filter.MARKER})
    assert "hidden" in use(short, "pomodoro", text)["error"] or short.ran == []
    assert short.ran == []


def test_looking_for_a_tool_ends_no_trust_and_is_no_action(short, monkeypatch):
    from actions.action_history import history

    outside = []
    monkeypatch.setattr(trust, "note_outside", lambda: outside.append(1))
    short.call(FIND, query="focus")
    assert outside == [] and log() == [("ran", FIND)]
    assert "no such actions" in history({})


def test_without_the_short_list_neither_name_exists(jarvis):  # noqa: F811
    assert "Unknown tool" in jarvis.call(FIND, query="focus")["result"]
    assert "Unknown tool" in use(jarvis, "pomodoro", '{"action": "a"}')["result"]
    assert jarvis.ran == []


# ── the session ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("on", [False, True])
def test_what_a_session_is_given(world, monkeypatch, on):  # noqa: F811
    import main
    from memory import config_manager

    assert config_manager.get_tool_search_enabled() is False, "off until tried"
    monkeypatch.setattr(main, "get_plugins_subsystem_enabled", lambda: True)
    monkeypatch.setattr(main, "get_tool_search_enabled", lambda: on)
    core = main.JarvisLive(Ui())
    config = core._build_config()
    names = {tool.name for tool in config.tools[0].function_declarations}
    assert ({FIND, USE} <= names) is on
    assert ("calendar_control" in names) is not on
    assert "calendar_control" in str(config.system_instruction)
    assert "screen_process" in names


def test_a_small_model_keeps_the_way_to_the_other_tools(search):
    from providers.schema import budget

    kept = {t["name"] for t in budget(search.declared, max_tools=14, max_chars=12_000)}
    assert {FIND, USE} <= kept


# ── the check with a real model ──────────────────────────────────────────────


def test_the_check_follows_the_search_to_the_real_tool(search):
    from tools.tool_choice_check import choose

    calls = iter(
        [
            (FIND, {"query": "focus timer"}),
            (USE, {"name": "pomodoro", "arguments": '{"wrong": 1}'}),
            (USE, {"name": "pomodoro", "arguments": '{"action": "start"}'}),
        ]
    )
    seen = []

    def ask(contents):
        seen.append(len(contents))
        return next(calls)

    assert choose(ask, "Start a focus timer", search) == "pomodoro"
    assert seen == [1, 3, 5]
    assert choose(lambda _c: None, "Hello", search) == ""
    assert choose(lambda _c: ("undo", {}), "Undo", None) == "undo"


def test_the_check_talks_to_a_model_in_its_format(search):
    from google.genai import types

    from tools.tool_choice_check import _asker, choose

    asked = []

    def reply(**call):
        part = types.Part(
            function_call=types.FunctionCall(**call), thought_signature=b"kept"
        )
        content = types.Content(role="model", parts=[part])
        return types.GenerateContentResponse(
            candidates=[types.Candidate(content=content)]
        )

    replies = [
        reply(name=FIND, args={"query": "focus timer"}),
        reply(name=USE, args={"name": "pomodoro", "arguments": '{"action": "start"}'}),
    ]

    def generate_content(**request):
        asked.append(request)
        return replies[len(asked) - 1]

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    ask = _asker(client, "a-model", "prompt", search.declared)
    assert choose(ask, "Start a focus timer", search) == "pomodoro"
    said, call, answer = asked[1]["contents"]
    assert (said.role, call.role, answer.role) == ("user", "model", "user")
    assert call.parts[0].thought_signature == b"kept"
    assert "pomodoro" in answer.parts[0].function_response.response["result"]
    tools = asked[0]["config"].tools[0].function_declarations
    assert all(tool.behavior is None for tool in tools)
