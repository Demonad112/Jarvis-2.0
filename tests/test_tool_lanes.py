"""A running tool does not stop the conversation (core/tool_lanes).

The real main loop, a scripted model that calls tools only synchronously (it
says nothing until the answer to its call is there) and a clock the test moves.
"""

import asyncio
import threading
from types import SimpleNamespace

import pytest

import main
from core import live_session, tool_lanes
from core.tool_gateway import Caller, Tool, ToolGateway
from core.tool_policy import Decision
from tests import test_live_session as base
from tests.test_live_session import core, world  # noqa: F401


class Clock:
    now = 1000.0

    def monotonic(self):
        return self.now


def message(*, calls=(), said="", out="", complete=False):
    content = SimpleNamespace(
        output_transcription=SimpleNamespace(text=out) if out else None,
        input_transcription=SimpleNamespace(text=said) if said else None,
        turn_complete=complete,
    )
    return SimpleNamespace(
        session_resumption_update=None,
        data=None,
        server_content=content if said or out or complete else None,
        tool_call=SimpleNamespace(function_calls=list(calls)) if calls else None,
    )


def call(id, name="system_status", **args):
    return SimpleNamespace(id=id, name=name, args=args)


class Model(base.Session):
    """Answers what it is sent, unless it waits for the answer to a call."""

    batches: list = []  # what it calls in the first session

    def __init__(self, world, serve):
        super().__init__(world, serve)
        self.inbox = asyncio.Queue()
        self.responses, self.order, self.waiting = [], [], set()
        if not world.sessions:
            for batch in self.batches:
                self.say(message(calls=batch))
                self.waiting.update(c.id for c in batch)

    def say(self, response):
        self.inbox.put_nowait(response)

    async def send_client_content(self, *, turns, turn_complete):
        await super().send_client_content(turns=turns, turn_complete=turn_complete)
        text = self.sent[-1]
        self.order.append(("text", text))
        if not self.waiting:
            self.say(message(out=f"answer to {text[:40]}", complete=True))

    async def send_tool_response(self, *, function_responses):
        for response in function_responses:
            self.responses.append((response.id, response.response))
            self.order.append(("response", response.id))
            self.waiting.discard(response.id)
        self.say(message(complete=True))

    async def receive(self):
        while True:
            yield await self.inbox.get()


@pytest.fixture
def slow(world, core, monkeypatch):  # noqa: F811
    """A system_status that runs until the test lets it end."""
    clock = Clock()
    monkeypatch.setattr(live_session, "time", clock)
    monkeypatch.setattr(tool_lanes, "time", clock)
    monkeypatch.setattr(base, "Session", Model)
    monkeypatch.setattr(Model, "batches", [[call("a")]])
    started, release, runs = threading.Event(), threading.Event(), []

    def status():
        runs.append(1)
        started.set()
        release.wait(10)
        return "REPORT"

    monkeypatch.setattr(main, "get_system_status", status)
    return SimpleNamespace(
        core=core,
        world=world,
        clock=clock,
        started=started,
        release=release,
        runs=runs,
    )


async def until(condition, what="", timeout=5.0):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not condition():
        assert loop.time() < deadline, what or "the condition never held"
        await asyncio.sleep(0.01)


def drive(slow, script):
    async def go():
        core = slow.core
        task = asyncio.create_task(core.run())
        try:
            await until(lambda: slow.started.is_set(), "the tool never started")
            await script(core, slow.world.sessions[0])
        finally:
            slow.release.set()
            core.request_shutdown()
            await asyncio.wait_for(task, 10)

    asyncio.run(go())


def texts(session, part):
    return [text for text in session.sent if part in text]


def test_a_message_during_a_40_s_tool_is_answered_and_nothing_reconnects(slow):
    async def script(core, session):
        slow.clock.now += 5
        core._on_text_command("hello", "chat-1")
        await asyncio.sleep(0.3)
        slow.clock.now += 35
        await asyncio.sleep(0.3)
        assert len(slow.world.connects) == 1, core.ui.logged()
        await until(lambda: "answer to hello" in str(core.ui.calls), "not answered")
        slow.release.set()
        await until(lambda: texts(session, "REPORT"), "the result never came")
        await asyncio.sleep(0.3)
        assert len(texts(session, "REPORT")) == 1
        assert [i for i, _ in session.responses] == ["a"]
        (typed,) = [t for t in session.order if str(t[1]).startswith("hello\n")]
        assert session.order.index(("response", "a")) < session.order.index(typed)
        assert len(slow.world.connects) == 1

    drive(slow, script)


