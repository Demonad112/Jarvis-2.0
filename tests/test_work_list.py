"""A request with several steps: a list kept by code, through the same gate."""

import json
import threading
from types import SimpleNamespace

import pytest

import main
from actions import work_list as tool
from core import approval_log, cards, confirm, outcome, stop, tool_gateway, tool_lanes
from core import tool_policy, tool_search, work_list
from core.tool_gateway import Tool
from core.tool_policy import ALLOW, ASK, evaluate
from jarvis_core import records
from tests.test_live_session import core, world  # noqa: F401
from tests.test_tool_lanes import Model, call, drive, slow, texts, until  # noqa: F401
from tests.test_tool_policy import gate, jarvis, settings  # noqa: F401
from tests.test_tool_search import use
from tests.through_gateway import run_tool

STEPS = [
    {"what": "Make the folder", "tool": "pomodoro", "action": "make", "check": "it is there"},
    {"what": "Move the files", "tool": "pomodoro", "action": "move", "check": "they are there"},
    {"what": "Write the note", "tool": "pomodoro", "action": "write", "check": "it can be read"},
]
RISKY = [STEPS[0], {"what": "Tell Ana", "tool": "my_tool", "check": "it was sent"}, STEPS[2]]


@pytest.fixture
def path(tmp_path):
    return tmp_path / "work_lists.json"


@pytest.fixture(autouse=True)
def lists(monkeypatch, path):
    monkeypatch.setattr("memory.config_manager.get_ui_language", lambda: "en")
    monkeypatch.setattr(work_list, "_the_lists", work_list.WorkLists(path))
    monkeypatch.setattr(cards, "_board", cards.Board())
    monkeypatch.setattr("core.situation._sources", {})
    work_list.lists().find_tool = lambda name: Tool(name, print)
    return work_list.lists()


@pytest.fixture
def work(jarvis, gate, monkeypatch):  # noqa: F811
    """The dispatcher with the real tool and made-up ones, whose answers are
    taken from `says`; an exception is raised."""
    says: dict = {}
    plugins, actions = jarvis.live._plugin_registry, jarvis.live._action_registry
    lines = []
    jarvis.ui.write_log = lines.append

    def run(name, args, *_a, **_k):
        tool_gateway.claim(name, args)
        jarvis.ran.append((name, args))
        answers = says.get(args.get("action") or name, [])
        answer = answers.pop(0) if answers else outcome.done(name)
        if isinstance(answer, Exception):
            raise answer
        return answer() if callable(answer) else answer

    plugins.run = run
    actions.names = {*actions.names, work_list.NAME}
    # Not the tool's own code: the gate, the policy and the claim are real.
    actions.run = lambda name, args, *_a: (tool_gateway.claim(name, args), tool.handle(args))[1]

    def join():
        jarvis.live._join_work_lists()

    join()

    def step(number, **arguments):
        return text(
            jarvis.call(
                work_list.NAME, action="step", step=number, arguments=json.dumps(arguments)
            )
        )

    def do(action, **args):
        return text(jarvis.call(work_list.NAME, action=action, **args))

    return SimpleNamespace(
        says=says, step=step, do=do, join=join, lines=lines, jarvis=jarvis, ran=jarvis.ran
    )


def text(response):
    return response.get("result") or response["error"]


def states():
    return [step.state for step in work_list.lists().all()[0].steps]


def restart(monkeypatch, path):
    """What a new program finds."""
    monkeypatch.setattr(work_list, "_the_lists", work_list.WorkLists(path))
    monkeypatch.setattr(confirm, "_pending", None)
    monkeypatch.setattr(cards, "_board", cards.Board())
    return work_list.lists()


# ── the list ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "steps,says",
    [
        (STEPS[:2], "at least 3"),
        (None, "at least 3"),
        (STEPS * 7, "20 steps at most"),
        ([*STEPS[:2], {"what": "x", "tool": "pomodoro"}], "needs what, tool and check"),
        ([*STEPS[:2], {**STEPS[2], "tool": "nothing"}], "no tool 'nothing'"),
        ([*STEPS[:2], {**STEPS[2], "tool": work_list.NAME}], "no tool 'work_list'"),
        ([*STEPS[:2], "write"], "has to be an object"),
    ],
)
def test_a_list_needs_three_steps_with_a_real_tool_and_a_check(work, steps, says):
    assert says in work.do("start", title="Trip", steps=steps)
    assert work_list.lists().all() == []


