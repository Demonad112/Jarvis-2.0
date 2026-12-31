"""Privacy-safe local token, cost, and latency telemetry (`logs/usage.jsonl`).

PRIVACY CONTRACT
    Records ONLY structured operational metrics: timestamp, source, provider,
    model, token counts, latency timings (ms), tool names, and estimated cost.
    NEVER records prompts, transcripts, responses, memory content, user IDs,
    secrets, or tool argument values.

ROTATION
    Automatically rotates `logs/usage.jsonl` when it exceeds MAX_BYTES (5 MB)
    and prunes rotated files / entries older than MAX_AGE_DAYS (30 days).

Recording never raises and never blocks normal assistant turns on I/O errors.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from core.runtime_paths import PATHS

MAX_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_AGE_DAYS = 30
MAX_ROTATED_FILES = 3

VALID_SOURCES = frozenset({"live", "pipeline", "side_call"})

LOCAL_PROVIDERS = frozenset(
    {"ollama", "lmstudio", "lm_studio", "llamacpp", "llama.cpp", "vllm", "local"}
)

# Static estimated USD per 1M tokens: (input_per_m, output_per_m, cached_input_per_m).
# Marked as estimates; local providers always resolve to 0.0; unknown models to None.
PRICING_USD_PER_1M: dict[str, tuple[float, float, float]] = {
    # Gemini Live & text ladders
    "gemini-live-1": (0.75, 4.50, 0.19),
    "gemini-3.1-flash-live-preview": (0.75, 4.50, 0.19),
    "gemini-2.5-flash-native-audio-preview-12-2025": (0.50, 2.00, 0.125),
    "gemini-3.8-flash": (0.75, 3.75, 0.19),
    "gemini-3.6-flash": (0.75, 3.75, 0.19),
    "gemini-3.5-flash-lite": (0.30, 2.50, 0.075),
    "gemini-3.1-flash-lite": (0.25, 1.50, 0.0625),
    "gemini-2.5-flash-lite": (0.10, 0.40, 0.025),
    "gemini-2.5-flash": (0.30, 2.50, 0.075),
    "gemini-2.5-pro": (1.25, 10.00, 0.3125),
    "gemini-4-carbon": (4.00, 20.00, 1.00),
    "gemini-4-neon": (3.00, 15.00, 0.75),
    "gemini-4-hydrogen": (1.50, 7.50, 0.375),
    # Common external providers
    "gpt-4o": (2.50, 10.00, 1.25),
    "gpt-4o-mini": (0.15, 0.60, 0.075),
    "gpt-4.1": (2.00, 8.00, 0.50),
    "gpt-4.1-mini": (0.40, 1.60, 0.10),
    "claude-3-5-sonnet": (3.00, 15.00, 0.30),
    "claude-3-7-sonnet": (3.00, 15.00, 0.30),
    "claude-sonnet-4": (3.00, 15.00, 0.30),
    "deepseek-chat": (0.27, 1.10, 0.07),
}

_SAFE_IDENT_RE = re.compile(r"^[A-Za-z0-9_.:/-]{1,80}$")
_TOOL_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")

_ACTIVE_LOCK = threading.Lock()
_ACTIVE_SESSION: dict[str, Any] = {
    "model": "",
    "provider": "",
    "schema_tokens": None,
}


def _telemetry_enabled() -> bool:
    try:
        from memory.config_manager import get_telemetry_enabled

        return bool(get_telemetry_enabled())
    except Exception:
        return True


def _clean_ident(value: Any, fallback: str = "unknown") -> str:
    text = str(value or "").strip()
    if not text:
        return fallback
    text = text.removeprefix("models/")
    if _SAFE_IDENT_RE.fullmatch(text):
        return text
    cleaned = re.sub(r"[^A-Za-z0-9_.:/-]+", "_", text)[:80].strip("_")
    return cleaned or fallback


def _clean_tool_names(tool_calls: Iterable[Any] | None) -> list[str]:
    if not tool_calls:
        return []
    out: list[str] = []
    for item in tool_calls:
        name = str(item or "").strip()
        if name and _TOOL_NAME_RE.fullmatch(name):
            out.append(name)
    return out[:32]


def _nonneg_int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _opt_nonneg_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return max(0, int(round(float(value))))
    except (TypeError, ValueError):
        return None


def extract_usage_tokens(usage_metadata: Any) -> tuple[int, int, int]:
    """Extract (input_tokens, output_tokens, cached_tokens) from Gemini or OpenAI
    usage objects/dicts without touching any text fields."""
    if usage_metadata is None:
        return 0, 0, 0
    if isinstance(usage_metadata, dict):
        get = usage_metadata.get
    else:
        get = lambda k, d=None: getattr(usage_metadata, k, d)

    inp = _nonneg_int(
        get("prompt_token_count")
        or get("input_tokens")
        or get("prompt_tokens")
        or 0
    )
    out = _nonneg_int(
        get("response_token_count")
        or get("candidates_token_count")
        or get("output_tokens")
        or get("completion_tokens")
        or 0
    )
    cached = _nonneg_int(
        get("cached_content_token_count")
        or get("cached_tokens")
        or 0
    )
    return inp, out, cached


def estimate_cost_usd(
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int = 0,
) -> float | None:
    """Return estimated USD cost, 0.0 for local providers, or None if unknown."""
    prov = (provider or "").strip().lower()
    if prov in LOCAL_PROVIDERS:
        return 0.0
    norm = (model or "").strip().removeprefix("models/").lower()
    # Strip vendor prefix like "google/gemini-2.5-flash" or "openai/gpt-4o-mini"
    if "/" in norm:
        norm = norm.rsplit("/", 1)[-1]
    rates = PRICING_USD_PER_1M.get(norm)
    if rates is None:
        # Prefix match for dated snapshots like "gpt-4o-2024-11-20"
        for key, val in PRICING_USD_PER_1M.items():
            if norm.startswith(key + "-"):
                rates = val
                break
    if rates is None:
        return None
    in_rate, out_rate, cached_rate = rates
    cached = min(max(0, cached_tokens), max(0, input_tokens))
    billable_in = max(0, input_tokens - cached)
    cost = (
        billable_in * in_rate + cached * cached_rate + max(0, output_tokens) * out_rate
    ) / 1_000_000.0
    return round(cost, 6)


def set_active_session_info(
    *,
    model: str | None = None,
    provider: str | None = None,
    schema_tokens: int | None = None,
) -> None:
    with _ACTIVE_LOCK:
        if model is not None:
            _ACTIVE_SESSION["model"] = _clean_ident(model, fallback="")
        if provider is not None:
            _ACTIVE_SESSION["provider"] = _clean_ident(provider, fallback="")
        if schema_tokens is not None:
            _ACTIVE_SESSION["schema_tokens"] = _nonneg_int(schema_tokens)


def get_active_session_info() -> dict[str, Any]:
    with _ACTIVE_LOCK:
        return dict(_ACTIVE_SESSION)


class TelemetryLogger:
    """Thread-safe JSONL usage logger with size rotation and retention."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        max_bytes: int = MAX_BYTES,
        max_age_days: int = MAX_AGE_DAYS,
        enabled_fn=None,
    ) -> None:
        self._path = Path(path) if path is not None else None
        self.max_bytes = max(1024, int(max_bytes))
        self.max_age_days = max(1, int(max_age_days))
        self._enabled_fn = enabled_fn or _telemetry_enabled
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        if self._path is not None:
            return self._path
        return PATHS.logs_dir / "usage.jsonl"

    def _rotated_paths(self) -> list[Path]:
        base = self.path
        return [base.with_name(f"{base.name}.{i}") for i in range(1, MAX_ROTATED_FILES + 1)]

    def _rotate_if_needed(self, now_ts: float) -> None:
        base = self.path
        # 1. Size-based rotation
        try:
            if base.exists() and base.stat().st_size >= self.max_bytes:
                rotated = self._rotated_paths()
                if rotated[-1].exists():
                    rotated[-1].unlink(missing_ok=True)
                for i in range(len(rotated) - 1, 0, -1):
                    if rotated[i - 1].exists():
                        os.replace(rotated[i - 1], rotated[i])
                os.replace(base, rotated[0])
        except OSError:
            pass

        # 2. Age-based pruning of rotated files
        cutoff = now_ts - self.max_age_days * 86400
        for old in self._rotated_paths():
            try:
                if old.exists() and old.stat().st_mtime < cutoff:
                    old.unlink(missing_ok=True)
            except OSError:
                pass

    def prune_old_entries(self, now: datetime | None = None) -> int:
        """Rewrite `usage.jsonl` dropping entries older than `max_age_days`."""
        now_dt = now or datetime.now(timezone.utc)
        cutoff = now_dt - timedelta(days=self.max_age_days)
        removed = 0
        with self._lock:
            base = self.path
            if not base.exists():
                return 0
            kept: list[str] = []
            try:
                for raw in base.read_text(encoding="utf-8", errors="replace").splitlines():
                    if not raw.strip():
                        continue
                    try:
                        obj = json.loads(raw)
                        ts_str = str(obj.get("ts") or "")
                        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                        if dt < cutoff:
                            removed += 1
                            continue
                    except Exception:
                        removed += 1
                        continue
                    kept.append(raw)
                if removed:
                    tmp = base.with_suffix(".jsonl.tmp")
                    tmp.write_text(
                        ("\n".join(kept) + "\n") if kept else "", encoding="utf-8"
                    )
                    os.replace(tmp, base)
            except OSError:
                return 0
        return removed

    def record(
        self,
        *,
        source: str,
        provider: str,
        model: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cached_tokens: int = 0,
        ttfa_ms: float | int | None = None,
        total_ms: float | int | None = None,
        tool_calls: Iterable[str] | None = None,
        ts: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Append one privacy-safe JSONL telemetry record. Never raises."""
        try:
            if not self._enabled_fn():
                return None
            src = source if source in VALID_SOURCES else "side_call"
            prov = _clean_ident(provider, fallback="unknown").lower()
            mdl = _clean_ident(model, fallback="unknown")
            in_tok = _nonneg_int(input_tokens)
            out_tok = _nonneg_int(output_tokens)
            cache_tok = _nonneg_int(cached_tokens)
            tools = _clean_tool_names(tool_calls)
            now_dt = ts or datetime.now(timezone.utc)
            if now_dt.tzinfo is None:
                now_dt = now_dt.replace(tzinfo=timezone.utc)

            event: dict[str, Any] = {
                "ts": now_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "source": src,
                "provider": prov,
                "model": mdl,
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "cached_tokens": cache_tok,
                "ttfa_ms": _opt_nonneg_int(ttfa_ms),
                "total_ms": _opt_nonneg_int(total_ms),
                "tool_calls": tools,
                "est_cost_usd": estimate_cost_usd(prov, mdl, in_tok, out_tok, cache_tok),
            }
            line = json.dumps(event, separators=(",", ":"), ensure_ascii=True) + "\n"
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self._rotate_if_needed(now_dt.timestamp())
                with self.path.open("a", encoding="utf-8") as fh:
                    fh.write(line)
            return event
        except Exception:
            return None

    def read_events(self, days: int = 7, now: datetime | None = None) -> list[dict[str, Any]]:
        """Read parsed events from the last `days` days (including rotated files)."""
        now_dt = now or datetime.now(timezone.utc)
        if now_dt.tzinfo is None:
            now_dt = now_dt.replace(tzinfo=timezone.utc)
        cutoff = now_dt - timedelta(days=max(1, int(days)))
        events: list[dict[str, Any]] = []
        with self._lock:
            files = [p for p in reversed(self._rotated_paths()) if p.exists()]
            if self.path.exists():
                files.append(self.path)
            for fpath in files:
                try:
                    lines = fpath.read_text(encoding="utf-8", errors="replace").splitlines()
                except OSError:
                    continue
                for raw in lines:
                    if not raw.strip():
                        continue
                    try:
                        obj = json.loads(raw)
                        ts_str = str(obj.get("ts") or "")
                        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                        if dt >= cutoff:
                            events.append(obj)
                    except Exception:
                        continue
        return events

    def summarize(self, days: int = 7, now: datetime | None = None) -> dict[str, Any]:
        """Compute rolling stats for the live usage panel and diagnostics."""
        now_dt = now or datetime.now(timezone.utc)
        if now_dt.tzinfo is None:
            now_dt = now_dt.replace(tzinfo=timezone.utc)
        today_prefix = now_dt.astimezone(timezone.utc).strftime("%Y-%m-%d")

        events = self.read_events(days=days, now=now_dt)
        today_in = today_out = today_cached = 0
        period_spend = 0.0
        has_priced = False
        ttfa_vals: list[int] = []
        total_vals: list[int] = []
        tools: Counter[str] = Counter()
        turns_today = 0

        for ev in events:
            ts_str = str(ev.get("ts") or "")
            in_t = _nonneg_int(ev.get("input_tokens"))
            out_t = _nonneg_int(ev.get("output_tokens"))
            cache_t = _nonneg_int(ev.get("cached_tokens"))
            if ts_str.startswith(today_prefix):
                today_in += in_t
                today_out += out_t
                today_cached += cache_t
                turns_today += 1
            cost = ev.get("est_cost_usd")
            if isinstance(cost, (int, float)):
                period_spend += float(cost)
                has_priced = True
            ttfa = ev.get("ttfa_ms")
            if isinstance(ttfa, (int, float)) and ttfa >= 0:
                ttfa_vals.append(int(ttfa))
            tot = ev.get("total_ms")
            if isinstance(tot, (int, float)) and tot >= 0:
                total_vals.append(int(tot))
            for name in ev.get("tool_calls") or ():
                if isinstance(name, str) and name:
                    tools[name] += 1

        active = get_active_session_info()
        return {
            "days": days,
            "today_tokens": today_in + today_out,
            "today_input_tokens": today_in,
            "today_output_tokens": today_out,
            "today_cached_tokens": today_cached,
            "turns_today": turns_today,
            "turns_period": len(events),
            "period_spend_usd": round(period_spend, 4) if has_priced else None,
            "avg_ttfa_ms": int(round(sum(ttfa_vals) / len(ttfa_vals))) if ttfa_vals else None,
            "avg_total_ms": int(round(sum(total_vals) / len(total_vals))) if total_vals else None,
            "top_tools": tools.most_common(5),
            "active_model": active.get("model") or (events[-1].get("model", "") if events else ""),
            "active_provider": active.get("provider") or (events[-1].get("provider", "") if events else ""),
            "schema_tokens": active.get("schema_tokens"),
        }

    def clear(self) -> int:
        """Delete `usage.jsonl` and rotated backups. Returns number of files removed."""
        removed = 0
        with self._lock:
            for fpath in [self.path, *self._rotated_paths()]:
                try:
                    if fpath.exists():
                        fpath.unlink()
                        removed += 1
                except OSError:
                    pass
        return removed


TELEMETRY = TelemetryLogger()


def record_turn(**kwargs: Any) -> dict[str, Any] | None:
    return TELEMETRY.record(**kwargs)


def summarize(days: int = 7, now: datetime | None = None) -> dict[str, Any]:
    return TELEMETRY.summarize(days=days, now=now)


def clear_log() -> int:
    return TELEMETRY.clear()
