"""Tests for PR 4: Optional encrypted Windows Companion Bridge (`core/mobile_bridge.py`)."""

from __future__ import annotations

import asyncio
import json
import ssl
from pathlib import Path

import pytest
import websockets

from core import confirm, trust
from core import mobile_bridge
from core.mobile_bridge import (
    BridgeConfig,
    MOBILE_BRIDGE_CHANNEL,
    MobileBridgeServer,
    dispatch_bridge_message,
    ensure_tls_certificate,
    generate_pairing_token,
)
from core.tool_gateway import CHANNELS, Caller, Tool, ToolGateway
from core.tool_policy import ALLOW, ASK, DENY, Decision
from memory import config_manager


def _make_gateway(executed: list[tuple[str, dict]]):
    tools = {
        "system_status": Tool(
            name="system_status",
            run=lambda args: (executed.append(("system_status", args)), "CPU 12%, RAM 41%")[1],
        ),
        "open_app": Tool(
            name="open_app",
            run=lambda args: (executed.append(("open_app", args)), f"Opened {args.get('app')}")[1],
        ),
        "shutdown_jarvis": Tool(
            name="shutdown_jarvis",
            run=lambda args: (executed.append(("shutdown_jarvis", args)), "Shutting down")[1],
        ),
    }

    def decide(tool: Tool, args: dict) -> Decision:
        if tool.name == "system_status":
            return Decision(ALLOW, "read-only")
        if tool.name == "open_app":
            return Decision(
                ASK,
                "Confirm open_app",
                title="Open app?",
                detail=f"Open {args.get('app', '')}",
                risk=1,
                action="open_app",
                trust="open_app",
            )
        return Decision(DENY, "Shutdown is blocked from mobile bridge.")

    return ToolGateway(tools.get, decide)


def test_mobile_bridge_channel_registered_and_never_bypasses_trust(monkeypatch):
    assert MOBILE_BRIDGE_CHANNEL in CHANNELS
    assert CHANNELS[MOBILE_BRIDGE_CHANNEL] is True

    executed: list[tuple[str, dict]] = []
    gw = _make_gateway(executed)

    # Even if session trust is active, mobile_bridge must NEVER auto-trust ASK tools.
    monkeypatch.setattr(trust, "active", lambda *_a, **_kw: True)
    asked: list[str] = []
    monkeypatch.setattr(
        confirm,
        "request",
        lambda **kw: (asked.append(kw["action"]), "[CONFIRMATION_PENDING] desktop approval required")[1],
    )

    reply = dispatch_bridge_message(
        gw,
        {"id": "req-1", "type": "tool_call", "name": "open_app", "args": {"app": "Notepad"}},
        device_id="pixel9",
    )
    assert reply["status"] == "pending"
    assert asked == ["open_app"]
    assert executed == []


def test_dispatch_enforces_allow_deny_unknown_and_ping():
    executed: list[tuple[str, dict]] = []
    gw = _make_gateway(executed)

    pong = dispatch_bridge_message(gw, {"id": "p1", "type": "ping"})
    assert pong == {"id": "p1", "type": "pong", "desktop_online": True}

    ok = dispatch_bridge_message(
        gw, {"id": "r1", "type": "tool_call", "name": "system_status", "args": {}}
    )
    assert ok["status"] == "ok"
    assert "CPU 12%" in ok["outcome"]
    assert executed == [("system_status", {})]

    denied = dispatch_bridge_message(
        gw, {"id": "r2", "type": "tool_call", "name": "shutdown_jarvis", "args": {}}
    )
    assert denied["status"] == "denied"
    assert len(executed) == 1

    unknown = dispatch_bridge_message(
        gw, {"id": "r3", "type": "tool_call", "name": "no_such_tool", "args": {}}
    )
    assert unknown["status"] == "unknown"


def test_encrypted_wss_bridge_authenticates_and_rejects_bad_tokens(tmp_path: Path):
    executed: list[tuple[str, dict]] = []
    gw = _make_gateway(executed)
    token = generate_pairing_token()

    async def scenario() -> None:
        cfg = BridgeConfig(
            enabled=True,
            host="127.0.0.1",
            port=0,
            token=token,
            tls=True,
            cert_dir=tmp_path / "certs",
        )
        server = MobileBridgeServer(gw, cfg, list_tools=lambda: ["system_status", "open_app"])
        port = await server.start()
        try:
            cert_path, _ = ensure_tls_certificate(tmp_path / "certs")
            client_ssl = ssl.create_default_context(cafile=str(cert_path))

            # 1. Wrong token must be rejected with HTTP 401
            with pytest.raises(Exception):
                async with websockets.connect(
                    f"wss://127.0.0.1:{port}",
                    ssl=client_ssl,
                    additional_headers={"Authorization": "Bearer wrong-token-value"},
                ):
                    pass

            # 2. Valid token connects over TLS and routes tool_call through ToolGateway
            async with websockets.connect(
                f"wss://127.0.0.1:{port}",
                ssl=client_ssl,
                additional_headers={
                    "Authorization": f"Bearer {token}",
                    "X-Jarvis-Device": "pixel9",
                },
            ) as ws:
                await ws.send(json.dumps({"id": "1", "type": "ping"}))
                pong = json.loads(await ws.recv())
                assert pong["type"] == "pong"
                assert pong["desktop_online"] is True

                await ws.send(
                    json.dumps(
                        {"id": "2", "type": "tool_call", "name": "system_status", "args": {}}
                    )
                )
                res = json.loads(await ws.recv())
                assert res["id"] == "2"
                assert res["status"] == "ok"
                assert "CPU 12%" in res["outcome"]
        finally:
            await server.stop()

    asyncio.run(scenario())
    assert executed == [("system_status", {})]


def test_bridge_refuses_plaintext_on_non_loopback_host(tmp_path: Path):
    gw = _make_gateway([])
    cfg = BridgeConfig(
        enabled=True,
        host="0.0.0.0",
        port=0,
        token=generate_pairing_token(),
        tls=False,
        cert_dir=tmp_path,
    )
    server = MobileBridgeServer(gw, cfg)
    with pytest.raises(ValueError, match="loopback"):
        asyncio.run(server.start())


def test_mobile_bridge_config_defaults_and_persistence(tmp_path: Path, monkeypatch):
    cfg_file = tmp_path / "api_keys.json"
    monkeypatch.setattr(config_manager, "CONFIG_FILE", cfg_file)
    monkeypatch.setattr(config_manager, "CONFIG_DIR", tmp_path)

    default = mobile_bridge.get_mobile_bridge_config()
    assert default["enabled"] is False
    assert default["host"] == "127.0.0.1"
    assert default["port"] == 8765
    assert default["tls"] is True
    assert default["token"] == ""

    token = mobile_bridge.rotate_mobile_bridge_token()
    assert len(token) >= 32
    saved = mobile_bridge.save_mobile_bridge_config(enabled=True, host="127.0.0.1", port=9443, tls=True)
    assert saved["enabled"] is True
    assert saved["port"] == 9443

    reloaded = mobile_bridge.get_mobile_bridge_config()
    assert reloaded["enabled"] is True
    assert reloaded["port"] == 9443
    assert reloaded["token"] == token

    with pytest.raises(ValueError):
        mobile_bridge.save_mobile_bridge_config(port=80)
