"""A code project as data for a 3D picture: its files, which folder group each
is in, which of them name each other in their import lines, what Git says has
changed and which tests failed last (the Holo Desk draws it: _holo_project.py).

Files are read and nothing of the project is ever run. What Git ignores and
what looks like a file of secrets is not even listed. Links come from import
lines alone: a module that is loaded by its name at run time has none.
"""

from __future__ import annotations

import json
import math
import os
import posixpath
import re
import sys
import tomllib
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

from core.code_checks import _SKIP_DIRS, Protection
from core.system import process

MAX_FILES = 4000  # read at all
MAX_BYTES = 1_500_000  # a longer file is generated: shown, not read
MAX_GROUPS = 18
COMMITS = 10  # the last ones count as recent

LANGUAGES = {
    "Python": "py pyw",
    "JavaScript": "js mjs cjs jsx ts mts cts tsx",
    "Rust": "rs",
    "Kotlin": "kt kts",
    "Java": "java",
    "C#": "cs",
    "Go": "go",
    "Ruby": "rb",
    "PHP": "php",
    "C and C++": "c h cc cpp cxx hpp hh",
    "Swift": "swift",
    "Dart": "dart",
    "Lua": "lua",
    "GDScript": "gd",
    "Vue": "vue",
    "Svelte": "svelte",
    "Shell": "sh ps1 bat cmd",
    "SQL": "sql",
    "HTML": "html htm",
    "CSS": "css scss",
}
_LANGUAGE = {"." + e: name for name, ends in LANGUAGES.items() for e in ends.split()}
LINKED = ("Python", "JavaScript", "Rust")  # whose import lines are read


# ── which files ──────────────────────────────────────────────────────────────


def _git(folder: Path, *args: str) -> str:
    """Reads only: no lock is taken, and no program that the project's own
    settings name for watching or comparing files is started."""
    quiet = ("--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.quotePath=false")
    return process.command(["git", *quiet, "-C", str(folder), *args], timeout=20)


def _names(said: str) -> list[str]:
    return [one for one in said.split("\0") if one]