def test_stop_everything_ends_the_turn_and_the_late_result_is_dropped(slow):
    async def script(core, session):
        began = asyncio.get_running_loop().time()
        core._on_text_command("stop everything", "chat-1")
        await until(lambda: session.responses, "the turn did not end", timeout=1.0)
        assert asyncio.get_running_loop().time() - began < 1.0
        assert session.responses == [("a", {"error": tool_lanes.STOPPED})]
        slow.release.set()
        await core._tool_runner.idle()
        await asyncio.sleep(0.2)
        assert session.sent == []  # not spoken
        assert len(session.responses) == 1
        assert "[TOOL RESULT DROPPED] system_status" in core.ui.logged()

    drive(slow, script)


def test_locking_withholds_the_result(slow):
    async def script(core, session):
        core.ui.auth_locked = True
        core._on_auth_lock()
        await until(lambda: session.responses, "the call was not answered")
        assert session.responses == [("a", {"error": tool_lanes.LOCKED})]
        slow.release.set()
        await core._tool_runner.idle()
        core.ui.auth_locked = False
        await asyncio.sleep(0.2)
        assert not texts(session, "REPORT") and "REPORT" not in str(session.responses)

    drive(slow, script)


def test_a_reconnect_during_a_tool_hands_the_result_to_the_new_session_once(slow):
    async def script(core, session):
        core._live.request_reconnect(reason="audio device")
        await until(lambda: len(slow.world.sessions) == 2 and core.session)
        slow.release.set()
        new = slow.world.sessions[1]
        await until(lambda: texts(new, "REPORT"), "the result never came")
        await asyncio.sleep(0.3)
        assert len(texts(new, "REPORT")) == 1
        assert session.responses == new.responses == []  # no id of the old one

    drive(slow, script)


def test_a_call_is_answered_as_running_after_8_s(slow):
    async def script(core, session):
        await asyncio.sleep(0.3)
        assert session.responses == []
        slow.clock.now += tool_lanes.HAND_OVER_AFTER
        await until(lambda: session.responses)
        assert session.responses == [("a", {"result": tool_lanes.STILL_RUNNING})]
        slow.release.set()
        await until(lambda: texts(session, "REPORT"))
        assert len(session.responses) == 1

    drive(slow, script)


def test_speech_hands_over_only_after_the_request_had_time_to_arrive(slow):
    async def script(core, session):
        session.say(message(said="the request itself"))
        await asyncio.sleep(0.3)
        assert session.responses == []
        slow.clock.now += tool_lanes.SPEECH_GRACE
        session.say(message(said="and something new"))
        await until(lambda: session.responses)
        assert session.responses[0][1] == {"result": tool_lanes.STILL_RUNNING}

    drive(slow, script)


def test_a_call_the_server_withdraws_gets_no_response(slow):
    async def script(core, session):
        gone = message(complete=True)
        gone.tool_call_cancellation = SimpleNamespace(ids=["a"])
        session.say(gone)
        await until(lambda: not core._tool_runner.unanswered())
        slow.release.set()
        await until(lambda: texts(session, "REPORT"))
        assert session.responses == []

    drive(slow, script)


# ── several calls ────────────────────────────────────────────────────────────


@pytest.fixture
def tools(slow, monkeypatch):
    """Tools that each run until the test lets them end."""
    core, ran = slow.core, []
    gates = {}

    def run(name, args):
        key = args["key"]
        ran.append(key)
        if key == "a":
            slow.started.set()
        gate = gates.setdefault(key, threading.Event())
        assert gate.wait(10)
        if args.get("fail"):
            raise RuntimeError("broken pipe")
        return f"result of {key}"

    core._tools = ToolGateway(
        lambda name: Tool(name, lambda args: run(name, args)),
        lambda _tool, _args: Decision("allow"),
        blocked=core._tool_blocked,
    )
    slow.ran = ran
    slow.let = lambda key: gates.setdefault(key, threading.Event()).set()

    def batch(*calls):
        monkeypatch.setattr(
            Model,
            "batches",
            [[call(k, name, key=k, **more) for k, name, more in calls]],
        )

    slow.batch = batch
    yield slow
    for gate in gates.values():
        gate.set()


