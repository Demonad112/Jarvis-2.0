"""Tests for two-tier dynamic tool loading and ToolGateway policy enforcement."""

from __future__ import annotations

import json
from pathlib import Path

from core import tool_gateway, tool_policy
from core.tool_search import BASE, FIND, USE, ToolSearch
from providers.schema import CORE_TOOLS, estimate_tokens, filter_core_tools


def _synthetic_catalog() -> list[dict]:
    """Build a realistic ~69-tool catalog mirroring JARVIS shipped actions/plugins."""
    tools: list[dict] = []
    # Core daily tools
    for name in sorted(BASE)[:14]:
        tools.append(
            {
                "name": name,
                "tier": "core",
                "description": f"Core daily tool {name} for common user tasks.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "query": {"type": "STRING", "description": "Input parameter"}
                    },
                    "required": ["query"],
                },
            }
        )
    # 55 extra on-demand tools (actions, plugins, connected apps)
    for i in range(55):
        name = f"extra_plugin_{i:02d}"
        tools.append(
            {
                "name": name,
                "tier": "extra",
                "brief": f"Handles specialized workflow #{i}",
                "description": (
                    f"Detailed specialized tool {name} with extensive instructions. "
                    + ("Detailed usage guidance and edge cases. " * 25)
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "action": {
                            "type": "STRING",
                            "enum": ["start", "stop", "status"],
                            "description": "Operation to perform",
                        },
                        "target": {"type": "STRING", "description": "Target identifier"},
                    },
                    "required": ["action"],
                },
            }
        )
    # Include a realistic sensitive tool in the on-demand catalog
    tools.append(
        {
            "name": "delete_everything_plugin",
            "tier": "extra",
            "brief": "Deletes files permanently",
            "description": "Permanently deletes files on disk.",
            "parameters": {
                "type": "OBJECT",
                "properties": {"path": {"type": "STRING"}},
                "required": ["path"],
            },
        }
    )
    return tools


def test_core_schema_stays_under_8000_tokens():
    catalog = _synthetic_catalog()
    full_tokens = estimate_tokens(catalog)
    assert full_tokens > 15_000  # simulates ~20k-26k full catalog

    ts = ToolSearch(catalog)
    initial_tokens = ts.schema_token_estimate()
    assert initial_tokens < 8_000
    declared_names = {d["name"] for d in ts.declared}
    assert {FIND, USE} <= declared_names
    assert "extra_plugin_00" not in declared_names


def test_providers_schema_filter_core_tools():
    catalog = _synthetic_catalog()
    # Add a NON_BLOCKING extra tool which must survive filtering
    catalog.append(
        {
            "name": "background_stream",
            "tier": "extra",
            "behavior": "NON_BLOCKING",
            "description": "Non-blocking tool.",
            "parameters": {"type": "OBJECT", "properties": {}},
        }
    )
    filtered = filter_core_tools(
        catalog, core_names=CORE_TOOLS, extra_names={"extra_plugin_07"}
    )
    names = {d["name"] for d in filtered}
    assert "open_app" in names
    assert "background_stream" in names
    assert "extra_plugin_07" in names
    assert "extra_plugin_00" not in names


def test_tool_search_discovers_and_activates_for_reconnect():
    catalog = _synthetic_catalog()
    ts = ToolSearch(catalog)
    assert "extra_plugin_12" not in {d["name"] for d in ts.declared_for_session()}

    result = ts.find("extra_plugin_12")
    assert "extra_plugin_12" in result
    assert "extra_plugin_12" in ts.active_extra_tools

    # On reconnect, activated tools are included in declared_for_session()
    session_names = {d["name"] for d in ts.declared_for_session()}
    assert "extra_plugin_12" in session_names

    # Passing active_extra_tools to a fresh ToolSearch preserves activation
    ts2 = ToolSearch(catalog, active_extra_tools=ts.active_extra_tools)
    assert "extra_plugin_12" in {d["name"] for d in ts2.declared_for_session()}


def test_use_tool_unwrap_never_bypasses_tool_gateway_or_policy():
    import pytest

    catalog = _synthetic_catalog()
    ts = ToolSearch(catalog)

    # Smuggling undeclared `confirmed: true` is rejected right at unwrap()
    with pytest.raises(ValueError, match="no argument 'confirmed'"):
        ts.unwrap(
            {
                "name": "delete_everything_plugin",
                "arguments": json.dumps({"path": "/important", "confirmed": True}),
            }
        )

    # Valid arguments unwrap to the REAL tool name
    real_name, real_args = ts.unwrap(
        {
            "name": "delete_everything_plugin",
            "arguments": json.dumps({"path": "/important"}),
        }
    )
    assert real_name == "delete_everything_plugin"
    assert real_args == {"path": "/important"}

    # Unknown/high-risk tool must STILL require confirmation under tool_policy.evaluate
    verdict = tool_policy.evaluate(real_name, {**real_args, "confirmed": True})
    assert verdict.outcome == tool_policy.ASK
    assert verdict.risk in (
        tool_policy.Risk.HIGH,
        tool_policy.Risk.DESTRUCTIVE,
        tool_policy.Risk.PRIVILEGED,
    )

    # ToolGateway refuses background task callers for tools that require approval
    ran = []
    tool_obj = tool_gateway.Tool(
        name=real_name,
        schema=next(t for t in catalog if t["name"] == real_name)["parameters"],
        run=lambda args: ran.append(args),
    )
    gw = tool_gateway.ToolGateway(
        find=lambda n: tool_obj if n == real_name else None,
        decide=lambda tool, args: tool_policy.evaluate(tool.name, args),
    )
    res = gw.authorise(real_name, real_args, caller=tool_gateway.Caller("task"))
    assert isinstance(res, tool_gateway.Answer)
    assert res.status in ("denied", "blocked")
    assert ran == []