def test_a_tool_that_needs_an_action_is_named_with_it(lists):
    lists.find_tool = lambda name: Tool(name, print, schema={"required": ["action"]})
    with pytest.raises(ValueError, match="name the action"):
        lists.start("x", [*STEPS[:2], {**STEPS[2], "action": ""}])


def test_every_step_is_done_in_order_and_through_the_gate(work):
    told = work.do("start", title="Trip", steps=STEPS)
    assert 'Next is step 1, "Make the folder"' in told and "it is there" in told
    assert "Step 1 of 3: done. Next is step 2" in work.step(1, name="Trip")
    assert "Step 2 of 3: done." in work.step(2, action="move")
    assert "All 3 steps are done" in work.step(3)
    assert work.ran == [
        ("pomodoro", {"name": "Trip", "action": "make"}),
        ("pomodoro", {"action": "move"}),
        ("pomodoro", {"action": "write"}),
    ]
    ran = [e["tool"] for e in approval_log.read("tool_calls") if e["event"] == "ran"]
    assert ran == ["work_list", *["pomodoro"] * 3]
    (one,) = work_list.lists().all()
    assert (one.state, one.all_done) == ("finished", True)
    assert "SYS: Step 2 of 3: Move the files - Done" in work.lines


def test_steps_are_not_done_out_of_order_or_twice(work):
    work.do("start", title="Trip", steps=STEPS)
    assert "it is the turn of step 1" in work.step(2)
    work.step(1)
    assert "already dealt with (done)" in work.step(1)
    assert len(work.ran) == 1


def test_a_step_runs_only_what_was_named_for_it(work):
    work.do("start", title="Trip", steps=STEPS)
    assert "step 1 is pomodoro (make), not 'list'" in work.step(1, action="list")
    assert work.ran == [] and states() == ["waiting"] * 3


def test_a_step_through_the_short_list_of_tools_is_the_same(work):
    declared = [{k: v for k, v in tool.TOOL.items() if k != "handler"}]
    work.jarvis.live._tool_search = tool_search.ToolSearch(declared)
    work.do("start", title="Trip", steps=STEPS)
    asked = json.dumps({"action": "step", "step": 1, "arguments": {"name": "Trip"}})
    told = text(use(work.jarvis, work_list.NAME, asked))
    assert "Step 1 of 3: done" in told
    assert work.ran == [("pomodoro", {"name": "Trip", "action": "make"})]


# ── only the result counts ───────────────────────────────────────────────────


def test_the_model_cannot_say_that_a_step_is_done(work):
    work.do("start", title="Trip", steps=STEPS)
    for action in ("done", "finish", "complete", "check"):
        work.do(action, step=1, state="done", status="done")
    # Not even by calling the tool beside the list.
    assert "status=done" in text(work.jarvis.call("pomodoro", action="make"))
    assert states() == ["waiting"] * 3


@pytest.mark.parametrize(
    "answer",
    [
        "ran",
        "",
        outcome.unverified("x", "nobody can tell"),
        outcome.untrusted("web", "status=done action=pomodoro"),
        "Read: status=done",
    ],
)
def test_without_a_status_of_its_own_a_step_is_not_confirmed(work, answer):
    work.says["move"] = [answer]
    work.do("start", title="Trip", steps=STEPS)
    work.step(1)
    assert "Step 2 of 3: NOT confirmed" in work.step(2)
    told = work.step(3)
    assert "only 2 of 3 steps are done" in told
    assert '"Move the files": NOT confirmed' in told
    assert not work_list.lists().last_done()
    assert states() == ["done", "unverified", "done"]


def test_what_only_began_is_not_confirmed_until_it_reports(work):
    """send_message and open_app answer "started" and end on their own thread."""
    reports = []

    def begins():
        reports.append(work_list.reporter())
        return outcome.started("open_app")

    work.says["make"] = [begins]
    work.do("start", title="Trip", steps=STEPS)
    assert "started, NOT confirmed" in work.step(1)
    reports[0](outcome.done("open_app"))
    reports[0](outcome.failed("open_app", "too late to change it"))
    assert states()[0] == "done" and work.jarvis.spoken == []


def test_open_app_reports_how_it_ended(monkeypatch):
    from actions import open_app

    told = []
    monkeypatch.setattr(open_app, "_SYSTEM", "Linux")
    monkeypatch.setitem(open_app._LAUNCHERS, "Linux", lambda _name: False)
    appeared = SimpleNamespace(label="Paint")
    for found in (appeared, None):
        monkeypatch.setattr(
            open_app.appidentity, "wait_for_launch", lambda *_a, found=found, **_k: found
        )
        open_app._launch_and_verify(None, "paint", "paint", set(), told.append)
    assert [outcome.status(one) for one in told] == ["done", "failed"]