def test_two_calls_in_one_turn_run_in_order_and_are_answered_together(tools):
    tools.batch(("a", "weather_report", {}), ("b", "web_search", {}))

    async def script(core, session):
        await asyncio.sleep(0.2)
        assert tools.ran == ["a"]
        tools.let("b")
        tools.let("a")
        await until(lambda: len(session.responses) == 2)
        assert tools.ran == ["a", "b"]
        assert [r["result"] for _, r in session.responses] == [
            "result of a",
            "result of b",
        ]

    drive(tools, script)


def test_a_slow_call_does_not_hold_up_the_next_for_ever(tools):
    tools.batch(("a", "weather_report", {}), ("b", "web_search", {}))

    async def script(core, session):
        tools.clock.now += tool_lanes.HAND_OVER_AFTER
        await until(lambda: "b" in tools.ran, "b waits for a")
        assert [i for i, _ in session.responses] == ["a", "b"]
        tools.let("b")
        await until(lambda: texts(session, "result of b"))
        tools.let("a")
        await until(lambda: texts(session, "result of a"))
        assert len(session.responses) == 2

    drive(tools, script)


def test_mouse_and_keyboard_calls_never_run_two_at_once(tools):
    tools.batch(("a", "computer_control", {}), ("b", "open_app", {}))

    async def script(core, session):
        tools.clock.now += tool_lanes.HAND_OVER_AFTER
        await until(lambda: len(session.responses) == 2)
        await asyncio.sleep(0.3)
        assert tools.ran == ["a"]
        tools.let("a")
        await until(lambda: "b" in tools.ran)
        tools.let("b")
        await until(lambda: texts(session, "result of b"))

    drive(tools, script)


def test_a_call_that_still_waits_does_not_start_after_stop(tools):
    tools.batch(("a", "computer_control", {}), ("b", "computer_control", {}))

    async def script(core, session):
        core.stop_everything()
        # The next request must not let the stopped calls go on.
        core._stopped = False
        await until(lambda: len(session.responses) == 2)
        tools.let("a")
        await core._tool_runner.idle()
        assert tools.ran == ["a"] and session.sent == []

    drive(tools, script)


def test_a_late_failure_is_told_once(tools):
    tools.batch(("a", "weather_report", {"fail": True}))

    async def script(core, session):
        tools.clock.now += tool_lanes.HAND_OVER_AFTER
        await until(lambda: session.responses)
        tools.let("a")
        await core._tool_runner.idle()
        assert len(texts(session, "broken pipe")) == 1

    drive(tools, script)


def test_a_bug_beside_the_loop_is_answered_and_said(tools, monkeypatch):
    tools.batch(("a", "weather_report", {}))

    async def broken(_fc):
        tools.started.set()
        raise KeyError("bug")

    monkeypatch.setattr(tools.core, "_execute_tool", broken)

    async def script(core, session):
        await until(lambda: session.responses)
        assert "failed" in session.responses[0][1]["error"]
        assert "ERR: weather_report — KeyError" in core.ui.logged()

    drive(tools, script)


def test_an_approved_call_waits_for_the_mouse(monkeypatch):
    entered, leave, order = threading.Event(), threading.Event(), []

    def run(args):
        order.append(args["n"])
        entered.set()
        leave.wait(5)

    gateway = ToolGateway(
        lambda name: Tool(name, run), lambda _t, _a: Decision("allow")
    )
    calls = [
        threading.Thread(
            target=gateway.call,
            args=("computer_control", {"n": n}, Caller("conversation")),
        )
        for n in (1, 2)
    ]
    calls[0].start()
    assert entered.wait(5)
    calls[1].start()
    calls[1].join(0.3)
    assert order == [1]
    leave.set()
    for thread in calls:
        thread.join(5)
    assert order == [1, 2]
