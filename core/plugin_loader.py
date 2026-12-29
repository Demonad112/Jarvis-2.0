"""
Plugin discovery, validation, collision detection, and dispatch.

Discovery runs once (JarvisLive.__init__ calls discover_plugins()); the resulting
PluginRegistry is cached for the process lifetime. Enable/disable state is re-read
from config on every call to get_tool_declarations() / run() / list_for_ui(), so
toggling a plugin does not require restarting the app or re-importing anything.

With `descriptions` (a file in the profile, see core/plugin_descriptions.py) a
bundled plugin is only described at the start and its file runs when it is first
used. Plugins that work from the start on, by a function `on_app_start` or by
PLUGIN["load_at_start"], still load at once, and the others that are switched on
follow quietly a minute later, so that a broken one is found without being used.
"""

from __future__ import annotations

import importlib
import importlib.util
import inspect
import os
import re
import sys
import threading
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from core import config_secrets, stop
from core.plugin_descriptions import Descriptions, as_module, wants_process
from core.tool_gateway import claim
from memory.config_manager import get_plugin_enabled, get_plugin_config

_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")
_DEFAULT_PARAMS = {"type": "OBJECT", "properties": {}}

# Optional, and the same contract actions use: a plugin that takes a moment can
# say so, and the model carries on talking instead of waiting on it. See
# core/action_loader.py for what each value means.
_BEHAVIORS = ("BLOCKING", "NON_BLOCKING")
_SCHEDULING = ("WHEN_IDLE", "SILENT", "INTERRUPT")

REST_AFTER = 60.0  # s after the start until the plugins not used yet are loaded
_REST_PAUSE = 0.5  # s between two of them, so that the conversation never stutters


def _opt_upper(value, allowed: tuple[str, ...]) -> Optional[str]:
    v = str(value or "").strip().upper()
    return v if v in allowed else None


def _opt_tier(value) -> Optional[str]:
    """ "core" or "extra" from a declaration, or None when it did not say.

    Anything else is treated as "did not say" rather than as an error: a typo
    should fall back to the default ranking, not stop a working tool loading.
    """
    text = str(value or "").strip().lower()
    return text if text in ("core", "extra") else None


def _opt_text(value) -> Optional[str]:
    text = str(value or "").strip()
    return text or None


@dataclass
class PluginRecord:
    name: str
    description: str = ""
    parameters: dict = field(default_factory=lambda: dict(_DEFAULT_PARAMS))
    run: Optional[Callable] = None
    file: str = ""
    valid: bool = False
    error: str = ""
    settings: Optional[dict] = None  # optional PLUGIN_SETTINGS schema (config fields)
    behavior: Optional[str] = None  # None = the API's default (blocking)
    scheduling: Optional[str] = None  # None = the API's default (WHEN_IDLE)
    on_app_start: Optional[Callable] = None
    # Read by providers/schema.py when a small model gets a tool budget; never
    # sent to any API — main.py strips both before the Gemini config is built.
    #   tier   "core" | "extra" — this file's own opinion of whether it should
    #          survive a tight budget, instead of that being decided by the
    #          order files happen to be discovered in.
    #   brief  a short description used in place of the long one when a budget
    #          is in force. Nothing is deleted: Gemini still gets the full text.
    tier: Optional[str] = None
    brief: Optional[str] = None
    label: str = ""  # both for people, in the settings
    summary: str = ""
    isolated: bool = False
    plugin_path: str = ""
    plugin_root: str = ""
    # Held while the file runs: two tools may ask for the same plugin at once.
    loading: threading.RLock = field(
        default_factory=threading.RLock, repr=False, compare=False
    )


