"""Tests for privacy-safe local token, cost, and latency telemetry (core/telemetry.py)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from core import panels, telemetry


def test_jsonl_schema_and_cost_estimates(tmp_path: Path):
    log_file = tmp_path / "usage.jsonl"
    logger = telemetry.TelemetryLogger(path=log_file, enabled_fn=lambda: True)

    ev = logger.record(
        source="live",
        provider="gemini",
        model="models/gemini-3.1-flash-live-preview",
        input_tokens=6420,
        output_tokens=310,
        cached_tokens=4100,
        ttfa_ms=480.4,
        total_ms=1820.2,
        tool_calls=["open_app", "web_search"],
    )
    assert ev is not None
    expected_keys = {
        "ts",
        "source",
        "provider",
        "model",
        "input_tokens",
        "output_tokens",
        "cached_tokens",
        "ttfa_ms",
        "total_ms",
        "tool_calls",
        "est_cost_usd",
    }
    assert set(ev.keys()) == expected_keys
    assert ev["model"] == "gemini-3.1-flash-live-preview"
    assert ev["ttfa_ms"] == 480
    assert ev["total_ms"] == 1820
    assert ev["tool_calls"] == ["open_app", "web_search"]
    assert isinstance(ev["est_cost_usd"], float) and ev["est_cost_usd"] > 0

    # Local providers (Ollama / LM Studio) always estimate $0.00
    ev_local = logger.record(
        source="pipeline",
        provider="ollama",
        model="llama3.2:8b",
        input_tokens=1000,
        output_tokens=200,
        ttfa_ms=150,
        total_ms=600,
    )
    assert ev_local is not None and ev_local["est_cost_usd"] == 0.0

    # Unknown custom remote model -> None
    ev_unknown = logger.record(
        source="side_call",
        provider="openrouter",
        model="custom/unknown-model-v99",
        input_tokens=500,
        output_tokens=100,
    )
    assert ev_unknown is not None and ev_unknown["est_cost_usd"] is None

    lines = log_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    parsed = json.loads(lines[0])
    assert parsed["source"] == "live"


def test_zero_prompt_or_secret_leakage(tmp_path: Path):
    log_file = tmp_path / "usage.jsonl"
    logger = telemetry.TelemetryLogger(path=log_file, enabled_fn=lambda: True)

    # Tool calls containing spaces, secrets, or argument payloads must be rejected
    ev = logger.record(
        source="live",
        provider="gemini",
        model="gemini-2.5-flash",
        input_tokens=100,
        output_tokens=50,
        tool_calls=[
            "open_app",
            "send_message(text='my secret password sk-12345')",
            "API_KEY=AIzaSySecret1234567890",
        ],
    )
    assert ev is not None
    assert ev["tool_calls"] == ["open_app"]
    raw = log_file.read_text(encoding="utf-8")
    assert "secret" not in raw.lower()
    assert "password" not in raw.lower()
    assert "AIzaSy" not in raw


def test_log_rotation_and_age_pruning(tmp_path: Path):
    log_file = tmp_path / "usage.jsonl"
    # Small max_bytes to force rotation quickly
    logger = telemetry.TelemetryLogger(
        path=log_file, max_bytes=1024, max_age_days=30, enabled_fn=lambda: True
    )
    now = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
    for _ in range(15):
        logger.record(
            source="live",
            provider="gemini",
            model="gemini-live-1",
            input_tokens=2000,
            output_tokens=100,
            ttfa_ms=320,
            total_ms=900,
            tool_calls=["open_app"],
            ts=now,
        )
    rotated = log_file.with_name("usage.jsonl.1")
    assert rotated.exists()
    assert log_file.exists()

    # Add an old 45-day entry and verify prune_old_entries removes it
    old_ts = now - timedelta(days=45)
    logger.record(
        source="side_call",
        provider="gemini",
        model="gemini-2.5-flash-lite",
        input_tokens=100,
        output_tokens=20,
        ts=old_ts,
    )
    removed = logger.prune_old_entries(now=now)
    assert removed >= 1

    # Clear removes active and rotated files
    cleared = logger.clear()
    assert cleared >= 2
    assert not log_file.exists()
    assert not rotated.exists()


def test_disabled_telemetry_writes_nothing(tmp_path: Path):
    log_file = tmp_path / "usage.jsonl"
    logger = telemetry.TelemetryLogger(path=log_file, enabled_fn=lambda: False)
    assert (
        logger.record(
            source="live",
            provider="gemini",
            model="gemini-live-1",
            input_tokens=500,
            output_tokens=50,
        )
        is None
    )
    assert not log_file.exists()


def test_usage_panel_data_renders_without_qt(tmp_path: Path, monkeypatch):
    log_file = tmp_path / "usage.jsonl"
    logger = telemetry.TelemetryLogger(path=log_file, enabled_fn=lambda: True)
    now = datetime.now(timezone.utc)
    logger.record(
        source="live",
        provider="gemini",
        model="gemini-3.1-flash-live-preview",
        input_tokens=5000,
        output_tokens=250,
        cached_tokens=3000,
        ttfa_ms=420,
        total_ms=1400,
        tool_calls=["open_app", "web_search"],
        ts=now,
    )
    monkeypatch.setattr(telemetry, "TELEMETRY", logger)
    telemetry.set_active_session_info(
        model="gemini-3.1-flash-live-preview",
        provider="gemini",
        schema_tokens=6200,
    )

    panel = panels.usage_panel(days=7)
    assert isinstance(panel, panels.Panel)
    assert panel.key == "usage"
    assert panel.source == "logs/usage.jsonl"
    row_texts = {r.label: r.text for r in panel.rows}
    assert any("5,250" in v for v in row_texts.values())
    assert any("420 ms" in v for v in row_texts.values())
    assert any("open_app" in v for v in row_texts.values())

    # Verify panels.show_usage sends panel to a mock Rust-style player
    shown = []
    player = SimpleNamespace(
        show_panel=lambda p: (shown.append(p), True)[1],
        hide_panel=lambda k: True,
    )
    assert panels.show_usage(player, every=None) is True
    assert len(shown) == 1 and shown[0].key == "usage"
    panels.closed("usage")
