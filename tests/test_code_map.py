"""A project as a shape: which files name each other, what may be read, and
that the picture never claims a test result that nobody has."""

import ast
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from plugins import _code_map as M  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def write(folder: Path, files: dict) -> Path:
    for name, text in files.items():
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    return folder


def links(folder: Path) -> set:
    m = M.scan(folder)
    return {(m["files"][a], m["files"][b]) for a, b in m["links"]}


def git(folder: Path, *args: str) -> None:
    who = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false")
    subprocess.run(["git", *who, *args], cwd=folder, check=True, capture_output=True, timeout=30)


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="needs Git")


# ── import lines ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize("folder", ["plugins", "core", "tests"])
def test_import_lines_are_read_as_python_reads_them(folder):
    files = sorted((ROOT / folder).rglob("*.py"))
    assert files
    for file in files:
        text = file.read_text(encoding="utf-8-sig")
        want = []
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                want += [[0, one.name, None] for one in node.names]
            elif isinstance(node, ast.ImportFrom):
                want.append([node.level, node.module or "", [one.name for one in node.names]])
        assert sorted(M._python(text), key=str) == sorted(want, key=str), file.name


def test_python_links(tmp_path):
    write(
        tmp_path,
        {
            "main.py": "import app.core as c, json\nfrom app import (\n  views,  # two\n  VERSION)\n",
            "app/__init__.py": "VERSION = 1",
            "app/core.py": "'''\nimport main\n'''\nfrom .deep.low import x\nfrom . import views\n",
            "app/views.py": "# import main\nx = 'from app import core'\nimport calendar",
            "app/calendar.py": "",
            "app/deep/low.py": "from ..views import y; from ...... import z",
            "scripts/run.py": "import helper, missing",
            "scripts/helper.py": "def broken(:\n  import main",
        },
    )
    assert links(tmp_path) == {
        ("main.py", "app/core.py"),
        ("main.py", "app/views.py"),
        ("main.py", "app/__init__.py"),
        ("app/core.py", "app/deep/low.py"),
        ("app/core.py", "app/views.py"),
        ("app/deep/low.py", "app/views.py"),
        ("scripts/run.py", "scripts/helper.py"),
        ("scripts/helper.py", "main.py"),
    }


def test_javascript_links(tmp_path):
    write(
        tmp_path,
        {
            "src/a.ts": "import {b} from './b';\nexport * from \"./lib\"\nimport './style.css'\n",
            "src/b.tsx": "// import './a'\n/* require('./a') */ const u = 'https://x/y'; import('./c.js')",
            "src/c.ts": "const t = `import './a'`; const d = require('../d'); import x from 'react'",
            "src/lib/index.js": "Array.from('./a')",
            "d.mjs": "",
            "src/style.css": "",
        },
    )
    assert links(tmp_path) == {
        ("src/a.ts", "src/b.tsx"),
        ("src/a.ts", "src/lib/index.js"),
        ("src/a.ts", "src/style.css"),
        ("src/b.tsx", "src/c.ts"),
        ("src/c.ts", "d.mjs"),
    }


def test_rust_links(tmp_path):
    write(
        tmp_path,
        {
            "app/Cargo.toml": '[package]\nname = "the-app"\n',
            "app/src/main.rs": "mod talk;\nmod view;\nfn main() { talk::go() }",
            "app/src/talk.rs": "use crate::{view::{self, deep::Low}, nothing};\nuse the_wire::Message;\n"
            "mod tests { use super::*; fn f() { let c = '}'; } }\nfn g<'a>(s: &'a str) { super::view::x(); }",
            "app/src/view/mod.rs": "pub mod deep; // use crate::talk;\nconst S: &str = r#\"use crate::talk;\"#;",
            "app/src/view/deep.rs": "use super::x;",
            "wire/Cargo.toml": '[package]\nname = "the-wire"\n',
            "wire/src/lib.rs": "",
            "wire/Cargo.lock": "",
        },
    )
    assert links(tmp_path) == {
        ("app/src/main.rs", "app/src/talk.rs"),
        ("app/src/main.rs", "app/src/view/mod.rs"),
        ("app/src/talk.rs", "app/src/view/mod.rs"),
        ("app/src/talk.rs", "app/src/view/deep.rs"),
        ("app/src/talk.rs", "app/src/main.rs"),
        ("app/src/talk.rs", "wire/src/lib.rs"),
        ("app/src/view/mod.rs", "app/src/view/deep.rs"),
        ("app/src/view/deep.rs", "app/src/view/mod.rs"),
    }


# ── which files ──────────────────────────────────────────────────────────────

PRIVATE = {
    ".gitignore": "private/\n*.local.py\n",
    "a.py": "import b",
    "b.py": "",
    "private/diary.py": "",
    "me.local.py": "",
    ".env": "KEY=1",
    "api_keys.json": "{}",
    "node_modules/x/index.js": "",
}


def test_ignored_and_secret_files_are_left_out_without_git(tmp_path):
    every, known = M.listed(write(tmp_path, PRIVATE))
    assert not known and set(every) == {".gitignore", "a.py", "b.py"}