class PluginRegistry:
    def __init__(
        self,
        plugins: dict[str, PluginRecord],
        logger: Callable[[str], None],
        notify: Callable[[str], None] | None = None,
        descriptions: Descriptions | None = None,
    ):
        self._plugins = plugins  # name -> PluginRecord, VALID entries only
        self._all_records: list[PluginRecord] = []  # valid + invalid, for UI listing
        self._logger = logger
        # Where user-facing notices go. `logger` is the console transcript and
        # carries everything; `notify` reaches the activity log, so only things
        # the user has to know about are sent to it. Defaults to dropping them,
        # which keeps every existing single-sink caller working unchanged.
        self._notify = notify or (lambda _msg: None)
        self._descriptions = descriptions
        self._leaving = threading.Event()

    def _load(self, rec: PluginRecord) -> bool:
        """Run the file of a plugin that is only described so far. False when it
        is broken; it is then shown and reported like one that failed at the start."""
        with rec.loading:
            if not rec.valid or rec.run is not None:
                return rec.valid
            path = Path(rec.plugin_path)
            try:
                module = _import_once(path)
                fresh = _validate(module, rec.file)
                problem = fresh.error
                if fresh.valid and (
                    fresh.name != rec.name or wants_process(module.PLUGIN)
                ):
                    problem = "Its file was changed. Restart JARVIS."
            except Exception as exc:
                problem = _failure(path, path.parent, exc)
            if problem:
                rec.error, rec.valid = problem, False
                self._logger(f"Plugin rejected: {rec.file} — {problem}")
                self._notify("1 plugin(s) could not be loaded — see the console.")
            else:
                rec.settings, rec.run = fresh.settings, fresh.run
                self._logger(f"Plugin loaded: {rec.name} ({rec.file})")
            kept = self._descriptions
            if kept and (problem or not kept.still_true(rec.file, module)):
                kept.forget(rec.file)  # the next start runs it, and tells
                kept.save()
            return rec.valid

    def _press(self, rec: PluginRecord, *args, **kwargs):
        """The button in the settings of a plugin that is not loaded yet."""
        if not self._load(rec):
            raise RuntimeError(rec.error)
        return rec.settings["action"]["run"](*args, **kwargs)

    def _load_rest(self) -> None:
        wait = REST_AFTER
        for rec in list(self._plugins.values()):
            if rec.run is not None or not get_plugin_enabled(rec.name):
                continue
            if self._leaving.wait(wait):
                return
            wait = _REST_PAUSE
            self._load(rec)

    def stop_loading(self) -> None:
        """JARVIS ends: load nothing more."""
        self._leaving.set()

    # -- called by main.py at LiveConnectConfig build time --
    def get_tool_declarations(self) -> list[dict]:
        decls = []
        for name, rec in self._plugins.items():
            if rec.valid and get_plugin_enabled(name):
                decl = {
                    "name": rec.name,
                    "description": rec.description,
                    "parameters": rec.parameters,
                }
                if rec.behavior:
                    decl["behavior"] = rec.behavior
                # Budget metadata. NOT part of any API's schema — main.py calls
                # providers.schema.strip_meta() before the Gemini config is
                # built, and budget() consumes them on the local-engine path.
                if rec.tier:
                    decl["tier"] = rec.tier
                if rec.brief:
                    decl["brief"] = rec.brief
                decls.append(decl)
        return decls

    def has(self, name: str) -> bool:
        rec = self._plugins.get(name)
        return bool(rec and rec.valid)

    def is_external(self, name: str) -> bool:
        """Did this plugin come from the user's folder, not from the app?"""
        rec = self._plugins.get(name)
        return bool(rec and rec.plugin_root)

    def scheduling(self, name: str) -> Optional[str]:
        """How this plugin's result should re-enter the conversation, if it said."""
        rec = self._plugins.get(name)
        return rec.scheduling if rec else None

    def schema(self, name: str) -> Optional[dict]:
        rec = self._plugins.get(name)
        return rec.parameters if rec else None

    # -- called through core/tool_gateway only --
    def run(self, name: str, parameters: dict, player=None, session_memory=None) -> str:
        rec = self._plugins.get(name)
        if rec is None or not rec.valid:
            return f"Plugin '{name}' is not available."
        if not get_plugin_enabled(name):
            return f"The '{name}' plugin is currently disabled."
        claim(name, parameters)
        try:
            if rec.isolated and rec.plugin_path:
                from core.plugin_isolation import run_plugin_in_process

                return run_plugin_in_process(
                    rec.plugin_path,
                    rec.name,
                    parameters,
                    allowed_root=rec.plugin_root or None,
                )
            stopped = stop.count()
            if not self._load(rec):
                return f"Plugin '{name}' could not be loaded: {rec.error}"
            if stop.count() != stopped:  # while its file was still running
                return "The user stopped everything. Do nothing until they ask again."
            return _call_run(rec.run, parameters, player, session_memory) or "Done."
        except Exception as e:
            self._logger(f"Plugin '{name}' crashed during run(): {e}")
            self._notify(f"Plugin '{name}' failed — see the console for details.")
            traceback.print_exc()
            return f"Sir, the '{name}' plugin failed: {e}"

    # -- called by ui.py's settings tab to render per-plugin config forms --
    def settings_schemas(self) -> list[dict]:
        """One entry per settings SECTION, for enabled plugins that declare a
        PLUGIN_SETTINGS schema, whether enabled or disabled. Sections are deduped
        by namespace so a suite of plugins sharing one namespace (e.g. the printer
        trio) shows a single form. Stored values pre-fill the declared fields.
        """
        seen: set[str] = set()
        out: list[dict] = []
        for name, rec in self._plugins.items():
            if not rec.valid or not rec.settings:
                continue
            ns = rec.settings.get("namespace") or rec.name
            if ns in seen:
                continue
            seen.add(ns)
            out.append(
                {
                    "plugin": rec.name,
                    "namespace": ns,
                    "title": rec.settings.get("title") or rec.name,
                    "fields": rec.settings.get("fields", []),
                    "values": get_plugin_config(ns),
                    "action": rec.settings.get(
                        "action"
                    ),  # optional test/connect button
                }
            )
        return out

    # -- called by ui.py's Plugin Manager overlay --
    def list_for_ui(self) -> list[dict]:
        out = []
        for rec in self._all_records:
            out.append(
                {
                    "name": rec.name,
                    "description": rec.description,
                    "label": rec.label,
                    "summary": rec.summary,
                    "external": bool(rec.plugin_root),
                    "file": rec.file,
                    "valid": rec.valid,
                    "error": rec.error,
                    "enabled": get_plugin_enabled(rec.name) if rec.valid else False,
                    "settings_namespace": (
                        str(rec.settings.get("namespace") or rec.name)
                        if rec.settings
                        else ""
                    ),
                    "isolated": rec.isolated,
                }
            )
        return out

    def start_enabled_plugins(self, player=None) -> None:
        """Run optional startup hooks declared by enabled plugins, and let the
        plugins that are only described so far follow later."""
        for rec in self._plugins.values():
            if not get_plugin_enabled(rec.name) or not rec.on_app_start:
                continue
            try:
                rec.on_app_start(player=player)
            except Exception as exc:
                self._logger(f"Plugin '{rec.name}' startup hook failed: {exc}")
        if any(rec.run is None for rec in self._plugins.values()):
            threading.Thread(
                target=self._load_rest, daemon=True, name="plugins-rest"
            ).start()


