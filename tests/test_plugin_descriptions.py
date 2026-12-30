"""Plugins are described at the start and loaded when they are first used."""

import ast
import json
import sys
import threading
from pathlib import Path

import pytest

import core.plugin_descriptions as kept_descriptions
import core.plugin_loader as loader
from core import stop
from core.plugin_loader import discover_plugins
from core.tool_gateway import NotAuthorised
from tests.test_live_session import Ui
from tests.test_live_session import world as session_world  # noqa: F401
from tests.through_gateway import run_tool

ROOT = Path(__file__).parents[1]


@pytest.fixture(autouse=True)
def modules():
    """Other tests hold their own copies of the plugins and must keep them."""
    before = {n: m for n, m in sys.modules.items() if n.startswith("plugins.")}
    yield
    for name in [n for n in sys.modules if n.startswith("plugins.")]:
        del sys.modules[name]
    sys.modules.update(before)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A folder of made-up plugins. Each writes its name down when its file runs."""

    class World:
        folder = tmp_path / "app" / "plugins"
        kept = tmp_path / "cache" / "plugin_descriptions.json"
        off: set = set()

        def __init__(self):
            self.said, self.told = [], []
            self.folder.mkdir(parents=True)

        def write(self, name, more="", body="return 'ran ' + str(parameters)"):
            (self.folder / f"{name}.py").write_text(
                f"from pathlib import Path\n"
                f"with open({str(tmp_path / 'ran')!r}, 'a') as f: f.write('{name} ')\n"
                f"PLUGIN = {{'name': '{name}', 'description': 'about {name}'}}\n"
                f"{more}\n"
                f"def run(parameters):\n    {body}\n",
                encoding="utf-8",
            )

        def ran(self):
            """What ran since the last look."""
            path = tmp_path / "ran"
            names = path.read_text().split() if path.exists() else []
            path.unlink(missing_ok=True)
            return names

        def start(self, **more):
            for name in [n for n in sys.modules if n.startswith("plugins.")]:
                del sys.modules[name]
            return discover_plugins(
                self.folder,
                set(),
                logger=self.said.append,
                notify=self.told.append,
                descriptions=self.kept,
                **more,
            )

    world = World()
    monkeypatch.setattr(loader, "get_plugin_enabled", lambda name: name not in world.off)
    return world


def use(registry, name, args=None):
    return run_tool(name, lambda given: registry.run(name, given), args)


def row(registry, name):
    return next(one for one in registry.list_for_ui() if one["name"] == name)


def wait_for(name):
    for thread in threading.enumerate():
        if thread.name == name:
            thread.join(10)


# ── the same tools as before ─────────────────────────────────────────────────


def test_the_shipped_plugins_offer_the_same_with_and_without_loading(tmp_path):
    def start(descriptions):
        for name in [n for n in sys.modules if n.startswith("plugins.")]:
            del sys.modules[name]
        return discover_plugins(
            ROOT / "plugins", set(), lambda *_: None, descriptions=descriptions
        )

    def offered(registry):
        forms = registry.settings_schemas()
        for form in forms:
            button = form["action"]
            if button:
                form["action"] = {**button, "run": callable(button["run"])}
        return registry.get_tool_declarations(), registry.list_for_ui(), forms

    before = offered(start(None))
    assert [one["name"] for one in before[0]] and before[2]
    path = tmp_path / "plugin_descriptions.json"
    assert offered(start(path)) == before  # writes the descriptions down
    registry = start(path)
    assert offered(registry) == before

    waiting = {rec.file for rec in registry._plugins.values() if rec.run is None}
    assert len(waiting) > 25
    assert not [f for f in waiting if f"plugins.{Path(f).stem}" in sys.modules]


def test_a_shipped_plugin_that_works_from_the_start_on_says_so():
    """What a file starts while it is loaded would otherwise begin much later."""
    for path in (ROOT / "plugins").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        waiting, starts = list(tree.body), False
        while waiting:
            node = waiting.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "start":
                starts = True
            waiting += ast.iter_child_nodes(node)
        if starts:
            assert '"load_at_start": True' in path.read_text(encoding="utf-8"), path.name


# ── when a file runs ─────────────────────────────────────────────────────────


def test_a_plugin_is_loaded_when_it_is_first_used_and_once(world):
    world.write("one")
    world.write("two")
    world.start()
    assert world.ran() == ["one", "two"]

    registry = world.start()
    assert world.ran() == []
    assert registry.has("one") and registry.schema("one")
    assert use(registry, "one", {"a": 1}) == "ran {'a': 1}"
    assert use(registry, "one") == "ran {}"
    assert world.ran() == ["one"]


def test_a_changed_file_renews_its_entry_and_no_other(world):
    world.write("one")
    world.write("two")
    world.start()
    world.ran()
    world.write("one", "PLUGIN['description'] = 'something new'")

    registry = world.start()
    assert world.ran() == ["one"]
    assert row(registry, "one")["description"] == "something new"
    assert row(world.start(), "one")["description"] == "something new"
    assert world.ran() == []


def test_what_a_description_may_be_built_from_renews_all(world, monkeypatch, tmp_path):
    world.write("one")
    world.start()
    world.ran()
    (world.folder / "_shared.py").write_text("WORDS = 'new'\n")
    world.start()
    assert world.ran() == ["one"]
    (world.folder.parent / "core").mkdir()
    (world.folder.parent / "core" / "thing.py").write_text("")
    world.start()
    assert world.ran() == ["one"]
    packages = tmp_path / "site-packages"
    packages.mkdir()
    monkeypatch.syspath_prepend(str(packages))
    world.start()
    assert world.ran() == ["one"]
    world.start()
    assert world.ran() == []


def test_a_plugin_that_is_gone_or_new(world):
    world.write("one")
    world.write("two")
    world.start()
    (world.folder / "one.py").unlink()
    world.write("three")
    world.ran()
    registry = world.start()
    assert [r["name"] for r in registry.list_for_ui()] == ["three", "two"]
    assert world.ran() == ["three"]
    assert set(json.loads(world.kept.read_text())["plugins"]) == {"three.py", "two.py"}


@pytest.mark.parametrize(
    "text",
    ["", "{", "[]", '{"around": 1}', '{"around": "AROUND", "plugins": {"one.py": 3}}']
    + ['{"around": "AROUND", "plugins": {"one.py": {"made_from": "SHA"}}}'],
)
def test_a_damaged_file_only_costs_time(world, text):
    world.write("one")
    world.start()
    world.ran()
    good = json.loads(world.kept.read_text())
    made_from = good["plugins"]["one.py"]["made_from"]
    world.kept.write_text(
        text.replace("AROUND", good["around"]).replace("SHA", made_from)
    )
    registry = world.start()
    assert world.ran() == ["one"] and use(registry, "one") == "ran {}"
    world.start()
    assert world.ran() == []


def test_what_cannot_be_written_down_unchanged_is_loaded_every_time(world):
    world.write("one", "PLUGIN['parameters'] = {'type': 'OBJECT', 'required': ('a',)}")
    for _ in range(2):
        registry = world.start()
        assert world.ran() == ["one"]
        assert registry.schema("one")["required"] == ("a",)


def test_plugins_with_work_at_the_start_load_at_once(world):
    world.write("hook", "def on_app_start(player): player.append('hook')")
    world.write("marked", "PLUGIN['load_at_start'] = True")
    world.write("plain")
    for expected in (["hook", "marked", "plain"], ["hook", "marked"]):
        registry = world.start()
        assert world.ran() == expected
        started = []
        registry.start_enabled_plugins(player=started)
        registry.stop_loading()
        assert started == ["hook"]
    wait_for("plugins-rest")


# ── a broken plugin ──────────────────────────────────────────────────────────


def test_a_plugin_that_is_broken_is_reported_at_every_start(world):
    world.write("bad", "import _no_such_helper_module")
    world.write("good")
    for _ in range(2):
        world.told.clear()
        registry = world.start()
        assert not row(registry, "bad")["valid"] and not registry.has("bad")
        assert "_no_such_helper_module" in row(registry, "bad")["error"]
        assert world.told and "bad" in world.ran()


def broken_later(world):
    """The description still holds, but the file cannot be loaded any more."""
    flag = world.folder.parent / "broken"
    world.write("bad", f"if Path({str(flag)!r}).exists(): import _gone_module")
    world.write("good")
    world.start()
    flag.write_text("")
    registry = world.start()
    world.told.clear()
    assert row(registry, "bad")["valid"]
    return registry


def is_reported(world, registry):
    assert not row(registry, "bad")["valid"] and not registry.has("bad")
    assert "_gone_module" in row(registry, "bad")["error"]
    assert "bad" not in {d["name"] for d in registry.get_tool_declarations()}
    assert len(world.told) == 1
    # The next start finds it by itself.
    world.told.clear()
    assert not row(world.start(), "bad")["valid"] and world.told


def test_a_plugin_that_breaks_later_is_reported_when_used(world):
    registry = broken_later(world)
    assert "could not be loaded" in use(registry, "bad")
    is_reported(world, registry)


def test_a_plugin_that_breaks_later_is_reported_without_being_used(world, monkeypatch):
    monkeypatch.setattr(loader, "REST_AFTER", 0.0)
    monkeypatch.setattr(loader, "_REST_PAUSE", 0.0)
    registry = broken_later(world)
    registry.start_enabled_plugins()
    wait_for("plugins-rest")
    is_reported(world, registry)


def test_a_file_that_became_another_tool_does_not_run_under_the_old_name(world):
    world.write("one")
    world.start()
    registry = world.start()
    world.write("one", "PLUGIN['name'] = 'other'")
    assert "Restart" in use(registry, "one")
    assert not registry.has("one")


# ── loading the rest ─────────────────────────────────────────────────────────


def test_the_rest_follows_but_not_what_is_switched_off(world, monkeypatch):
    monkeypatch.setattr(loader, "REST_AFTER", 0.0)
    monkeypatch.setattr(loader, "_REST_PAUSE", 0.0)
    for name in ("one", "two", "off"):
        world.write(name)
    world.start()
    world.ran()
    world.off = {"off"}
    registry = world.start()
    registry.start_enabled_plugins()
    wait_for("plugins-rest")
    assert world.ran() == ["one", "two"]
    assert "disabled" in use(registry, "off") and world.ran() == []


def test_nothing_is_loaded_any_more_when_jarvis_ends(world):
    import core.plugin_runtime as runtime

    world.write("one")
    world.start()
    world.ran()
    registry = world.start()
    before = runtime._active_registry
    runtime._active_registry = registry
    try:
        registry.start_enabled_plugins()  # waits its minute
        runtime.shutdown_optional_plugin_services(timeout=0.1, logger=lambda _m: None)
    finally:
        runtime._active_registry = before
    wait_for("plugins-rest")
    assert world.ran() == []


# ── several threads, permits and Stop ────────────────────────────────────────


def test_two_tools_that_need_a_plugin_at_once_load_it_once(world):
    world.write("one", "import time; time.sleep(0.2); CALLS = []")
    world.start()
    world.ran()
    registry = world.start()
    gate, answers = threading.Barrier(8), []

    def call():
        gate.wait()
        answers.append(use(registry, "one"))

    threads = [threading.Thread(target=call) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert answers == ["ran {}"] * 8
    assert world.ran() == ["one"]


def test_a_plugin_another_one_is_importing_is_not_run_twice(world, monkeypatch):
    """Inside the real package Python's own import is used, which waits."""
    import plugins

    world.write("one", "import time; time.sleep(0.2)")
    world.start()
    world.ran()
    registry = world.start()
    monkeypatch.setattr(plugins, "__path__", [str(world.folder)])
    other = threading.Thread(target=lambda: __import__("plugins.one"))
    other.start()
    assert use(registry, "one") == "ran {}"
    other.join(10)
    assert world.ran() == ["one"]
    assert registry._plugins["one"].run is sys.modules["plugins.one"].run


