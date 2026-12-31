"""Architecture guard: ban raw LLM SDK clients and untimed HTTP calls.

Rules enforced:
1. No module under actions/, plugins/, core/, or jarvis_core/ outside the
   explicit allowlist (core/gemini.py, core/live_session.py, providers/) may
   import raw LLM client SDKs (google.genai client module, openai, anthropic)
   or instantiate genai.Client / OpenAI / AsyncOpenAI / Anthropic / AsyncAnthropic.
   (Importing `from google.genai import types` for Part/Config dataclasses is
   permitted.)
2. Every requests.*, httpx.*, or urllib.request.urlopen / urlopen call in
   actions/ and plugins/ must pass an explicit `timeout=` keyword argument
   (or forward `**kwargs`).
3. Opt-in `gemini-live-1` selection defaults to False and falls back cleanly.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_SCAN_DIRS = ("actions", "plugins", "core", "jarvis_core")
_HTTP_DIRS = ("actions", "plugins")

_LLM_ALLOWLIST = {
    "core/gemini.py",
    "core/live_session.py",
}
_LLM_ALLOWLIST_PREFIXES = ("providers/",)

_BANNED_SDK_MODULES = ("openai", "anthropic")
_BANNED_CLIENT_CTORS = {
    "OpenAI",
    "AsyncOpenAI",
    "Anthropic",
    "AsyncAnthropic",
}
_HTTP_METHODS = {"get", "post", "put", "delete", "patch", "head", "request"}
_HTTP_TARGETS = {"requests", "httpx"}


def _rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _is_allowlisted(rel_path: str) -> bool:
    if rel_path in _LLM_ALLOWLIST:
        return True
    return any(rel_path.startswith(prefix) for prefix in _LLM_ALLOWLIST_PREFIXES)


def _iter_python_files(dirs: tuple[str, ...]) -> list[Path]:
    files: list[Path] = []
    for dirname in dirs:
        base = ROOT / dirname
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            files.append(path)
    return files


def _has_timeout_kw(call: ast.Call) -> bool:
    for kw in call.keywords:
        if kw.arg == "timeout" or kw.arg is None:  # explicit timeout= or **kwargs
            return True
    return False


def test_no_raw_llm_clients_outside_allowlist():
    violations: list[str] = []

    for path in _iter_python_files(_SCAN_DIRS):
        rel = _rel(path)
        if _is_allowlisted(rel):
            continue
        source = path.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError:
            # Skip files using newer Python syntax when running on older interpreters
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    name = alias.name
                    if name == "google.genai" or (
                        name.startswith("google.genai.") and name != "google.genai.types"
                    ):
                        violations.append(f"{rel}:{node.lineno}: import {name}")
                    if any(
                        name == sdk or name.startswith(sdk + ".")
                        for sdk in _BANNED_SDK_MODULES
                    ):
                        violations.append(f"{rel}:{node.lineno}: import {name}")

            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                imported = [a.name for a in node.names]
                if mod == "google" and "genai" in imported:
                    violations.append(f"{rel}:{node.lineno}: from google import genai")
                elif mod == "google.genai" and any(n != "types" for n in imported):
                    bad = [n for n in imported if n != "types"]
                    violations.append(
                        f"{rel}:{node.lineno}: from google.genai import {', '.join(bad)}"
                    )
                elif any(
                    mod == sdk or mod.startswith(sdk + ".")
                    for sdk in _BANNED_SDK_MODULES
                ):
                    violations.append(
                        f"{rel}:{node.lineno}: from {mod} import {', '.join(imported)}"
                    )

            elif isinstance(node, ast.Call):
                fn = node.func
                if isinstance(fn, ast.Attribute) and fn.attr == "Client":
                    owner = getattr(fn.value, "id", "") or getattr(fn.value, "attr", "")
                    if owner in ("genai", "google"):
                        violations.append(f"{rel}:{node.lineno}: {owner}.Client(...)")
                elif isinstance(fn, ast.Name) and fn.id in _BANNED_CLIENT_CTORS:
                    violations.append(f"{rel}:{node.lineno}: {fn.id}(...)")
                elif isinstance(fn, ast.Attribute) and fn.attr in _BANNED_CLIENT_CTORS:
                    violations.append(f"{rel}:{node.lineno}: .{fn.attr}(...)")

    assert not violations, "Raw LLM client usage found outside allowlist:\n" + "\n".join(
        violations
    )


def test_http_calls_in_actions_and_plugins_have_timeouts():
    violations: list[str] = []

    for path in _iter_python_files(_HTTP_DIRS):
        rel = _rel(path)
        source = path.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError:
            continue

        urlopen_imported = False
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "urllib.request":
                if any(a.name == "urlopen" for a in node.names):
                    urlopen_imported = True

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            if isinstance(fn, ast.Attribute):
                owner = getattr(fn.value, "id", "") or getattr(fn.value, "attr", "")
                if owner in _HTTP_TARGETS and fn.attr in _HTTP_METHODS:
                    if not _has_timeout_kw(node):
                        violations.append(
                            f"{rel}:{node.lineno}: {owner}.{fn.attr}() missing timeout="
                        )
                elif fn.attr == "urlopen" and owner in ("request", "urllib"):
                    if not _has_timeout_kw(node) and len(node.args) < 3:
                        violations.append(
                            f"{rel}:{node.lineno}: {owner}.urlopen() missing timeout="
                        )
            elif isinstance(fn, ast.Name) and fn.id == "urlopen" and urlopen_imported:
                if not _has_timeout_kw(node) and len(node.args) < 3:
                    violations.append(
                        f"{rel}:{node.lineno}: urlopen() missing timeout="
                    )

    assert not violations, "Untimed HTTP calls found:\n" + "\n".join(violations)


def test_fast_live_model_opt_in_toggle(monkeypatch):
    from core import gemini
    from memory import config_manager

    # Clear cooldowns so test is deterministic
    monkeypatch.setattr(gemini, "_cooldown", {})

    # Default is False -> standard Live model comes before gemini-live-1
    monkeypatch.setattr(config_manager, "load_api_keys", lambda: {})
    assert config_manager.get_fast_live_model_enabled() is False
    default_model = gemini.live_model()
    assert not default_model.endswith("gemini-live-1")

    # Opt-in True -> prefers gemini-live-1
    monkeypatch.setattr(
        config_manager, "load_api_keys", lambda: {"fast_live_model_enabled": True}
    )
    assert config_manager.get_fast_live_model_enabled() is True
    assert gemini.live_model().endswith("gemini-live-1")

    # If gemini-live-1 is rejected/cooled down, automatically falls back
    assert gemini.note_live_failure("models/gemini-live-1", "404 model not found") is True
    fallback_model = gemini.live_model()
    assert not fallback_model.endswith("gemini-live-1")