def _call_run(run_fn, parameters, player, session_memory):
    """Invoke run() passing only the kwargs it actually declares (or all of them
    if it has **kwargs), so a minimal `def run(parameters):` plugin still works."""
    sig = inspect.signature(run_fn)
    has_var_kw = any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )
    kwargs = {}
    if has_var_kw or "player" in sig.parameters:
        kwargs["player"] = player
    if has_var_kw or "session_memory" in sig.parameters:
        kwargs["session_memory"] = session_memory
    return run_fn(parameters, **kwargs)


def _validate(
    module,
    filename: str,
    *,
    isolated: bool = False,
    plugin_path: str = "",
    plugin_root: str = "",
) -> PluginRecord:
    """Returns a PluginRecord; .valid=False + .error set on any problem. Never raises."""
    plugin_meta = getattr(module, "PLUGIN", None)
    if not isinstance(plugin_meta, dict):
        return PluginRecord(
            name=Path(filename).stem,
            file=filename,
            error="Missing PLUGIN dict constant.",
        )

    name = plugin_meta.get("name")
    if not isinstance(name, str) or not _NAME_RE.match(name):
        return PluginRecord(
            name=str(name or Path(filename).stem),
            file=filename,
            error="PLUGIN['name'] missing or not a valid identifier "
            "(letters/digits/underscore, must start with letter/underscore).",
        )

    description = plugin_meta.get("description")
    if not isinstance(description, str) or not description.strip():
        return PluginRecord(
            name=name, file=filename, error="PLUGIN['description'] missing or empty."
        )

    parameters = plugin_meta.get("parameters", _DEFAULT_PARAMS)
    if not isinstance(parameters, dict) or parameters.get("type") != "OBJECT":
        return PluginRecord(
            name=name,
            file=filename,
            error='PLUGIN[\'parameters\'] must be a dict with "type": "OBJECT".',
        )

    run_fn = getattr(module, "run", None)
    if not callable(run_fn):
        return PluginRecord(
            name=name,
            file=filename,
            error="Missing callable run(parameters, ...) function.",
        )

    # Optional, self-describing settings schema (rendered by the settings UI).
    # A malformed schema is ignored, never fatal — the plugin still loads.
    settings = getattr(module, "PLUGIN_SETTINGS", None)
    if not (isinstance(settings, dict) and isinstance(settings.get("fields"), list)):
        settings = None
    else:
        config_secrets.declare(settings.get("namespace") or name, settings["fields"])
    startup = getattr(module, "on_app_start", None)
    if not callable(startup):
        startup = None

    return PluginRecord(
        name=name,
        description=description.strip(),
        parameters=parameters,
        run=run_fn,
        file=filename,
        valid=True,
        error="",
        settings=settings,
        on_app_start=startup,
        behavior=_opt_upper(plugin_meta.get("behavior"), _BEHAVIORS),
        scheduling=_opt_upper(plugin_meta.get("scheduling"), _SCHEDULING),
        tier=_opt_tier(plugin_meta.get("tier")),
        brief=_opt_text(plugin_meta.get("brief")),
        label=_opt_text(plugin_meta.get("label")) or "",
        summary=_opt_text(plugin_meta.get("summary")) or "",
        isolated=isolated,
        plugin_path=plugin_path,
        plugin_root=plugin_root,
    )