def test_without_a_permit_the_file_does_not_even_run(world):
    world.write("one")
    world.start()
    world.ran()
    registry = world.start()
    with pytest.raises(NotAuthorised):
        registry.run("one", {})
    assert world.ran() == []


def test_stop_everything_while_a_plugin_loads(world, tmp_path):
    done = tmp_path / "done"
    world.write(
        "one",
        "from core import stop\nif STOP: stop.everything()".replace(
            "STOP", f"Path({str(tmp_path / 'now')!r}).exists()"
        ),
        body=f"Path({str(done)!r}).write_text('') or 1; return 'ran'",
    )
    world.start()
    (tmp_path / "now").write_text("")
    registry = world.start()
    before = stop.count()
    assert "stopped everything" in use(registry, "one")
    assert stop.count() == before + 1 and not done.exists()
    assert use(registry, "one") == "ran"  # asked for again later


# ── isolation and settings ───────────────────────────────────────────────────


def test_plugins_of_the_user_and_isolated_ones_are_never_kept(world, tmp_path):
    theirs = tmp_path / "theirs"
    world.write("walled", "", "return 'walled'")
    file = world.folder / "walled.py"
    file.write_text(
        file.read_text().replace(
            "'description': 'about walled'",
            "'description': 'about walled', 'isolation': 'process'",
        )
    )
    world.write("mine")
    theirs.mkdir()
    (world.folder / "mine.py").rename(theirs / "mine.py")
    for _ in range(2):
        registry = world.start(user_plugins_dir=theirs)
        assert world.ran() == []
        assert row(registry, "mine")["isolated"] and row(registry, "mine")["external"]
        assert row(registry, "walled")["isolated"]
        assert registry.is_external("mine") and not registry.is_external("walled")
    assert not world.kept.exists() or not json.loads(world.kept.read_text())["plugins"]