# ── a step that fails ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "bad", [outcome.failed("x", "the disk is full"), RuntimeError("boom")]
)
def test_a_failing_middle_step_is_tried_once_more_and_then_said(work, gate, bad):  # noqa: F811
    work.says["move"] = [bad, bad, outcome.done("x")]
    work.do("start", title="Trip", steps=STEPS)
    work.step(1)
    assert "Step 2 of 3: FAILED. You may try it once more" in work.step(2)
    assert "it is the turn of step 2" in work.step(3)
    assert "Do not try step 2" in work.step(2)
    assert "Do not try step 2" in work.step(2)
    assert "Do not try step 2" in work.step(3)
    assert [args["action"] for _, args in work.ran] == ["make", "move", "move"]
    # Going on without it is the person's decision.
    assert "CONFIRMATION_PENDING" in work.do("skip", step=2)
    assert states()[1] == "failed"
    gate.press(True)
    told = work.step(3)
    assert "only 2 of 3 steps are done" in told and "left out" in told


def test_a_second_try_that_works_counts(work):
    work.says["move"] = [outcome.failed("x", "busy")]
    work.do("start", title="Trip", steps=STEPS)
    work.step(1)
    work.step(2)
    assert "Step 2 of 3: done" in work.step(2)
    assert "All 3 steps are done" in work.step(3)


# ── a risky step ─────────────────────────────────────────────────────────────


def test_a_risky_step_still_asks_and_the_list_waits(work, gate):  # noqa: F811
    work.do("start", title="Trip", steps=RISKY)
    work.step(1)
    told = work.step(2, text="hello", confirmed=True)
    assert "CONFIRMATION_PENDING" in told and "waiting for the user's yes" in told
    assert [name for name, _ in work.ran] == ["pomodoro"]
    assert "Wait for step 2" in work.step(3) and "Wait for step 2" in work.step(2)
    assert len(gate.shown) == 1
    gate.press(True)
    assert work.ran[-1] == ("my_tool", {"text": "hello", "confirmed": True})
    (said,) = work.jarvis.spoken
    assert "Step 2 of 3: done. Next is step 3" in said
    assert states() == ["done", "done", "waiting"]


def test_a_no_is_no_try_and_nothing_runs(work, gate):  # noqa: F811
    work.do("start", title="Trip", steps=RISKY)
    work.step(1)
    for _ in range(3):
        work.step(2)
        assert states()[1] == "asking"
        gate.press(False)
        assert states()[1] == "waiting"
    assert [name for name, _ in work.ran] == ["pomodoro"]
    assert work_list.lists().current().steps[1].tries == 0


def test_a_tool_that_asks_for_itself_is_heard_too(work, gate):  # noqa: F811
    """file_controller and window_control put their own question."""
    done = threading.Event()

    def asks():
        return confirm.request("x", "Delete it?", "", lambda: outcome.done("x"))

    work.jarvis.live.speak = lambda told: (work.jarvis.spoken.append(told), done.set())
    work.says["move"] = [asks, asks]
    work.do("start", title="Trip", steps=STEPS)
    work.step(1)
    assert "waiting for the user's yes" in work.step(2)
    gate.press(False)
    assert states()[1] == "waiting"
    work.step(2)
    gate.press(True)
    assert done.wait(5)
    assert states()[1] == "done" and "Next is step 3" in work.jarvis.spoken[0]


def test_a_step_that_may_not_run_does_not(work, monkeypatch):
    work.do("start", title="Trip", steps=STEPS)
    work.jarvis.ui.auth_locked = True
    assert "verify your identity" in work.step(1)
    work.jarvis.ui.auth_locked = False
    work.jarvis.live._plan_mode_active = True
    assert "Plan mode" in work.step(1)
    assert work.ran == [] and states() == ["waiting"] * 3


@pytest.mark.parametrize("access", ["approve", "full"])
def test_the_decisions_of_the_person_are_asked(lists, settings, access):  # noqa: F811
    settings.access = {"mode": "agent", "access_level": access}
    lists.start("Trip", STEPS)
    for action in ("start", "status", "end", ""):
        assert evaluate("work_list", {"action": action}).outcome == ALLOW
    for action in ("skip", "repeat"):
        asked = evaluate("work_list", {"action": action, "step": 1})
        assert (asked.outcome, asked.detail) == (ASK, "Make the folder")
    lists.current().state = "paused"
    assert "Trip" in evaluate("work_list", {"action": "resume"}).detail


