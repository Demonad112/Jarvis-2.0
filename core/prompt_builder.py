"""Pure system-prompt rendering helpers extracted from main.py (ADR-001).

Keeping prompt loading, placeholder rendering, and compact tool/limit summaries
in a Qt-free core module lets `main.py`, `tools/tool_choice_check.py`, and
tests share one source of truth without importing the full `JarvisLive` runtime.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

from core.runtime_paths import PATHS


def load_system_prompt(path: Path | None = None) -> str:
    """Read `core/promt.txt` (preserving legacy filename)."""
    target = path or (PATHS.app_root / "core" / "promt.txt")
    return target.read_text(encoding="utf-8")


def render_prompt(template: str, values: Mapping[str, str]) -> str:
    """Substitute known `{token}` placeholders without breaking literal braces."""
    rendered = template
    for key, val in values.items():
        rendered = rendered.replace("{" + str(key) + "}", str(val))
    return rendered


def describe_tools(declarations: Iterable[Mapping]) -> str:
    """Comma-separated tool names for the prompt (B101: no duplicate prose)."""
    seen: list[str] = []
    known: set[str] = set()
    for decl in declarations:
        name = str(decl.get("name") or "").strip()
        if name and name not in known:
            known.add(name)
            seen.append(name)
    return ", ".join(seen)


def describe_limits(*, has_vision: bool, has_mic: bool, extra: Iterable[str] = ()) -> str:
    """Plain-language capability boundaries injected into `[WHAT YOU CANNOT DO]`."""
    lines: list[str] = []
    if not has_vision:
        lines.append("- No live vision/screen feed is available in this session.")
    if not has_mic:
        lines.append("- No microphone input is active; reply to typed input only.")
    lines.extend(f"- {item.strip()}" for item in extra if str(item or "").strip())
    return "\n".join(lines) if lines else "- None beyond the active tool permissions."
