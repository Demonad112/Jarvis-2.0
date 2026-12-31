# Change recipes

Commands are PowerShell from the repository root with the `.venv` Python; the repository's CLAUDE.md lists them. Try things in an empty profile: `$env:JARVIS_PROFILE_DIR = "$env:TEMP\jarvis-try"`.

## A tool that belongs to JARVIS (action)

1. `actions/<name>.py` with a handler and `TOOL = {name, description, parameters, handler}`; optional `brief`, `tier`, `behavior`, `scheduling`. The handler gets `parameters` and whichever of `player`, `speak`, `response`, `session_memory` it declares.
2. Entry in `core/tool_policy.py::RULES`, and a request for it in `tools/tool_requests.py` (a test checks this): `_PLAIN` only for reads and small, visible, reversible changes; otherwise risk per action. A nicer question title goes in `_ASKED`.
3. Return through `core/outcome.py`; wrap foreign text with `untrusted`; add `push_undo` for a reversible change; register with `core/stop.py` if it runs on.
4. Heavy imports inside the function or through `core/lazyimport.py`: every file in `actions/` and `plugins/` is imported at the start.
5. A model request goes through `core.gemini`. Network and programs get a time limit.
6. Test: works, wrong input, refused permission, failure.

The description decides whether the model picks it. Say when to use it, when not, and which tool to use instead.

Examples: small `actions/presence.py`; one that confirms later `actions/open_app.py`.

## Something optional (plugin)

Copy `plugins/_template.py`. `PLUGIN` dict + `run(parameters, player=None, session_memory=None)` returning a short string and never raising. Its file runs only when first used, so nothing may depend on it having been imported. Then:

- `PLUGIN_SETTINGS = {namespace, title, fields, action}` for settings; both windows draw it.
- `on_app_start(player=…)` only for shipped, in-process plugins; it makes the plugin load at the start.
- Drawing: give data through `core/panels.py` when `can_show(player)`; draw a Qt board only when gauges, curves and rows cannot express it.
- Shipped plugins also need: a policy rule, a row in `docs/plugins.md`, a card in `jarvis_core/shelf.py` with texts in three languages.
- Shared code goes into `plugins/_<name>.py`; a leading underscore is skipped by the loader.

A plugin only for oneself goes into the profile's `plugins/` folder instead: no repository change, but it runs isolated, its `PLUGIN` must be a plain literal, and it is asked about.

## Connected app

Native: adapter in `core/connected_apps/adapters/`, following `core/connected_apps/native.py`. MCP server with browser sign-in: an entry in `jarvis_core/app_directory.py`. Program started here: a template in `core/connected_apps/catalog.py`; the window may start only those.

## A message between window and core

1. Class in `core/ipc/messages.py`, added to `COMMANDS` or `EVENTS`; raise MINOR. A new nested type also goes into the list in `core/ipc/rust.py`.
2. Handle or emit it in `jarvis_core/remote.py`.
3. `python -m core.ipc.rust`. Never edit `desktop/crates/protocol/src/generated.rs` by hand.
4. Use it in Rust: `talk.rs`, `desk.rs` or the window concerned.
5. `tests/test_ipc_gateway.py`, `tests/test_rust_client.py`, `cargo test`.

Never a command that runs a tool.

## Something new the core wants from a window

Method in `core/ui_port.py`, then all three: `JarvisUI`, `ConsoleUi`, `RemoteUi`. `tests/test_ui_port.py` compares them.

## Behaviour of the model

First the tool description; then `core/promt.txt`, only for what no tool can say. Judge with a real conversation: tests use a made-up model. `tests/test_character.py` holds the character.

## Which tests

| Changed | Run |
|---|---|
| A tool or its risk | `tests/test_tool_policy.py`, `tests/test_tool_gateway.py`, `tests/test_approval_policy.py`, the tool's own |
| Session, reconnect | `tests/test_live_session.py`, `tests/test_headless_core.py` |
| Settings | `tests/test_settings_list.py`, `tests/test_settings_more.py` |
| Plugins page, docs, tour | `tests/test_shelf.py`, `tests/test_docs_and_tour.py` |
| Hearing filters, instant commands, Voice ID | `tests/test_audio_loopback.py`, `tests/test_instant_commands.py`, `tests/test_voice_id.py` |
| Voices and presets | `tests/test_voice_presets.py`, and the Android catalogue |
| Memory search, usage log | `tests/test_semantic_memory.py`, `tests/test_telemetry.py` |
| Android app | `android.md`; CI builds and starts it |
| Qt look | `tests/test_theme_manager.py`, `tests/test_monochrome_theme.py`, `tests/test_cursor_assistant_ui.py`, `tests/test_settings_components.py`, `tests/test_main_window_look.py`, `tests/test_graphite_sphere.py`, `tests/test_graphite_dialogs.py`, `tests/test_graphite_panels.py`; then look at a preview |
| Boards | `tests/test_board_look.py` |
| Cards, day, mail | `tests/test_cards.py`, `tests/test_day_brief.py`, `tests/test_mail_ahead.py`, `tests/test_open_items.py` |
| Work list, chores | `tests/test_work_list.py`, `tests/test_chores.py` |
| Running tools | `tests/test_tool_lanes.py`, `tests/test_stop.py` |
| OS checks, names | `tests/test_system_checks.py`, `tests/test_names_exist.py` |
| Packaging | `tests/test_packaging_spec.py`: a new folder or string-named import must be in `JARVIS.spec` |
| Dependencies | `tests/test_requirements.py`: `requirements.txt` and `pyproject.toml` name the same packages |
| Any text | `python -m tools.i18n_coverage --strict` |

Tests use a temporary profile and no network. Many devices are imitated: say plainly what was not tried for real. If the skill `jarvis-verify` is installed, use it to choose, run and report the checks.

What JARVIS really gets done is measured by hand with `tools/task_set.py`; `tools/tool_choice_check.py` spends the person's Gemini quota, so ask first.

## Release

`.github/workflows/tests.yml` runs on pull requests, not on branch pushes, and only the jobs whose code changed (`tools/ci_changes.py`); a release runs all. Tests run on Windows only; the Android build has its own workflow. Ask `scan.py impact` what a branch would set off. **Every merge to `main` that touches more than documents publishes a release**, and installed copies look for it in this same repository, `Demonad112/Jarvis-2.0` (`desktop/crates/app/src/update.rs::PROJECT`, `core/update_service.py`). So a merge reaches them. Copies built before 2026-12-29 still look in the original repository and need the new installer once. Publishing needs the `RELEASE_TOKEN` repository secret. Version: `pyproject.toml` when raised, else the last release plus a patch. The installer is not signed.

## This PC (checked 2026-12-28, not since)

- `origin` is the user's own repository, `Demonad112/Jarvis-2.0`. `upstream` is the original author's, `RustamovAkrom/JARVIS`; pushing there is switched off.
- No JARVIS was installed, only a data folder `%LOCALAPPDATA%\JARVIS-data`. The checkout keeps its own data.
- Rust is in `~/.cargo/bin` but not on PATH, and its default `stable` toolchain was incomplete. A Rust build is long: leave it to CI or ask first.
- Low-end laptop: one pytest at a time, single test files; the full suite is for CI or a cloud session.
