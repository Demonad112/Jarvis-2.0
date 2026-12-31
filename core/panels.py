"""Live panels as data: gauges, curves, rows and text, drawn by the interface.

An interface that draws panels itself has `show_panel(panel)` and
`hide_panel(key)`. The Qt window has neither: there the plugins paint their own
boards. `can_show` tells the two apart.

A panel stays live because `draw` is called again and again on a thread of its
own until the person, the assistant or a lost connection closes it.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

Level = Literal["normal", "warning", "critical"]


@dataclass(frozen=True)
class Meter:
    """A share of something, 0 to 100."""

    label: str
    value: float
    text: str
    level: Level = "normal"


@dataclass(frozen=True)
class Curve:
    """Values at equal distances, the newest or latest last."""

    label: str
    text: str
    points: tuple[float, ...]
    low: float
    high: float


@dataclass(frozen=True)
class Row:
    label: str
    text: str
    note: str = ""


@dataclass(frozen=True)
class Panel:
    key: str
    title: str
    subtitle: str = ""
    meters: tuple[Meter, ...] = ()
    curves: tuple[Curve, ...] = ()
    rows: tuple[Row, ...] = ()
    source: str = ""  # who the data comes from, when that must be said


@dataclass
class _Open:
    player: Any
    stop: threading.Event
    ended: Callable[[], None] | None


_open: dict[str, _Open] = {}
_lock = threading.Lock()


def level(value: float, warning: float = 75, critical: float = 90) -> Level:
    return (
        "critical" if value >= critical else "warning" if value >= warning else "normal"
    )


def can_show(player: Any) -> bool:
    return callable(getattr(player, "show_panel", None))


def show(
    player: Any,
    draw: Callable[[], Panel],
    *,
    every: float | None = None,
    ended: Callable[[], None] | None = None,
) -> bool:
    """Show what `draw` returns, again every `every` seconds. A panel with the
    same key is replaced. `ended` is called once when the panel is gone."""
    panel = draw()
    entry = _Open(player, threading.Event(), ended)
    with _lock:
        before = _open.pop(panel.key, None)
        _open[panel.key] = entry
    _finish(before)
    if not player.show_panel(panel):
        closed(panel.key, entry)
        return False
    if every is not None:
        threading.Thread(
            target=_keep_live,
            args=(panel.key, entry, draw, every),
            name=f"panel-{panel.key}",
            daemon=True,
        ).start()
    return True


def _keep_live(key: str, entry: _Open, draw: Callable[[], Panel], every: float) -> None:
    while not entry.stop.wait(every):
        try:
            panel = draw()
        except Exception as exc:
            # The last picture stays; the next try may work.
            print(f"[Panels] {key}: {type(exc).__name__}")
            continue
        # Under the lock, so nothing is shown after the panel was closed.
        with _lock:
            if entry.stop.is_set():
                return
            shown = entry.player.show_panel(panel)
        if not shown:
            closed(key, entry)
            return


def _finish(entry: _Open | None) -> None:
    if entry is None:
        return
    entry.stop.set()
    if entry.ended is not None:
        entry.ended()


def closed(key: str, only: _Open | None = None) -> bool:
    """The interface no longer shows it. False when it was not open."""
    with _lock:
        entry = _open.get(key)
        if entry is None or (only is not None and entry is not only):
            return False
        del _open[key]
        entry.stop.set()
    _finish(entry)
    return True


def is_open(key: str) -> bool:
    return key in _open


def hide(key: str) -> bool:
    """Close one panel from the core's side."""
    entry = _open.get(key)
    if entry is None or not closed(key, entry):
        return False
    entry.player.hide_panel(key)
    return True


def hide_all() -> int:
    return sum(hide(key) for key in list(_open))


def all_closed() -> None:
    """The interface went away, and every panel with it."""
    for key in list(_open):
        closed(key)


def usage_panel(days: int = 7) -> Panel:
    """Build a live token, cost, and latency panel from local usage telemetry."""
    from core import telemetry
    from core.i18n import t

    stats = telemetry.summarize(days=days)
    today_tok = stats["today_tokens"]
    today_in = stats["today_input_tokens"]
    today_out = stats["today_output_tokens"]
    today_cached = stats["today_cached_tokens"]
    spend = stats["period_spend_usd"]
    ttfa = stats["avg_ttfa_ms"]
    top_tools = stats["top_tools"]
    model = stats["active_model"] or "—"
    schema_tok = stats["schema_tokens"]

    meters: list[Meter] = []
    if today_in > 0 and today_cached > 0:
        hit_pct = min(100.0, (today_cached / today_in) * 100.0)
        meters.append(
            Meter(
                label=t("Cache hit"),
                value=round(hit_pct, 1),
                text=f"{hit_pct:.0f}%",
                level="normal",
            )
        )
    try:
        from memory.config_manager import get_month_limit

        limit = float(get_month_limit())
        if limit > 0 and spend is not None:
            pct = min(100.0, (spend / limit) * 100.0)
            meters.append(
                Meter(
                    label=t("7-day spend"),
                    value=round(pct, 1),
                    text=f"${spend:.4f}",
                    level=level(pct, warning=70, critical=95),
                )
            )
    except Exception:
        pass

    rows: list[Row] = [
        Row(
            label=t("Today's tokens"),
            text=f"{today_tok:,}",
            note=f"in {today_in:,} · out {today_out:,}" if today_tok else "",
        ),
        Row(
            label=t("7-day est. spend"),
            text=f"${spend:.4f}" if spend is not None else "—",
            note=t("Estimate only"),
        ),
        Row(
            label=t("Average TTFA"),
            text=f"{ttfa} ms" if ttfa is not None else "—",
            note=f"{stats['turns_period']} turns",
        ),
        Row(
            label=t("Active model"),
            text=model,
            note=f"~{schema_tok:,} schema tok" if schema_tok is not None else "",
        ),
    ]
    if top_tools:
        top_text = ", ".join(f"{name} ({cnt})" for name, cnt in top_tools)
        rows.append(Row(label=t("Top tools"), text=top_text))

    return Panel(
        key="usage",
        title=t("Usage & Telemetry"),
        subtitle=model,
        meters=tuple(meters),
        rows=tuple(rows),
        source="logs/usage.jsonl",
    )


def show_usage(player: Any, *, every: float = 5.0, days: int = 7) -> bool:
    """Display the live usage/telemetry panel on an interface that supports panels."""
    if not can_show(player):
        return False
    return show(player, lambda: usage_panel(days=days), every=every)