# The app's own top-level packages. Named explicitly rather than only probed on
# disk, because the case that matters most is the folder being ABSENT: a plugin
# importing core.undo on a build with no core/ at all must still be told to
# update, not to install something called "core".
_FIRST_PARTY = {"core", "memory", "actions", "plugins", "dashboard", "config"}


def _is_first_party(top: str, plugins_dir: Path) -> bool:
    """True when `top` names part of this app rather than a third-party package.

    The disk probe is the second half so a package added to the project later is
    recognised without anyone remembering to edit the set above.
    """
    if top in _FIRST_PARTY:
        return True
    root = plugins_dir.parent
    try:
        return (root / top).is_dir() or (root / f"{top}.py").is_file()
    except OSError:
        return False


_NEEDS_WINDOW = "Draws its own panel, so it needs the JARVIS window."


def _needs_qt(exc: BaseException | None) -> bool:
    """Did the import fail, here or further down, because Qt is not installed?"""
    while exc is not None:
        name = str(getattr(exc, "name", "") or "")
        if isinstance(exc, ImportError) and (
            name.split(".")[0] in ("PyQt6", "PySide6") or "No Qt binding" in str(exc)
        ):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def _load_error(path: Path, plugins_dir: Path, exc: Exception) -> str:
    """Turn an import failure into something the person who downloaded the file
    can act on.

    Plugins are shared one file at a time, but some of them sit on a helper —
    anything named with a leading underscore, which this loader deliberately
    skips so it is never treated as a plugin of its own. Download the plugin
    without its helper and Python reports `No module named 'plugins._x'`, which
    is accurate and tells a non-programmer nothing. Naming the missing file, and
    saying it belongs next to this one, turns a support question into a
    thirty-second fix. Nothing here is specific to any plugin: the helper's name
    comes from the exception itself.
    """
    if isinstance(exc, ModuleNotFoundError):
        missing = (getattr(exc, "name", "") or "").split(".")
        if len(missing) == 2 and missing[0] == "plugins" and missing[1].startswith("_"):
            helper = missing[1] + ".py"
            return (
                f"Needs the shared file '{helper}', which is not in "
                f"{plugins_dir.name}/. It comes with this plugin — download "
                f"'{helper}' into the same folder as {path.name} and restart."
            )
        if missing and missing[0] not in ("plugins",):
            if _is_first_party(missing[0], plugins_dir):
                # 'pip install core' is not merely unhelpful — it is dangerous
                # advice. These names belong to this project, and telling
                # somebody to install a same-named stranger from an index is a
                # supply-chain hazard dressed up as a fix. A plugin written
                # against a newer Mark reaches this line, and the honest answer
                # is that the app is behind the plugin, not that a package is
                # absent.
                needed = "/".join(missing) + ".py"
                return (
                    f"Needs '{needed}', which is part of this app rather than "
                    f"something to install — your copy doesn't have it, so it "
                    f"comes with a newer version. Update the app; there is "
                    f"nothing to pip install."
                )
            return f"Needs a package that is not installed: pip install {missing[0]}"
    return f"Failed to load: {exc}"