@needs_git
def test_git_says_what_is_ignored_and_what_changed(tmp_path):
    folder = write(tmp_path / "repo", PRIVATE | {".gitignore": PRIVATE[".gitignore"] + "node_modules/\n!private/\n"})
    (folder / "sub").mkdir()
    (folder / "sub" / "был.py").write_text("x = 1", encoding="utf-8")
    git(folder, "init", "-q")
    assert M.changes(folder)["open"] >= {"a.py", "sub/был.py"}, "nothing was committed yet"
    git(folder, "add", "a.py", "b.py", "private/diary.py", "sub")
    git(folder, "commit", "-qm", "one")
    for i in range(M.COMMITS):
        (folder / "b.py").write_text(f"x = {i}", encoding="utf-8")
        git(folder, "commit", "-qam", "more")
    (folder / "a.py").write_text("import b, c", encoding="utf-8")
    (folder / "new.py").write_text("", encoding="utf-8")
    m = M.scan(folder)
    state = dict(zip(m["files"], m["changed"].tolist()))
    assert state == {"a.py": 2, "new.py": 2, "b.py": 1, "private/diary.py": 0, "sub/был.py": 0}
    # a folder inside the repository is a project as well
    (folder / "sub" / "был.py").write_text("x = 2", encoding="utf-8")
    inside = M.scan(folder / "sub")
    assert inside["files"] == ["был.py"] and inside["changed"].tolist() == [2]


@needs_git
def test_git_settings_of_the_project_start_no_program(tmp_path):
    folder = write(tmp_path, {"a.py": "x = 1"})
    git(folder, "init", "-q")
    git(folder, "add", "a.py")
    git(folder, "commit", "-qm", "one")
    trap = tmp_path / "ran"
    git(folder, "config", "core.fsmonitor", f"echo > '{trap.as_posix()}'; false")
    git(folder, "config", "diff.external", f"echo > '{trap.as_posix()}'")
    (folder / "a.py").write_text("x = 2", encoding="utf-8")
    assert M.scan(folder)["changed"].tolist() == [2]
    assert not trap.exists()


def test_a_failing_test_needs_a_result(tmp_path):
    write(tmp_path, {"a.py": "raise SystemExit", "tests/test_a.py": "", "tests/test_b.py": ""})
    m = M.scan(tmp_path)
    assert m["tested"] is None and not m["failed"].any(), "no test was run"
    kept = ".pytest_cache/v/cache/"
    write(tmp_path, {kept + "nodeids": "[]"})
    m = M.scan(tmp_path)
    assert m["tested"] and not m["failed"].any()
    write(tmp_path, {kept + "lastfailed": json.dumps({"tests/test_b.py::test_x[1]": True})})
    m = M.scan(tmp_path)
    assert [f for f, bad in zip(m["files"], m["failed"]) if bad] == ["tests/test_b.py"]
    write(tmp_path, {kept + "lastfailed": "{broken"})
    assert M.scan(tmp_path)["tested"] is None, "what cannot be read is no result"


def test_a_file_is_read_again_only_when_it_changed(tmp_path, monkeypatch):
    write(tmp_path, {"a.py": "import b", "b.py": "", "c.py": ""})
    assert links(tmp_path) == {("a.py", "b.py")}
    read = []
    real = M._READ["Python"]
    monkeypatch.setitem(M._READ, "Python", lambda text: read.append(text) or real(text))
    (tmp_path / "a.py").write_text("import c #", encoding="utf-8")
    assert links(tmp_path) == {("a.py", "c.py")} and read == ["import c #"]


# ── groups, limits, places ───────────────────────────────────────────────────


def test_big_folders_open_and_small_ones_share_a_group():
    files = [f"app/part{i}/f{k}.py" for i in range(6) for k in range(30)]
    files += [f"tiny{i}/a.py" for i in range(40)] + ["main.py"]
    groups = M.grouped(files)
    assert len(set(groups)) <= M.MAX_GROUPS
    assert groups[0] == "app/part0" and groups[-1] == "" and "…" in groups
    assert M.grouped(["a.py"]) == [""] and M.grouped([]) == []


def test_a_big_project_is_cut_and_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "MAX_FILES", 20)
    write(tmp_path, {f"deep/er/f{i}.py": "" for i in range(30)} | {"main.py": ""})
    write(tmp_path, {".pytest_cache/v/cache/lastfailed": '{"deep/er/f29.py::test": true}'})
    m = M.scan(tmp_path)
    assert len(m["files"]) == 20 and m["code"] == 31
    assert {"main.py", "deep/er/f29.py"} <= set(m["files"]), "what matters now stays"
    monkeypatch.setattr(M, "MAX_BYTES", 10)
    write(tmp_path, {"main.py": "import deep.er.f1  # long"})
    assert not M.scan(tmp_path)["links"].size


@pytest.mark.parametrize("count", [[5], [1, 1], [1, 400, 3], [30] * 18, [1000] + [1] * 17])
def test_the_groups_do_not_cover_each_other(count):
    count = np.array(count)
    at, radius = M.places(count, np.ones((len(count), len(count))) - np.eye(len(count)))
    assert np.isfinite(at).all() and (np.linalg.norm(at, axis=1) + radius).max() <= 1 + 1e-9
    for i in range(len(count)):
        for k in range(i):
            assert np.linalg.norm(at[i] - at[k]) > 0.8 * (radius[i] + radius[k])


def test_an_empty_folder_is_no_trouble(tmp_path):
    m = M.scan(tmp_path)
    assert m["files"] == [] and m["code"] == 0
    assert os.listdir(tmp_path) == [], "nothing is written into the project"
