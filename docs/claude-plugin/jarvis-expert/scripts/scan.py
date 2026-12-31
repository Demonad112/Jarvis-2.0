"""Reads the facts about JARVIS that change often from its source code.

    python scan.py                 summary: version, counts, drift since the notes
    python scan.py tools [word]    every tool the model can call, one line each
    python scan.py tool NAME       one tool: description, arguments, risk, settings
    python scan.py risk            what asks, and at which risk
    python scan.py ipc             commands and events between window and core
    python scan.py settings        ids of the settings in the new window
    python scan.py adr [word]      design decisions with their status
    python scan.py look            centrepieces of the Qt window, and how far Graphite is
    python scan.py android         the phone app: version, models, tools and what asks
    python scan.py impact          what merging this branch sets off: release, CI jobs
    python scan.py drift           commits and files changed since the notes, by note
    python scan.py check           paths and symbols named in the notes that are gone
    python scan.py stamp           record that the notes match the present commit

Options: --repo PATH (otherwise found from the current folder upwards).

It only parses files: nothing of JARVIS is imported or run, and settings, keys
and chats are never opened. `stamp` writes one file, inside this plugin.
Standard library only.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
NOTES = PLUGIN / "references"
STAMP = NOTES / "stamp.json"

# Which note speaks about which part of the repository. The longest prefix wins.
COVERS = {
    "android.md": ("android/", ".github/workflows/android.yml"),
    "architecture.md": (
        "main.py", "jarvis_core/", "core/", "ui.py", "memory/conversations.py",
        "docs/ARCHITECTURE.md", "README.md",
    ),
    "tools-and-safety.md": (
        "core/tool_", "core/confirm.py", "core/trust.py", "core/stop.py",
        "core/undo.py", "core/outcome.py", "core/plugin_", "core/system/sandbox.py", "core/action_loader.py",
        "core/computer_permissions.py", "memory/computer_control.py",
        "core/screenact.py", "core/screenview.py", "plugins/_screen_",
        "core/secret_filter.py", "core/approval_log.py", "actions/action_history.py",
        "docs/reviews/",
    ),
    "features.md": (
        "actions/", "plugins/", "core/connected_apps/", "core/tasks/",
        "core/routines/", "core/lessons/", "skills/", "agents/", "docs/plugins.md",
        "docs/connected_apps.md", "docs/user-guide.md", "jarvis_core/app_directory.py",
        "dashboard/", "cli/", "core/cards.py", "core/chores.py", "core/day_",
        "core/mail_ahead.py", "core/open_items.py", "core/projects.py",
        "core/stopped_at.py", "core/work_list.py", "core/weather_met.py",
        "docs/google.md", "docs/CLI.md", "docs/connected_apps_stabilization_plan.md",
        "docs/network_intelligence.md", "models/", "docs/images/",
    ),
    "models-and-voice.md": (
        "providers/", "core/gemini.py", "core/live_session", "core/engine_choice.py",
        "core/promt.txt", "core/echo.py", "core/barge_in.py", "core/voice_id.py",
        "core/instant_commands.py", "core/system/audio_", "core/wake_word.py", "core/hotkey.py",
        "core/viseme.py", "core/audio_devices.py", "jarvis_core/model_guides.py",
        "core/answer.py", "core/moment.py", "core/speech_gate.py",
        "docs/local-llm.md", "docs/gemini.md",
    ),
    "ui-new-window.md": (
        "desktop/", "core/ipc/", "jarvis_core/settings", "jarvis_core/setup",
        "jarvis_core/records.py", "jarvis_core/shelf.py", "jarvis_core/own.py",
        "core/panels.py", "gui/stage", "jarvis_core/callup.py", "design/look_",
    ),
    "ui-qt-window.md": (
        "gui/", "core/qt/", "core/ui_port.py", "assets/", "design/", "HANDOFF.md",
    ),
    "data-and-settings.md": (
        "memory/", "core/runtime_paths.py", "core/user_data.py",
        "core/secretstore.py", "core/config_secrets.py", "core/oskey.py",
        "docs/configuration/", "docs/i18n/", "locales/", "config/", ".env.example",
    ),
    "change-recipes.md": (
        "tests/", "tools/", ".github/", "pyproject.toml", "requirements.txt",
        "JARVIS.spec", "docs/development.md", "setup.py", "CLAUDE.md", "uv.lock",
        ".claude/", ".gitignore", ".python-version", ".pytest-profile/", "LICENSE",
    ),
    "decisions-and-gaps.md": (
        "docs/modernization/", "docs/architecture/", "docs/plans/",
    ),
}


# This plugin kept inside the repository is not a part of JARVIS.
OWN = "docs/claude-plugin/"


# ── finding and reading ──────────────────────────────────────────────────────


def find_repo(given: str | None) -> Path | None:
    start = Path(given).resolve() if given else Path.cwd()
    for folder in (start, *start.parents):
        if (folder / "core/tool_gateway.py").is_file() and (folder / "main.py").is_file():
            return folder
    return None


def git(repo: Path, *args: str) -> str:
    try:
        done = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8-sig"))


def value(node: ast.AST | None, names: dict):
    """What a literal says. What only running the code could tell is '?'."""
    if node is None:
        return None
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return names.get(node.id, "?")
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.JoinedStr):
        return "".join(
            str(part.value) if isinstance(part, ast.Constant) else "…"
            for part in node.values
        )
    if isinstance(node, ast.Dict):
        found = {}
        for key, item in zip(node.keys, node.values):
            if key is None:
                inner = value(item, names)
                found.update(inner if isinstance(inner, dict) else {})
            else:
                found[str(value(key, names))] = value(item, names)
        return found
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        items = []
        for one in node.elts:
            if isinstance(one, ast.Starred):
                inner = value(one.value, names)
                items.extend(inner if isinstance(inner, list) else ["?"])
            else:
                items.append(value(one, names))
        return items
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = value(node.left, names), value(node.right, names)
        if type(left) is type(right) and isinstance(left, (str, list)):
            return left + right
        return f"{left}{right}"
    if isinstance(node, ast.IfExp):
        return value(node.body, names)
    if isinstance(node, ast.Call):
        called = value(node.func, names) if isinstance(node.func, ast.Attribute) else (
            node.func.id if isinstance(node.func, ast.Name) else ""
        )
        if called in ("frozenset", "set", "tuple", "list", "sorted") and node.args:
            return value(node.args[0], names)
        if called == "fromkeys" and node.args:
            keys = value(node.args[0], names)
            what = value(node.args[1], names) if len(node.args) > 1 else None
            return dict.fromkeys(map(str, keys), what) if isinstance(keys, list) else {}
        if called == "split" and isinstance(node.func, ast.Attribute):
            text = value(node.func.value, names)
            return text.split() if isinstance(text, str) else "?"
        if called == "Rule":
            return {word.arg: value(word.value, names) for word in node.keywords}
    return "?"


def constants(tree: ast.Module) -> dict:
    """Module constants, also the ones that a function with one return makes."""
    names: dict = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names[target.id] = value(node.value, names)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.value is not None:
                names[node.target.id] = value(node.value, names)
    return names


# ── facts ────────────────────────────────────────────────────────────────────


def tools(repo: Path) -> list[dict]:
    found = []

    def add(declared, kind: str, file: Path, settings=None) -> None:
        if isinstance(declared, dict) and isinstance(declared.get("name"), str):
            found.append(
                {
                    "kind": kind,
                    "file": file.relative_to(repo).as_posix(),
                    "settings": settings,
                    **declared,
                }
            )

    main = repo / "main.py"
    for one in constants(parse(main)).get("TOOL_DECLARATIONS") or []:
        add(one, "inline", main)
    for folder, word in (("actions", "TOOL"), ("plugins", "PLUGIN")):
        for file in sorted((repo / folder).glob("*.py")):
            if file.name.startswith("_"):
                continue
            try:
                known = constants(parse(file))
            except SyntaxError as error:
                print(f"! {file.name}: {error}", file=sys.stderr)
                continue
            add(known.get(word), folder[:-1], file, known.get("PLUGIN_SETTINGS"))
    return found


def policy(repo: Path) -> dict:
    tree = parse(repo / "core/tool_policy.py")
    # The docstring lists the tools that put the question themselves.
    told = re.search(r"ask by themselves.*?(?=\n\n|$)", ast.get_docstring(tree) or "", re.S)
    names = re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", told.group(0)) if told else []
    # `if name == "x" ...: return _x_decision(...)` in evaluate: asks for some actions.
    decided = {
        node.test.values[0].comparators[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.If) and isinstance(node.test, ast.BoolOp)
        and isinstance(node.test.values[0], ast.Compare)
        and isinstance(node.test.values[0].comparators[0], ast.Constant)
        and isinstance(node.body[0], ast.Return) and isinstance(node.body[0].value, ast.Call)
        and getattr(node.body[0].value.func, "id", "").endswith("_decision")
    }
    return {**constants(tree), "self_asking": names, "decided": decided}


def risk_of(name: str, rules: dict) -> str:
    if name in (rules.get("_READ_ONLY") or {}):
        return "computer control"
    rule = (rules.get("RULES") or {}).get(name)
    own = name in (rules.get("self_asking") or ())
    if name in (rules.get("decided") or ()):
        return "asks for some actions, see evaluate() in core/tool_policy.py"
    if rule is None:
        return "HIGH (not listed)"
    if not isinstance(rule, dict):
        return "asks by itself for some actions" if own else "runs"
    parts = [f"{rule['risk']} (default)"] if rule.get("risk") else []
    if isinstance(rule.get("actions"), dict):
        parts += [f"{action}={risk}" for action, risk in rule["actions"].items()]
    if name in (rules.get("AUTONOMOUS") or {}):
        parts.append("drives mouse/keyboard")
    if own:
        parts.append("asks by itself for some actions")
    return ", ".join(parts) or "runs"


def messages(repo: Path) -> dict:
    tree = parse(repo / "core/ipc/messages.py")
    known = constants(tree)
    classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
    order: dict[str, list[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id in ("COMMANDS", "EVENTS") and isinstance(node.value, ast.Tuple):
                order[node.target.id] = [e.id for e in node.value.elts if isinstance(e, ast.Name)]

    def one(name: str) -> tuple[str, str, list[str]]:
        kind, fields = "", []
        for part in classes[name].body:
            if isinstance(part, ast.Assign) and getattr(part.targets[0], "id", "") == "type":
                kind = str(value(part.value, {}))
            if isinstance(part, ast.AnnAssign) and isinstance(part.target, ast.Name):
                fields.append(part.target.id)
        return name, kind, fields

    return {
        "version": f"{known.get('MAJOR')}.{known.get('MINOR')}",
        **{key: [one(name) for name in names] for key, names in order.items()},
    }


_MAKERS = {"_toggle": "toggle", "_choice": "choice", "_text": "text", "_number": "number"}


def settings(repo: Path) -> list[tuple[str, str, str, str]]:
    found = []
    for file in sorted((repo / "jarvis_core").glob("settings*.py")):
        for node in ast.walk(parse(file)):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            maker = node.func.id
            if maker not in _MAKERS and maker != "Setting":
                continue
            if not node.args or not isinstance(node.args[0], (ast.Constant, ast.JoinedStr)):
                continue
            rest = 1 if maker in _MAKERS else 2
            kind = _MAKERS.get(maker) or str(value(node.args[1], {}) if len(node.args) > 1 else "?")
            for word in node.keywords:
                if word.arg == "kind":
                    kind = str(value(word.value, {}))
            label = node.args[rest] if len(node.args) > rest else None
            if isinstance(label, ast.Call) and label.args:
                label = label.args[0]
            found.append((file.name, node.lineno, str(value(node.args[0], {})), kind,
                          str(value(label, {}) or "")))
    return [(f, i, k, t) for f, _, i, k, t in sorted(found)]


def decisions(repo: Path) -> list[str]:
    file = repo / "docs/modernization/DECISIONS.md"
    if not file.is_file():
        return []
    return re.findall(r"^## (ADR-\d+: .+)$", file.read_text(encoding="utf-8"), re.M)


def look(repo: Path) -> None:
    """What the Qt window can draw now, and what HANDOFF.md says of the phases."""
    config = constants(parse(repo / "memory/config_manager.py"))
    window = (repo / "gui/app/main_window.py").read_text(encoding="utf-8")
    used = "gui.components.sphere" in window
    print(f"Centrepieces in the app: {config.get('HUD_STYLES')}")
    print(f"Graphite sphere used by the app: {'yes' if used else 'no, only by a preview variant'}")
    variants = sorted((repo / "design/variants").glob("[!_]*.py"))
    print(f"Variants for design/preview_look.py: {', '.join(v.stem for v in variants) or 'none'}")
    handoff = repo / "HANDOFF.md"
    text = handoff.read_text(encoding="utf-8") if handoff.is_file() else ""
    phases = re.findall(r"^- (Phase \d.*)$", text, re.M)
    print("HANDOFF.md says (it can lag behind git and the pull requests):")
    print("\n".join(f"  {line(one, 230)}" for one in phases) or "  nothing about phases")
    print("Merged work on the look:")
    merges = git(repo, "log", "--merges", "-8", "--grep=[Gg]raphite", "--format=%h %cs %s | %b")
    print("\n".join(f"  {line(one, 160)}" for one in merges.splitlines() if one)
          or "  none in this clone")


def android(repo: Path) -> int:
    """The phone app, read as text: there is no Kotlin parser here."""
    source = repo / "android/app/src/main/java/com/demonad112/jarvis"
    if not source.is_dir():
        print("No Android app in this checkout.")
        return 1

    def read(path: Path) -> str:
        return path.read_text(encoding="utf-8")

    def first(pattern: str, text: str) -> str:
        found = re.search(pattern, text)
        return found.group(1) if found else "?"

    build = read(repo / "android/app/build.gradle.kts")
    gemini, phone = read(source / "Gemini.kt"), read(source / "PhoneTools.kt")
    print(f"Android app {first(r'versionName = "([^"]+)"', build)} "
          f"(code {first(r'versionCode = ([0-9]+)', build)}), "
          f"Android SDK {first(r'minSdk = ([0-9]+)', build)} to "
          f"{first(r'targetSdk = ([0-9]+)', build)}, database version "
          f"{first(r'version = ([0-9]+)', read(source / 'DeviceStore.kt'))}")
    default = first(r'DEFAULT_MODEL = "([^"]+)"', gemini)
    others = re.findall(r'"([^"]+)"', first(r"val MODELS = listOf\(([^)]*)\)", gemini))
    print(f"Models: {', '.join([default + ' (default)', *others])}; speech "
          f"{first(r'DEFAULT_TTS_MODEL = "([^"]+)"', read(source / 'VoiceCatalog.kt'))}")
    asks = dict(re.findall(
        r"data (?:class|object) (\w+)(?:(?!data (?:class|object)).)*?"
        r"requiresApproval(?: get\(\))? = ([^\n]+)", phone, re.S))
    print("Tools:")
    for name in re.findall(r'declaration\(\s*"(\w+)"', phone):
        kind = first(rf'"{name}" -> (?:(?!\n            "\w+" ->).)*?Action\.(\w+)'.replace(
            "(?:(?!", "(?s:(?!"), phone)
        rule = asks.get(kind, "?")
        said = {"true": "asks", "false": "runs"}.get(rule, f"asks when {rule}")
        print(f"  {name:22}{said}")
    return 0


def impact(repo: Path) -> int:
    """What a merge of this branch into main would set off."""
    base = git(repo, "merge-base", "HEAD", "origin/main")
    if not base:
        print("origin/main is not in this clone: git fetch origin main")
        return 1
    files = set(git(repo, "diff", "--name-only", "--no-renames", base).splitlines())
    files |= set(git(repo, "ls-files", "--others", "--exclude-standard").splitlines())
    files.discard("")
    if not files:
        print("Nothing differs from main.")
        return 0
    release = (repo / ".github/workflows/release.yml").read_text(encoding="utf-8")
    listed = re.search(r"paths-ignore: \[(.*)\]", release)
    if listed is None:
        print("! release.yml has no paths-ignore list in the known form; read it.")
        return 1
    quiet = [re.escape(p).replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
             for p in re.findall(r"""["']([^"']+)["']""", listed.group(1))]
    loud = sorted(f for f in files if not any(re.fullmatch(p, f) for p in quiet))
    print(f"{len(files)} files differ from main.")
    print(f"Merge publishes a Windows release: {'YES' if loud else 'no, documents only'}")
    if loud:
        more = f" and {len(loud) - 6} more" if len(loud) > 6 else ""
        print(f"  because of {', '.join(loud[:6])}{more}")
        if all(f.startswith("android/") for f in loud):
            print("  only the phone app changed: Windows users get an update without a change")
    rules = constants(parse(repo / "tools/ci_changes.py")).get("RULES") or {}
    jobs = [n for n, rule in rules.items() if any(re.search(rule, f) for f in files)]
    if "python" in jobs and "promises" in jobs:
        jobs.remove("promises")  # the unit tests include it
    print(f"Test jobs on the pull request: {', '.join(jobs) or 'none'}")
    phone = any(f.startswith("android/") or f.endswith("workflows/android.yml") for f in files)
    print(f"Android build on the pull request: {'yes' if phone else 'no'}")
    return 0


def app_version(repo: Path) -> str:
    text = (repo / "pyproject.toml").read_text(encoding="utf-8")
    found = re.search(r'^version = "([^"]+)"', text, re.M)
    return found.group(1) if found else "?"


def fingerprint(repo: Path) -> dict:
    every, ipc = tools(repo), messages(repo)
    return {
        "commit": git(repo, "rev-parse", "HEAD"),
        "date": git(repo, "log", "-1", "--format=%cs"),
        "version": app_version(repo),
        "ipc": ipc["version"],
        "tools": sorted(f"{t['kind']}:{t['name']}" for t in every),
        "settings": sorted({i for _, i, _, _ in settings(repo)}),
        "adrs": len(decisions(repo)),
    }


# ── drift and checks ─────────────────────────────────────────────────────────


def note_for(path: str) -> str:
    best = ("", "")
    for note, prefixes in COVERS.items():
        for prefix in prefixes:
            if path.startswith(prefix) and len(prefix) > len(best[0]):
                best = (prefix, note)
    return best[1]


def stamped() -> dict:
    try:
        return json.loads(STAMP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def drift(repo: Path, brief: bool = False) -> None:
    then = stamped()
    if not then:
        print("Notes: no stamp. Treat every fact in them as unconfirmed.")
        return
    base, now = then["commit"], git(repo, "rev-parse", "HEAD")
    if git(repo, "cat-file", "-t", base) != "commit":
        print(f"Notes: written for {base[:8]} ({then['date']}), which this clone does not "
              "have. Confirm facts in the code.")
        return
    changed = set(git(repo, "diff", "--name-only", base).splitlines())
    changed |= set(git(repo, "ls-files", "--others", "--exclude-standard").splitlines())
    changed = {path for path in changed if path and not path.startswith(OWN)}
    if not changed:
        print(f"Notes: match {now[:8]} (written for {base[:8]}, {then['date']}).")
        return
    commits = git(repo, "rev-list", "--count", f"{base}..{now}") or "0"
    print(f"Notes: written for {base[:8]} ({then['date']}); now {now[:8]}, "
          f"{commits} commits later, {len(changed)} files differ (uncommitted ones too).")
    here = fingerprint(repo)
    for what in ("version", "ipc", "adrs"):
        if here[what] != then.get(what):
            print(f"  {what}: {then.get(what)} -> {here[what]}")
    for what in ("tools", "settings"):
        old, new = set(then.get(what, [])), set(here[what])
        if new - old:
            print(f"  {what} added: {', '.join(sorted(new - old))}")
        if old - new:
            print(f"  {what} removed: {', '.join(sorted(old - new))}")
    touched = Counter(note_for(path) or "(no note)" for path in changed)
    for note, count in touched.most_common():
        print(f"  {note}: {count} files")
        if not brief:
            for path in sorted(p for p in changed if (note_for(p) or "(no note)") == note):
                print(f"      {path}")
    if not brief:
        print("\nCommits:")
        print(git(repo, "log", "--format=  %h %cs %s", "--no-merges", "-60", f"{base}..{now}")
              or "  none")


_PATH = re.compile(r"`([\w.\-]+(?:/[\w.\-]+)*/?)(?:::([\w.]+))?`")
_ENDINGS = (".py", ".rs", ".kt", ".sh", ".md", ".toml", ".yml", ".json", ".txt", ".spec")


def check(repo: Path) -> int:
    """Paths written as `folder/file.py` and symbols as `folder/file.py::name`."""
    roots = {p.name for p in repo.iterdir()}
    tracked = set(git(repo, "ls-files").splitlines())
    problems = seen = 0
    for note in sorted([*NOTES.glob("*.md"), *PLUGIN.glob("skills/*/SKILL.md")]):
        for number, line in enumerate(note.read_text(encoding="utf-8").splitlines(), 1):
            for path, symbol in _PATH.findall(line):
                first = path.split("/")[0]
                is_file = path.endswith(_ENDINGS)
                if first in ("folder", "references", "scripts", ".claude"):
                    continue  # an example, a file of this plugin, or local settings
                if not (("/" in path and first in roots) or (is_file and path in tracked)):
                    if not (is_file and (symbol or "/" in path)):
                        continue
                seen += 1
                target = repo / path
                wrong = "" if target.exists() else "is not there"
                if wrong and git(repo, "check-ignore", path):
                    continue  # private data that git ignores; absent in a fresh clone
                if not wrong and symbol:
                    text = target.read_text(encoding="utf-8", errors="replace")
                    if not re.search(rf"\b{re.escape(symbol.split('.')[-1])}\b", text):
                        wrong = f"has no {symbol}"
                if wrong:
                    problems += 1
                    print(f"{note.relative_to(PLUGIN).as_posix()}:{number}: {path} {wrong}")
    print(f"{seen} references checked, {problems} wrong.")
    return 1 if problems else 0


# ── printing ─────────────────────────────────────────────────────────────────


def line(text: object, limit: int) -> str:
    flat = " ".join(str(text or "").split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def show_tools(repo: Path, word: str) -> None:
    rules = policy(repo)
    for one in tools(repo):
        text = one.get("summary") or one.get("brief") or one.get("description")
        if word and word not in f"{one['name']} {one.get('description')}".casefold():
            continue
        print(f"{one['kind']:7}{one['name']:22}[{line(risk_of(one['name'], rules), 60)}] "
              f"{line(text, 130)}")


def show_tool(repo: Path, name: str) -> int:
    found = [t for t in tools(repo) if t["name"] == name or Path(t["file"]).stem == name]
    if not found:
        print(f"No tool called {name}. Try: scan.py tools {name[:6]}")
        return 1
    for one in found:
        print(f"{one['name']}  ({one['kind']}, {one['file']})")
        print(f"risk: {risk_of(one['name'], policy(repo))}")
        for key in ("tier", "behavior", "scheduling", "isolation", "level", "starts_on"):
            if key in one:
                print(f"{key}: {one[key]}")
        print(f"\n{' '.join(str(one.get('description')).split())}\n")
        for key, spec in ((one.get("parameters") or {}).get("properties") or {}).items():
            spec = spec if isinstance(spec, dict) else {}
            options = f" {spec['enum']}" if isinstance(spec.get("enum"), list) else ""
            print(f"  {key} ({spec.get('type', '?')}){options}: {line(spec.get('description'), 600)}")
        if isinstance(one["settings"], dict):
            print(f"\nsettings, namespace {one['settings'].get('namespace') or one['name']}:")
            for field in one["settings"].get("fields") or []:
                if isinstance(field, dict):
                    print(f"  {field.get('key')} ({field.get('type')}): {line(field.get('label'), 90)}")
    return 0


def summary(repo: Path) -> None:
    every = tools(repo)
    kinds = Counter(t["kind"] for t in every)
    ipc = messages(repo)
    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD") or "?"
    print(f"JARVIS {app_version(repo)} at {repo.as_posix()}, branch {branch}")
    print(f"Tools: {len(every)} ({kinds['inline']} inline in main.py, {kinds['action']} "
          f"actions, {kinds['plugin']} plugins). Protocol {ipc['version']}: "
          f"{len(ipc['COMMANDS'])} commands, {len(ipc['EVENTS'])} events. "
          f"Decisions: {len(decisions(repo))} ADRs.")
    drift(repo, brief=True)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    given = None
    if "--repo" in args:
        at = args.index("--repo")
        given = args[at + 1] if at + 1 < len(args) else None
        del args[at : at + 2]
    what, rest = (args[0] if args else "summary"), args[1:]
    if what in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    repo = find_repo(given)
    if repo is None:
        print("No JARVIS checkout here or above. Use --repo PATH.")
        return 2
    word = rest[0].casefold() if rest else ""
    if what == "summary":
        summary(repo)
    elif what == "tools":
        show_tools(repo, word)
    elif what == "tool" and rest:
        return show_tool(repo, rest[0])
    elif what == "risk":
        rules = policy(repo)
        for one in tools(repo):
            said = risk_of(one["name"], rules)
            if said != "runs":
                print(f"{one['name']:22}{said}")
    elif what == "ipc":
        ipc = messages(repo)
        print(f"Protocol {ipc['version']}")
        for key in ("COMMANDS", "EVENTS"):
            print(f"\n{key}")
            for name, kind, fields in ipc[key]:
                print(f"  {kind:26}{name:17}{', '.join(fields)}")
    elif what == "settings":
        for file, id, kind, label in settings(repo):
            print(f"{file:22}{id:32}{kind:9}{line(label, 70)}")
    elif what == "adr":
        print("\n".join(a for a in decisions(repo) if word in a.casefold()))
    elif what == "look":
        look(repo)
    elif what == "android":
        return android(repo)
    elif what == "impact":
        return impact(repo)
    elif what == "drift":
        drift(repo)
    elif what == "check":
        return check(repo)
    elif what == "stamp":
        STAMP.write_text(json.dumps(fingerprint(repo), indent=1) + "\n", encoding="utf-8")
        print(f"Stamped for {git(repo, 'rev-parse', '--short', 'HEAD')}.")
    else:
        print(__doc__)
        return 64
    return 0


if __name__ == "__main__":
    sys.exit(main())