def listed(folder: Path) -> tuple[list[str], bool]:
    """Every file of the project that may be shown, and whether Git said so."""
    guard = Protection(folder)
    try:
        found = _names(
            _git(folder, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        )
    except RuntimeError:
        found = []
    known = bool(found)
    if known:
        guard.patterns = []  # Git knows its rules better
    else:
        for root, dirs, files in os.walk(folder):
            dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
            at = Path(root).relative_to(folder)
            found += [(at / f).as_posix() for f in sorted(files)]
            if len(found) > 20 * MAX_FILES:
                break
    keep = []
    for rel in dict.fromkeys(found):
        file = folder / rel
        if not guard.reason(rel) and not file.is_symlink() and file.is_file():
            keep.append(rel)
    return keep, known


# ── what an import line names ────────────────────────────────────────────────
#
# One pass over the text that steps over comments and strings. Not the parser
# of Python: a file of 20 000 lines would hold up the picture of the desk for
# as long as it takes. tests/test_code_map.py compares the two.

_PY = re.compile(
    r"#[^\n]*"
    r"|\"\"\"(?:[^\\\"]|\\.|\"(?!\"\"))*+\"\"\""
    r"|'''(?:[^\\']|\\.|'(?!''))*+'''"
    r"|\"(?:[^\\\"\n]|\\.)*+\"?"
    r"|'(?:[^\\'\n]|\\.)*+'?"
    r"|\bfrom\b[ \t]*(?P<from>\.[. \t\w]*?|\w[. \t\w]*?)[ \t]*\bimport\b[ \t]*"
    r"(?:\((?P<many>[^)]*)\)|(?P<names>(?:\\\r?\n|[^\n#;])*))"
    r"|\bimport\b[ \t]+(?P<mods>(?:\\\r?\n|[^\n#;])*)",
    re.S,
)
_JS = re.compile(
    r"//[^\n]*|/\*.*?\*/"
    r"|(?:\bfrom|\bimport|\b(?:import|require)\s*\()\s*(['\"])(?P<path>[^'\"\n]+)\1"
    r"|`(?:[^\\`]|\\.)*+`"
    r"|\"(?:[^\\\"\n]|\\.)*+\"?|'(?:[^\\'\n]|\\.)*+'?",
    re.S,
)
_RS_QUIET = re.compile(
    r"//[^\n]*|/\*.*?\*/|\bb?r(#*)\".*?\"\1"
    r"|\"(?:[^\\\"]|\\.)*+\"|'(?:\\[^\n]*?|[^\\'\n])'",
    re.S,
)
_RS = re.compile(
    r"\bmod\s+(?P<mod>\w+)\s*(?P<end>[{;])|\buse\s+(?P<use>[^;]+);"
    r"|(?P<path>\b\w+(?:\s*::\s*\w+)+)|(?P<brace>[{}])"
)


def _bare(text: str) -> list[str]:
    """The names of an import list, without `as` and comments."""
    text = re.sub(r"#[^\n]*|\\", " ", text)
    return [w[0] for part in text.split(",") if (w := part.split())]


def _python(text: str) -> list:
    """[dots, module, names]; names is None for `import module`."""
    out = []
    for m in _PY.finditer(text):
        if m["mods"] is not None:
            out += [[0, name, None] for name in _bare(m["mods"])]
        elif m["from"] is not None:
            name = "".join(m["from"].split())
            bare = name.lstrip(".")
            out.append([len(name) - len(bare), bare, _bare(m["many"] or m["names"] or "")])
    return out


def _script(text: str) -> list:
    """The paths of other files of the project: those that begin with a dot."""
    found = (m["path"] for m in _JS.finditer(text))
    return list(dict.fromkeys(p for p in found if p and p.startswith(".")))


def _tree(text: str) -> list[list[str]]:
    """`a::{b, c::d}` as [a, b] and [a, c, d]."""
    text = "".join(re.sub(r"\bas\s+\w+", "", text).split())
    out: list[list[str]] = []

    def walk(part: str, before: list[str]) -> None:
        depth, start, pieces = 0, 0, []
        for i, c in enumerate(part):
            depth += (c == "{") - (c == "}")
            if c == "," and not depth:
                pieces.append(part[start:i])
                start = i + 1
        for piece in [*pieces, part[start:]]:
            head, brace, rest = piece.partition("{")
            names = [n for n in head.split("::") if n]
            if brace:
                walk(rest[:-1], before + names)
            elif names:
                out.append(before + names)

    walk(text, [])
    return out


def _rust(text: str) -> list:
    """[the modules written out round it in this file, the path]. The path of
    `mod name;` is ["self", name]."""
    text = _RS_QUIET.sub(lambda m: "\n" if m[0].startswith("//") else "0", text)
    out, inside, depth = {}, [], 0
    for m in _RS.finditer(text):
        here = tuple(name for name, _ in inside)
        if m["mod"]:
            if m["end"] == ";":
                out[here, ("self", m["mod"])] = None
            else:
                inside.append((m["mod"], depth))
                depth += 1
        elif m["use"]:
            out.update({(here, tuple(path)): None for path in _tree(m["use"])})
        elif m["path"]:
            out[here, tuple("".join(m["path"].split()).split("::"))] = None
        elif m["brace"] == "{":
            depth += 1
        else:
            depth -= 1
            if inside and inside[-1][1] >= depth:
                inside.pop()
    return [[list(here), list(path)] for here, path in out]


_READ = {"Python": _python, "JavaScript": _script, "Rust": _rust}


# ── which file that is ───────────────────────────────────────────────────────


class _Finder:
    """Turns what an import line names into files of the project."""

    def __init__(self, files: list[str], crates: dict[str, str]):
        self.files = set(files)
        self.folders = {"/".join(f.split("/")[:i]) for f in files for i in range(f.count("/") + 1)}
        self.crates = crates  # the name in code: its folder

    # Python
    def _module(self, root: str, parts: list[str]) -> str:
        path = "/".join(p for p in (root, *parts) if p)
        for end in (".py", "/__init__.py"):
            if (path + end).lstrip("/") in self.files:
                return (path + end).lstrip("/")
        return ""

    def _roots(self, file: str) -> list[str]:
        """Where Python may look: the project, its `src`, then the folders
        above the file that are no packages (a script sees its neighbours)."""
        above = file.split("/")[:-1]
        ups = ["/".join(above[:i]) for i in range(1, len(above) + 1)]
        plain = [u for u in ups if f"{u}/__init__.py" not in self.files]
        return list(dict.fromkeys(["", "src", *plain]))

    def python(self, file: str, refs: list) -> set[str]:
        found = set()
        for dots, module, names in refs:
            parts = [p for p in module.split(".") if p]
            if dots:
                above = file.split("/")[:-1]
                if dots - 1 > len(above):
                    continue
                roots = ["/".join(above[: len(above) - dots + 1])]
            elif parts:
                roots = self._roots(file)
                if parts[0] in sys.stdlib_module_names:
                    roots = roots[:2]
            else:
                continue
            for root in roots:
                hits = {self._module(root, [*parts, n]) for n in names or ()} - {""}
                # a name that is no file of its own is something in the module
                if names is None or len(hits) < len(names):
                    hits.add(self._module(root, parts) if parts or dots else "")
                if hits := hits - {""}:
                    found |= hits
                    break
        return found

    # JavaScript and TypeScript
    def script(self, file: str, refs: list) -> set[str]:
        found = set()
        for ref in refs:
            path = posixpath.normpath(posixpath.join(posixpath.dirname(file), ref))
            stem, end = posixpath.splitext(path)
            tries = [path, *(path + e for e in _ENDS), *(f"{path}/index{e}" for e in _ENDS)]
            if end in (".js", ".jsx", ".mjs", ".cjs"):  # TypeScript names what it becomes
                tries += [stem + e for e in (".ts", ".tsx", ".mts", ".cts")]
            found |= set([t for t in tries if t in self.files][:1])
        return found

    # Rust
    def _crate(self, file: str) -> str | None:
        over = [d for d in self.crates.values() if not d or file.startswith(d + "/")]
        return max(over, key=len) if over else None

    def _rust_file(self, crate: str, path: list[str]) -> str:
        """The file of the innermost module of `path` that has one."""
        src = f"{crate}/src".lstrip("/")
        for n in range(len(path), 0, -1):
            at = f"{src}/{'/'.join(path[:n])}"
            for name in (f"{at}.rs", f"{at}/mod.rs"):
                if name in self.files:
                    return name
        for name in (f"{src}/lib.rs", f"{src}/main.rs"):
            if name in self.files:
                return name
        return ""

    def rust(self, file: str, refs: list) -> set[str]:
        found = set()
        crate = self._crate(file)
        src = f"{crate}/src/".lstrip("/") if crate is not None else "\0"
        mine = None  # the module that this file is
        if file.startswith(src):
            mine = file[len(src) : -3].split("/")
            if mine[0] == "bin" or mine in (["lib"], ["main"]):
                mine = []
            elif mine[-1] == "mod":
                mine.pop()
        for inside, path in refs:
            first, rest = path[0], path[1:]
            at = None if mine is None else [*mine, *inside]
            if first == "crate" and at is not None:
                found.add(self._rust_file(crate, rest))
            elif first in ("self", "super") and at is not None:
                while path and path[0] == "super" and at:
                    at, path = at[:-1], path[1:]
                found.add(self._rust_file(crate, at + [p for p in path if p != "self"]))
            elif first in self.crates:
                found.add(self._rust_file(self.crates[first], rest))
            elif at is not None and crate is not None:
                below = f"{src}{'/'.join([*at, first])}"
                if {f"{below}.rs", f"{below}/mod.rs"} & self.files:
                    found.add(self._rust_file(crate, at + path))
        return found - {""}


_ENDS = [e for e, name in _LANGUAGE.items() if name == "JavaScript"]
_FIND = {"Python": _Finder.python, "JavaScript": _Finder.script, "Rust": _Finder.rust}


def _crates(folder: Path, files: list[str]) -> dict[str, str]:
    out = {}
    for rel in files:
        if rel.split("/")[-1] != "Cargo.toml":
            continue
        try:
            data = tomllib.loads((folder / rel).read_text(encoding="utf-8"))
            name = (data.get("lib") or {}).get("name") or data["package"]["name"]
            out[str(name).replace("-", "_")] = posixpath.dirname(rel)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return out


_kept: dict[str, tuple] = {}  # path: (time, size, lines, what its import lines name)


def _look(file: Path, language: str) -> tuple[int, list]:
    """(lines, references), read again only when the file has changed."""
    try:
        stat = file.stat()
        key = str(file)
        old = _kept.get(key)
        if old is None or old[:2] != (stat.st_mtime_ns, stat.st_size):
            if stat.st_size > MAX_BYTES:
                old = (stat.st_mtime_ns, stat.st_size, stat.st_size // 40, [])
            else:
                text = file.read_text(encoding="utf-8-sig", errors="replace")
                refs = _READ[language](text) if language in _READ else []
                old = (stat.st_mtime_ns, stat.st_size, text.count("\n") + 1, refs)
            if len(_kept) > 4 * MAX_FILES:
                _kept.clear()
            _kept[key] = old
        return old[2], old[3]
    except OSError:
        return 0, []


# ── what changed, what failed ────────────────────────────────────────────────


def changes(folder: Path) -> dict | None:
    """{"open": not committed, "recent": in the last commits}; None without Git."""
    try:
        new = _names(_git(folder, "ls-files", "-z", "--others", "--exclude-standard"))
    except RuntimeError:
        return None
    plain = ("--relative", "--name-only", "-z", "--no-ext-diff", "--no-textconv")
    try:
        edited = _names(_git(folder, "diff", *plain, "HEAD"))
        said = _git(
            folder, "log", f"-{COMMITS}", "--first-parent", "-m", "--format=", *plain
        )
        recent = {one.strip("\n") for one in _names(said)}
    except RuntimeError:  # nothing was committed yet
        edited, recent = [], set()
    now = {*new, *edited}
    return {"open": now, "recent": recent - now}


def failures(folder: Path) -> dict | None:
    """What pytest wrote down at the end of its last run: {"failed": files,
    "when": time}. None when there is no such result; no test is started."""
    kept = folder / ".pytest_cache" / "v" / "cache"
    times = []
    for name in ("nodeids", "lastfailed"):
        try:
            times.append((kept / name).stat().st_mtime)
        except OSError:
            continue
    if not times:
        return None
    try:
        data = json.loads((kept / "lastfailed").read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {}  # written only once something has failed
    except (OSError, ValueError):
        return None
    names = {str(k).split("::")[0].replace("\\", "/") for k in data} if isinstance(data, dict) else set()
    return {"failed": names, "when": datetime.fromtimestamp(max(times))}


# ── groups and places ────────────────────────────────────────────────────────


def grouped(files: list[str]) -> list[str]:
    """The folder that stands for each file: no more than MAX_GROUPS, the big
    ones opened first. "" is the project's own folder, "…" the small rest."""
    parts = [f.split("/")[:-1] for f in files]
    of = [p[0] if p else "" for p in parts]
    done = {""}
    while True:
        count = Counter(of)
        big = sorted((g for g in count if g not in done), key=lambda g: -count[g])
        big = [g for g in big if count[g] > max(24, len(files) // 10)]
        if not big:
            break
        g = big[0]
        done.add(g)
        n = g.count("/") + 1
        new = [
            "/".join(p[: n + 1]) if o == g and len(p) > n else o
            for o, p in zip(of, parts)
        ]
        sizes = Counter(new)  # the tiny ones share a group in the end
        if sum(n > 3 for n in sizes.values()) <= MAX_GROUPS + 6:
            of = new
    count = Counter(of)
    # the project's own folder stays: the file that starts it is often there
    keep = set(sorted(count, key=lambda g: (g != "", -count[g], g))[: MAX_GROUPS - 1])
    if len(count) <= MAX_GROUPS:
        keep = set(count)
    return [g if g in keep else "…" for g in of]


def ball(n: int) -> np.ndarray:
    """`n` places that fill a ball of radius 1 evenly."""
    i = np.arange(n) + 0.5
    return sphere(n) * np.cbrt(i / max(1, n))[:, None]


def sphere(n: int) -> np.ndarray:
    """`n` places spread evenly over a ball's surface."""
    i = np.arange(n) + 0.5
    y = 1 - 2 * i / max(1, n)
    a = i * 2.399963
    r = np.sqrt(np.maximum(0, 1 - y * y))
    return np.c_[r * np.cos(a), y, r * np.sin(a)]


def places(count: np.ndarray, weight: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(middle, radius) of each group: spread over a ball with nothing in its
    middle, so that those in front hide little, and groups that name each
    other often are near. The whole fits in a ball of radius 1."""
    if len(count) < 2:
        return np.zeros((len(count), 3)), np.full(len(count), 0.8)
    size = np.cbrt(count) + 1.0
    radius = np.minimum(0.52, size * math.sqrt(1.15 / float((size**2).sum())))
    pull = np.sqrt(weight / max(1.0, float(weight.max())))
    touch = radius[:, None] + radius[None] + 0.16
    at = sphere(len(count))
    for turn in range(300):
        apart = at[:, None] - at[None]
        far = np.linalg.norm(apart, axis=2)
        np.fill_diagonal(far, 1.0)
        push = np.maximum(0, touch - far) * 0.35 + 0.004 / far
        push -= 0.03 * pull * np.maximum(0, far - touch) * (1 - turn / 300)
        np.fill_diagonal(push, 0)
        at = at + ((push / far)[:, :, None] * apart).sum(axis=1)
        at /= np.maximum(1e-9, np.linalg.norm(at, axis=1))[:, None]
    fit = 1.0 + float(radius.max())
    return at / fit, radius / fit


def scan(folder: Path | str) -> dict:
    """Everything about the project that the picture needs."""
    folder = Path(folder)
    every, git = listed(folder)
    code = [f for f in every if posixpath.splitext(f)[1].lower() in _LANGUAGE]
    changed = (changes(folder) if git else None) or None
    failed = failures(folder)
    hot = {*(changed or {}).get("open", ()), *(failed or {}).get("failed", ())}
    # Too many: what is being worked on, then what lies highest
    files = sorted(code, key=lambda f: (f not in hot, f.count("/"), f))[:MAX_FILES]
    files.sort()
    language = [_LANGUAGE[posixpath.splitext(f)[1].lower()] for f in files]
    seen = [_look(folder / f, kind) for f, kind in zip(files, language)]
    number = {f: i for i, f in enumerate(files)}
    finder = _Finder(files, _crates(folder, every))
    links = set()
    for i, (f, kind, (_, refs)) in enumerate(zip(files, language, seen)):
        if refs:
            links |= {(i, number[t]) for t in _FIND[kind](finder, f, refs) if t != f}
    names = grouped(files)
    groups = sorted(set(names), key=lambda g: (g == "…", g))
    of = np.array([groups.index(g) for g in names], int)
    lines = np.array(sorted(links), int).reshape(-1, 2)
    weight = np.zeros((len(groups), len(groups)))
    np.add.at(weight, (of[lines[:, 0]], of[lines[:, 1]]), 1)
    both = weight + weight.T
    np.fill_diagonal(both, 0)
    state = np.zeros(len(files), int)  # 1 in the last commits, 2 not committed
    for value, key in ((1, "recent"), (2, "open")):
        for f in (changed or {}).get(key, ()):
            if f in number:
                state[number[f]] = value
    return {
        "files": files,
        "lines": np.array([n for n, _ in seen], int),
        "links": lines,
        "groups": groups,
        "group": of,
        "weight": weight,  # from group, to group
        "places": places(np.bincount(of, minlength=len(groups)), both) if files else None,
        "changed": state,
        "git": changed is not None,
        "failed": np.isin(files, sorted((failed or {}).get("failed", ()))) if files else None,
        "tested": failed["when"] if failed else None,
        "code": len(code),
        "every": len(every),
        "unlinked": sorted({k for k in language if k not in LINKED}),
    }
