from __future__ import annotations

from datetime import datetime

from core import instant_commands
from core.tool_gateway import Answer, Caller, DENIED, PENDING, Tool, ToolGateway


def test_media_and_volume_and_brightness_matches():
    m = instant_commands.match("Hey Jarvis, pause music!")
    assert m is not None
    assert m.tool_name == "computer_settings"
    assert m.args == {"action": "media_play_pause"}

    m = instant_commands.match("next song")
    assert m is not None and m.args == {"action": "media_next"}

    m = instant_commands.match("previous track")
    assert m is not None and m.args == {"action": "media_prev"}

    m = instant_commands.match("mute")
    assert m is not None and m.args == {"action": "mute"}

    m = instant_commands.match("unmute please")
    assert m is not None and m.args == {"action": "unmute"}

    m = instant_commands.match("Jarvis, volume 40%")
    assert m is not None
    assert m.args == {"action": "volume_set", "value": 40}
    assert instant_commands.format_ack(m) == "Volume set to 40%."

    m = instant_commands.match("set brightness to 70%")
    assert m is not None
    assert m.args == {"action": "brightness_set", "value": 70}
    assert instant_commands.format_ack(m) == "Brightness set to 70%."


def test_time_and_date_local_formatter():
    fixed = datetime(2026, 12, 31, 9, 5, 0)
    m_time = instant_commands.match("what time is it?", now=fixed)
    assert m_time is not None
    assert m_time.tool_name is None
    assert instant_commands.format_ack(m_time) == "It is 9:05 AM."

    m_date = instant_commands.match("what's the date", now=fixed)
    assert m_date is not None
    assert m_date.tool_name is None
    assert "December 31, 2026" in instant_commands.format_ack(m_date)


def test_open_app_only_on_high_confidence_installed_match():
    resolver = lambda q: "Spotify" if q == "spotify" else None

    m = instant_commands.match("open spotify", app_resolver=resolver)
    assert m is not None
    assert m.tool_name == "open_app"
    assert m.args == {"app_name": "Spotify"}

    # Unknown app or web destination falls through to LLM.
    assert instant_commands.match("open somethingrandom", app_resolver=resolver) is None
    assert instant_commands.match("open youtube", app_resolver=resolver) is None
    assert instant_commands.match("open example.com", app_resolver=resolver) is None


def test_compound_and_conversational_inputs_fall_through():
    for text in [
        "pause Spotify and explain what happened",
        "mute and then open notepad",
        "open spotify and play jazz",
        "what time is it in Tokyo",
        "set volume to 150%",
        "lock my pc after 5 minutes",
        "why is the volume so low",
    ]:
        assert instant_commands.match(text, app_resolver=lambda q: "Spotify") is None


def test_dispatch_enforces_tool_gateway_and_respects_policy():
    executed = []

    class _FakeGateway:
        def __init__(self, mode: str) -> None:
            self.mode = mode
            self.authorised: list[tuple[str, dict, Caller]] = []

        def authorise(self, name: str, args: dict, caller: Caller):
            self.authorised.append((name, args, caller))
            if self.mode == "pending":
                return Answer(PENDING, "[CONFIRMATION_PENDING] Approve lock?")
            if self.mode == "denied":
                return Answer(DENIED, "Denied by policy.")
            tool = Tool(name=name, run=lambda a: (executed.append((name, a)), "status=done")[1])
            from core.tool_gateway import Permit

            return Permit(self, tool, args, caller)

        def execute(self, permit):
            return permit.tool.run(permit.args)

    m = instant_commands.match("lock my pc")
    assert m is not None

    gw_allow = _FakeGateway("allow")
    ok, msg = instant_commands.dispatch(m, gw_allow)
    assert ok is True
    assert msg == "Locking the screen."
    assert len(gw_allow.authorised) == 1
    assert executed == [("computer_settings", {"action": "lock_screen"})]

    gw_pending = _FakeGateway("pending")
    ok, msg = instant_commands.dispatch(m, gw_pending)
    assert ok is True
    assert "[CONFIRMATION_PENDING]" in msg

    gw_denied = _FakeGateway("denied")
    ok, msg = instant_commands.dispatch(m, gw_denied)
    assert ok is False
    assert "Denied" in msg