def _failure(path: Path, plugins_dir: Path, exc: Exception) -> str:
    """Why a plugin could not be loaded, for the person; the rest is printed."""
    if _needs_qt(exc):
        return _NEEDS_WINDOW
    traceback.print_exception(exc)
    return _load_error(path, plugins_dir, exc)


def _run_file(path: Path):
    """Run a plugin's file as plugins.<name>, whatever ran under that name before."""
    module_name = f"plugins.{path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError("could not build import spec")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module


def _import_once(path: Path):
    """The plugin's module, run now unless it was already. Other plugins may be
    importing the same one on another thread; Python's own import waits for them."""
    module_name = f"plugins.{path.stem}"
    try:
        spec = importlib.util.find_spec(module_name)
    except (ImportError, ValueError):
        spec = None
    # The installed program holds the plugins compiled: the same place, another ending.
    if spec is not None and spec.origin and _place(spec.origin) == _place(path):
        return importlib.import_module(module_name)
    return _run_file(path)


def _described(
    registry: PluginRegistry, entry: dict, path: Path
) -> PluginRecord | None:
    """The record of a plugin that has not run yet. None when the entry is of no
    use, and the file is then run as if there were none."""
    rec: PluginRecord | None = None
    try:
        module = as_module(entry, lambda *args, **kw: registry._press(rec, *args, **kw))
        rec = _validate(module, path.name, plugin_path=str(path.resolve()))
    except (KeyError, TypeError, AttributeError):
        return None
    if not rec.valid:
        return None
    rec.run = None
    return rec


def _place(path: str | Path) -> str:
    return os.path.normcase(Path(path).resolve().with_suffix(""))


