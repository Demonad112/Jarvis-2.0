"""AST checks enforcing JARVIS house rules on timeouts and model boundaries.

- Every subprocess.run() and requests.<verb>() in actions/, plugins/, and core/
  must pass an explicit `timeout=` argument (Invariant #9).
- No direct `genai.Client(...)` instantiation outside core/gemini.py and
  core/live_session.py (Invariant #4).
- No `google.genai` or `core.gemini` imports inside gui/ window code
  (Invariant #4).
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_HTTP_VERBS = frozenset({"get", "post", "put", "delete", "patch", "head", "request"})
_CLIENT_OWNERS = frozenset({"core/gemini.py", "core/live_session.py"})


def _py_files(*folders: str):
    for folder in folders:
        base = ROOT / folder
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            yield path, path.relative_to(ROOT).as_posix()


def test_no_unbounded_subprocess_or_requests_calls():
    offenders: list[str] = []
    for path, rel in _py_files("actions", "plugins", "core"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)):
                continue
            is_subproc = func.value.id == "subprocess" and func.attr == "run"
            is_req = func.value.id == "requests" and func.attr in _HTTP_VERBS
            if not (is_subproc or is_req):
                continue
            kws = {kw.arg for kw in node.keywords if kw.arg}
            if "timeout" not in kws:
                offenders.append(f"{rel}:{node.lineno} ({func.value.id}.{func.attr})")
    assert not offenders, "Missing timeout= on external calls:\n" + "\n".join(offenders)


def test_no_direct_genai_client_outside_core_wrappers():
    offenders: list[str] = []
    for path, rel in _py_files("actions", "plugins", "core", "gui", "jarvis_core"):
        if rel in _CLIENT_OWNERS:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if (
                    node.func.attr == "Client"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "genai"
                ):
                    offenders.append(f"{rel}:{node.lineno}")
    assert not offenders, "Direct genai.Client() bypasses core.gemini:\n" + "\n".join(offenders)


def test_no_model_imports_in_gui_window_code():
    offenders: list[str] = []
    for path, rel in _py_files("gui"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module == "google.genai" or node.module.startswith("google.genai.") or node.module == "core.gemini":
                    offenders.append(f"{rel}:{node.lineno} (from {node.module})")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "google.genai" or alias.name.startswith("google.genai.") or alias.name == "core.gemini":
                        offenders.append(f"{rel}:{node.lineno} (import {alias.name})")
    assert not offenders, "Model imports found in gui/ window code:\n" + "\n".join(offenders)
