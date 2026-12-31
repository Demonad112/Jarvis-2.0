"""Tests for pure prompt builder helpers extracted from main.py."""

from core.prompt_builder import describe_limits, describe_tools, render_prompt


def test_render_prompt_replaces_known_tokens_and_preserves_json_braces():
    tpl = 'Hi {assistant_name} on {platform}: pass {"action": "list"}.'
    out = render_prompt(tpl, {"assistant_name": "JARVIS", "platform": "Windows 11"})
    assert out == 'Hi JARVIS on Windows 11: pass {"action": "list"}.'


def test_describe_tools_deduplicates_preserving_order():
    decls = [{"name": "open_app"}, {"name": "web_search"}, {"name": "open_app"}]
    assert describe_tools(decls) == "open_app, web_search"


def test_describe_limits_reflects_capabilities():
    text = describe_limits(has_vision=False, has_mic=True, extra=["Wayland blocks input"])
    assert "No live vision" in text
    assert "Wayland blocks input" in text
    assert "No microphone" not in text