def test_the_button_and_the_password_of_a_plugin_not_loaded_yet(world, monkeypatch):
    from core import config_secrets

    monkeypatch.setattr(config_secrets, "_declared", set())
    world.write(
        "one",
        "PLUGIN_SETTINGS = {'namespace': 'space', 'fields': [{'key': 'word', 'type':"
        " 'password'}], 'action': {'label': 'TEST', 'run': lambda v: 'tried ' + v}}",
    )
    world.start()
    world.ran()
    config_secrets._declared.clear()
    form = world.start().settings_schemas()[0]
    assert ("space", "word") in config_secrets._declared
    assert form["action"]["label"] == "TEST" and world.ran() == []
    assert form["action"]["run"]("it") == "tried it"
    assert world.ran() == ["one"]


def test_the_switch_loads_everything_at_the_start(monkeypatch, tmp_path):
    from memory import config_manager as config

    monkeypatch.setattr(config, "CONFIG_FILE", tmp_path / "api_keys.json")
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    assert config.get_plugins_load_at_start() is False
    config.save_plugins_load_at_start(True)
    assert config.get_plugins_load_at_start() is True


@pytest.mark.parametrize("at_start", [False, True])
def test_the_program_asks_the_switch(session_world, monkeypatch, at_start):  # noqa: F811
    import main

    seen = {}
    monkeypatch.setattr(main, "get_plugins_subsystem_enabled", lambda: True)
    monkeypatch.setattr(main, "get_plugins_load_at_start", lambda: at_start)
    monkeypatch.setattr(
        main,
        "safe_discover_plugins",
        lambda **given: seen.update(given) or main.DisabledPluginRegistry("test"),
    )
    main.JarvisLive(Ui())
    assert (seen["descriptions"] is None) is at_start


def test_descriptions_that_cannot_be_kept_do_not_stop_the_start(world, monkeypatch):
    def full(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(kept_descriptions, "atomic_write_text", full)
    world.write("one")
    assert use(world.start(), "one") == "ran {}"
