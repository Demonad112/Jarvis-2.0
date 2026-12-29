"""Faults found by the review of the tool-approval code."""

from __future__ import annotations

import ast
import threading
from pathlib import Path

import pytest

from core import confirm, tool_policy, trust
from core.confirm import Risk
from core.tool_gateway import BLOCKED, INVALID, PENDING, Tool, ToolGateway, claim
from core.tool_policy import ALLOW, ASK, Decision
from tests.test_approval_policy import CHAT, gate, phone  # noqa: F401
from tests.test_tool_gateway import ME, question, world  # noqa: F401
from tests.test_tool_policy import settings  # noqa: F401


def test_a_game_update_that_shuts_down_says_so_when_the_setting_does(monkeypatch):
    from plugins import game_updater

    monkeypatch.setattr(game_updater, "_setting_bool", lambda *_a: True)
    decision = tool_policy.evaluate("game_updater", {"action": "update"})
    assert decision.outcome == ASK and decision.risk == Risk.PRIVILEGED
    off = tool_policy.evaluate(
        "game_updater", {"action": "update", "shutdown_when_done": False}
    )
    assert off.risk == Risk.MEDIUM


def test_an_inner_question_reports_to_whoever_waits_for_the_outer_call(gate):
    told, done = [], threading.Event()

    def inner(args):
        claim("inner", args)
        return "answer"

    asking = ToolGateway(
        lambda name: Tool(name, inner),
        lambda _t, _a: question(Risk.HIGH),
    )

    def outer(args):
        claim("outer", args)
        return asking.call("inner", {}, ME)

    gateway = ToolGateway(
        lambda name: Tool(name, outer), lambda _t, _a: Decision(ALLOW)
    )
    permit = gateway.authorise(
        "outer", {}, ME, approved=lambda r: (told.append(r), done.set())
    )
    gateway.execute(permit)
    assert confirm.approve(confirm._pending.id, gate.window).ok
    assert done.wait(5) and told == ["answer"]


def test_a_question_that_cannot_be_shown_is_not_reported_as_waiting(world, gate):
    world.decision = question(Risk.HIGH)
    assert world.gateway.authorise("t", {}, ME).status == PENDING
    assert world.gateway.authorise("t", {"n": 2}, ME).status == BLOCKED


def test_a_cancelled_approved_call_is_reported(world, gate):
    told = []
    world.decision = question(Risk.HIGH)
    world.gateway.authorise("t", {}, ME, approved=told.append)
    world.blocked = "JARVIS is locked."
    confirm._pending.run()
    assert told == ["Action cancelled: JARVIS is locked."]


def test_a_failed_approved_call_is_reported(world, gate):
    def broken(args):
        claim("t", args)
        raise OSError("disk")

    told = []
    world.tools["t"] = Tool("t", broken)
    world.decision = question(Risk.HIGH)
    world.gateway.authorise("t", {}, ME, approved=told.append)
    with pytest.raises(OSError):
        confirm._pending.run()
    assert told == ["Tool 't' failed: disk"]


def test_another_chat_cannot_use_up_the_tries(world, gate):
    world.decision = question(Risk.LOW)
    session = f"telegram:{CHAT}"
    from core.tool_gateway import Caller

    world.gateway.authorise("t", {}, Caller("telegram", session))
    other = confirm.RemoteApprover(f"telegram:{CHAT}9")
    for _ in range(confirm.MAX_REMOTE_MISSES):
        confirm.approve("wrong", other)
    assert confirm.approve(confirm._pending.id, confirm.RemoteApprover(session)).ok


def test_deeply_nested_json_is_refused(world):
    world.tools["t"] = Tool(
        "t",
        world.tools["t"].run,
        schema={"type": "OBJECT", "properties": {"o": {"type": "OBJECT"}}},
    )
    assert world.gateway.authorise("t", {"o": "[" * 100_000}, ME).status == INVALID


def test_a_phone_dashboard_command_pauses_what_was_allowed():
    source = Path("main.py").read_text(encoding="utf-8")
    relay = source.split("async def _process_dashboard_commands", 1)[1]
    relay = relay.split("async def _watch_auto_provider", 1)[0]
    assert relay.index("trust.note_outside()") < relay.index("send_client_content")
    assert trust  # the pause itself is tested with core/trust


# Tools that ask for themselves are allowed as a whole, so a new action of one
# of them needs a person to decide whether it asks.
REVIEWED = {
    "gmail_control": "check draft mark_read read search send",
    "code_helper": "auto build edit explain optimize run screen_debug write",
    "printer_control": (
        "camera_off camera_on cooldown fan_off fan_on home light_off light_on "
        "monitor_off monitor_on pause resume set_bed_temp set_nozzle_temp "
        "set_speed status stop"
    ),
    "whatsapp_call": "end end_call hang_up hangup",
    "whatsapp_guard": (
        "accept accept_message accept_speak answer answer_message answer_speak "
        "debug decline decline_message disable off probe reject status stop test"
    ),
}


@pytest.mark.parametrize("name", sorted(REVIEWED))
def test_self_asking_tools_have_no_unreviewed_action(name):
    tree = ast.parse(Path(f"plugins/{name}.py").read_text(encoding="utf-8"))
    found = {
        value.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Compare)
        and isinstance(node.left, ast.Name)
        and node.left.id == "action"
        for side in node.comparators
        for value in ast.walk(side)
        if isinstance(value, ast.Constant) and isinstance(value.value, str)
    }
    assert found == set(REVIEWED[name].split())