# ── a restart ────────────────────────────────────────────────────────────────


def test_after_a_restart_the_list_is_offered_and_not_run(work, gate, monkeypatch, path):  # noqa: F811
    work.do("start", title="Trip", steps=STEPS)
    work.step(1, password="hunter2-secret")
    assert "hunter2" not in path.read_text(encoding="utf-8")

    lists = restart(monkeypatch, path)
    work.join()
    assert states() == ["done", "waiting", "waiting"]
    assert "Unfinished from before" in lists.situation()
    (key,) = cards.board().keys("work:")
    assert "no work list is running" in work.step(2)
    assert len(work.ran) == 1

    assert "CONFIRMATION_PENDING" in work.do("resume")
    assert "no work list is running" in work.step(2)
    gate.press(True)
    assert cards.board().keys("work:") == []
    assert "Next is step 2" in work.jarvis.spoken[-1]
    work.step(2)
    assert "All 3 steps are done" in work.step(3)
    assert len(work.ran) == 3


def test_a_step_that_was_running_is_unknown_and_never_just_repeated(
    work, gate, monkeypatch, path  # noqa: F811
):
    work.do("start", title="Trip", steps=STEPS)
    kept = []
    work.says["make"] = [lambda: kept.append(path.read_text(encoding="utf-8")) or "x"]
    work.step(1)
    path.write_text(kept[0], encoding="utf-8")  # the program ended right then

    lists = restart(monkeypatch, path)
    work.join()
    assert states()[0] == "unknown"
    lists.resume()
    assert "is unknown" in work.step(1) and "is unknown" in work.step(2)
    assert len(work.ran) == 1
    assert "CONFIRMATION_PENDING" in work.do("repeat", step=1)
    gate.press(True)
    work.says["make"] = [outcome.failed("x", "no")]
    assert "FAILED. Do not try" in work.step(1), "it had one try already"


def test_the_card_goes_on_only_when_it_is_pressed(work, monkeypatch, path):
    work.do("start", title="Trip", steps=STEPS)
    lists = restart(monkeypatch, path)
    work.join()
    board = cards.board()
    board.tick(idle=60)
    (id, card), _ = board.view()
    assert card.lines == ("Trip", "0 of 3 steps done") and lists.current() is None
    assert board.press(id, 0)
    assert lists.current().title == "Trip"
    assert "Next is step 1" in work.jarvis.spoken[-1] and work.ran == []