def discover_plugins(
    plugins_dir: Path,
    core_tool_names: set[str],
    logger: Callable[[str], None] = print,
    notify: Callable[[str], None] | None = None,
    user_plugins_dir: Path | None = None,
    descriptions: Path | None = None,
) -> PluginRegistry:
    """
    Scans plugins_dir for *.py files (skips files starting with '_', e.g. __init__.py,
    _template.py, and any shared-helper modules an author prefixes with '_').
    Import errors, validation errors, and name collisions are logged and the offending
    file is skipped — they NEVER raise out of this function and never abort the scan
    of remaining files.

    With `descriptions`, a plugin whose entry in that file still holds is not run
    now but when it is first used. Without it every plugin is loaded here.
    """
    plugins_dir.mkdir(parents=True, exist_ok=True)
    plugin_roots = [(plugins_dir, False)]
    if user_plugins_dir is not None:
        user_plugins_dir = Path(user_plugins_dir)
        user_plugins_dir.mkdir(parents=True, exist_ok=True)
        if user_plugins_dir.resolve() != plugins_dir.resolve():
            plugin_roots.append((user_plugins_dir, True))
    valid: dict[str, PluginRecord] = {}
    all_records: list[PluginRecord] = []
    kept = None
    if descriptions is not None:
        try:
            kept = Descriptions(descriptions, plugins_dir, logger)
        except OSError as exc:  # then every plugin is loaded now
            logger(f"Plugin descriptions cannot be used: {type(exc).__name__}")
    registry = PluginRegistry(valid, logger, notify, kept)

    # Bundled plugins come first: an external plugin cannot silently replace a
    # built-in with the same tool name. Remaining conflicts are reported below.
    files = [
        (path, is_user_plugin)
        for root, is_user_plugin in plugin_roots
        for path in sorted(root.glob("*.py"), key=lambda p: p.name)
    ]
    for path, is_user_plugin in files:
        if path.name.startswith("_"):
            continue
        try:
            plugin_root = ""
            if is_user_plugin:
                canonical_root = user_plugins_dir.resolve(strict=True)
                if path.is_symlink():
                    raise ValueError("user plugin symlinks are not supported")
                canonical_path = path.resolve(strict=True)
                if not canonical_path.is_relative_to(canonical_root):
                    raise ValueError(
                        "user plugin resolves outside the user plugin directory"
                    )
                plugin_root = str(canonical_root)
                path = canonical_path
            isolate = is_user_plugin
            module = later = None
            entry = kept.of(path) if kept and not is_user_plugin else None
            if entry and not entry.get("at_start"):
                later = _described(registry, entry, path)
                entry = entry if later else None
            if entry:
                pass  # not isolated, known without reading the file again
            elif isolate:
                from core.plugin_isolation import isolated_plugin_declaration

                module = isolated_plugin_declaration(str(path.resolve()))
            else:
                try:
                    from core.plugin_isolation import isolated_plugin_declaration

                    metadata_module = isolated_plugin_declaration(str(path.resolve()))
                    isolation = (
                        str(metadata_module.PLUGIN.get("isolation") or "")
                        .strip()
                        .lower()
                    )
                    isolate = isolation in ("process", "isolated")
                    if isolate:
                        module = metadata_module
                except (SyntaxError, ValueError):
                    # Trusted bundled plugins retain their dynamic metadata
                    # compatibility; explicitly isolated modules must be static.
                    pass
            if module is None and later is None:
                module = _run_file(path)
            rec = later or _validate(
                module,
                path.name,
                isolated=isolate,
                plugin_path=str(path.resolve()),
                plugin_root=plugin_root,
            )
            if kept and not isolate and not entry:
                if rec.valid:
                    kept.keep(path, module)
                else:
                    kept.forget(path.name)

            if rec.valid and rec.name in core_tool_names:
                rec = PluginRecord(
                    name=rec.name,
                    file=path.name,
                    error=f"Name '{rec.name}' collides with a core tool — rejected.",
                )
            elif rec.valid and rec.name in valid:
                other = valid[rec.name].file
                rec = PluginRecord(
                    name=rec.name,
                    file=path.name,
                    error=f"Name '{rec.name}' already used by plugin '{other}' — rejected.",
                )

        except Exception as e:
            if kept and not is_user_plugin:
                kept.forget(path.name)
            rec = PluginRecord(
                name=path.stem, file=path.name, error=_failure(path, plugins_dir, e)
            )

        all_records.append(rec)
        if rec.valid:
            valid[rec.name] = rec
            how = "described" if rec.run is None else "loaded"
            logger(f"Plugin {how}: {rec.name} ({path.name})")
        else:
            logger(f"Plugin rejected: {path.name} — {rec.error}")

    if kept:
        kept.only({path.name for path, is_user_plugin in files if not is_user_plugin})
        kept.save()
    registry._all_records = all_records
    rejected = len(all_records) - len(valid)
    logger(
        f"Plugin discovery complete: {len(valid)} active, "
        f"{rejected} rejected, {len(all_records)} total."
    )
    # The activity log is the user's conversation, not a boot transcript: a
    # plugin that loaded correctly is not news, so only a failure surfaces there
    # — and then as one line, because the per-plugin detail is on the console.
    if rejected and notify:
        notify(f"{rejected} plugin(s) could not be loaded — see the console.")
    return registry