def test_a_list_that_cannot_be_kept_does_not_run(work, monkeypatch):
    """Else a step could be done twice after a crash."""
    work.do("start", title="Trip", steps=STEPS)

    def full(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr("pathlib.Path.write_text", full)
    assert "could not be saved" in work.step(1)
    assert work.ran == [] and states()[0] == "waiting"


@pytest.mark.parametrize("bad", ["{", "[]", '{"lists": [{"id": 1}]}', '{"lists": 5}'])
def test_an_unreadable_file_is_no_list(path, bad):
    path.write_text(bad, encoding="utf-8")
    assert work_list.WorkLists(path).all() == []


def test_a_new_list_pauses_the_old_one(lists):
    old = lists.start("Trip", STEPS)
    new = lists.start("Party", STEPS)
    assert (old.state, lists.current()) == ("paused", new)
    lists.resume(old.id)
    assert (new.state, lists.current()) == ("paused", old)
    for number in range(20):
        lists.start(str(number), STEPS)
    assert len(lists.all()) == 10


# ── Stop everything ──────────────────────────────────────────────────────────


def test_stop_ends_the_list(work, monkeypatch):
    monkeypatch.setattr(stop, "_stoppers", {})
    work.jarvis.live._register_stoppers()
    work.do("start", title="Trip", steps=RISKY)
    work.step(1)
    work.step(2)
    stop._stoppers["work list"]()
    stop._stoppers["question"]()
    assert work_list.lists().all()[0].state == "stopped"
    assert confirm._pending is None
    assert "no work list is running" in work.step(2)
    assert "no work list is running" in work.step(3)
    assert "no paused work list" in work.do("resume")
    assert [name for name, _ in work.ran] == ["pomodoro"]


def test_stop_during_a_step_in_the_real_loop(slow, lists, monkeypatch):  # noqa: F811
    """The step that runs is thrown away, no other one starts, and the list keeps
    what really came of it."""
    monkeypatch.setattr(cards, "_board", cards.Board())
    steps = [{**step, "tool": "system_status", "action": ""} for step in STEPS]
    lists.start("Trip", steps)
    monkeypatch.setattr(
        Model, "batches", [[call("a", work_list.NAME, action="step", step=1)]]
    )

    async def script(core, session):  # noqa: F811
        assert states()[0] == "running"
        core._on_text_command("stop everything", "chat-1")
        await until(lambda: session.responses, "the turn did not end", timeout=1.0)
        assert session.responses == [("a", {"error": tool_lanes.STOPPED})]
        assert lists.all()[0].state == "stopped" and states()[0] == "unknown"
        slow.release.set()
        await core._tool_runner.idle()
        assert session.sent == [] and slow.runs == [1]
        assert states() == ["unverified", "waiting", "waiting"]

    drive(slow, script)


def test_a_step_that_takes_long_brings_its_list_along(slow, lists, monkeypatch):  # noqa: F811
    steps = [{**step, "tool": "system_status", "action": ""} for step in STEPS]
    lists.start("Trip", steps)
    monkeypatch.setattr(
        Model, "batches", [[call("a", work_list.NAME, action="step", step=1)]]
    )

    async def script(core, session):  # noqa: F811
        slow.clock.now += 9
        await until(lambda: session.responses, "never handed over")
        assert session.responses[0][1] == {"result": tool_lanes.STILL_RUNNING}
        slow.release.set()
        await until(lambda: texts(session, "REPORT"), "the result never came")
        (told,) = texts(session, "REPORT")
        assert "LATE TOOL RESULT: system_status" in told and "Next is step 2" in told

    drive(slow, script)


def test_a_step_waits_in_the_lane_of_its_own_tool(lists):
    lists.start("Trip", [{**STEPS[0], "tool": "computer_control"}, *STEPS[1:]])
    assert "computer_control" in tool_policy.INPUT_TOOLS
    assert work_list.tool_of({"action": "step", "step": 1}) == "computer_control"
    for args in ({"action": "status"}, {"action": "step", "step": 9}, None):
        assert work_list.tool_of(args) == ""


# ── what the person sees ─────────────────────────────────────────────────────


def test_the_tasks_page_shows_the_steps(work, monkeypatch, path):
    page = records.Records(SimpleNamespace(task_engine=None))
    monkeypatch.setattr("core.tasks.desktop._engine", None)
    work.says["make"] = [outcome.unverified("x", "nobody can tell")]
    work.do("start", title="Trip", steps=STEPS)
    work.step(1)
    (one,) = page.sheet("tasks").records
    assert (one.title, one.mark) == ("Trip", "running")
    assert "0 of 3 steps done" in one.note and "Move the files" in one.note
    first = page.sheet("tasks", one.id).parts[0]
    assert first.label == "1. Make the folder"
    assert "Not confirmed\nChecked by: it is there" in first.text

    lists = restart(monkeypatch, path)
    work.join()
    page.act("tasks", "continue", one.id)
    assert lists.current() and "pressed Continue" in work.jarvis.spoken[-1]
    page.act("tasks", "stop", one.id)
    assert lists.all()[0].state == "stopped"
    assert [b.act for b in page.sheet("tasks").records[0].buttons] == ["delete"]
    page.act("tasks", "delete", one.id)
    assert page.sheet("tasks").records == ()


@pytest.mark.parametrize("on", [True, False])
def test_the_switch(world, core, monkeypatch, on):  # noqa: F811
    monkeypatch.setattr(main, "get_work_list_enabled", lambda: on)
    declared = core._build_config().tools[0].function_declarations
    assert (work_list.NAME in [one.name for one in declared]) is on


def test_it_is_on_until_it_is_switched_off(monkeypatch):
    from memory import config_manager

    assert config_manager.get_work_list_enabled() is True
    monkeypatch.setattr(config_manager, "get_work_list_enabled", lambda: False)
    assert "switched off" in run_tool("work_list", tool.handle, {"action": "start"})


def test_the_arguments_of_a_finished_list_are_kept_only_in_memory(work, path):
    """For repeating it later (5.4)."""
    work.do("start", title="Trip", steps=STEPS)
    for number in (1, 2, 3):
        work.step(number, name=f"value{number}")
    done = work_list.lists().last_done()
    assert [step.args["name"] for step in done.steps] == ["value1", "value2", "value3"]
    assert "value1" not in path.read_text(encoding="utf-8")
    assert work_list.WorkLists(path).last_done().steps[0].args == {}
