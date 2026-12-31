# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

JARVIS is two programs: a window that draws, and a Python core that listens, talks to the model and runs tools. `android/` is a separate, standalone phone app (Kotlin, Compose) that shares no code with them.

## Commands

Python 3.12–3.14 (releases use 3.14). PowerShell, from the repository root.

```powershell
.\.venv\Scripts\python.exe setup.py          # dependencies, Playwright browsers, `jarvis` command

.\.venv\Scripts\python.exe main.py           # previous window (Qt)
.\.venv\Scripts\python.exe -m jarvis_core    # core only, in the terminal; cannot approve actions
.\.venv\Scripts\python.exe main.py doctor    # environment check
cargo run --release --manifest-path desktop/Cargo.toml -p jarvis-desktop   # new window; needs .venv

$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q tests/test_tool_policy.py          # -k "name" for one test
.\.venv\Scripts\python.exe -m tools.i18n_coverage --strict                 # CI runs this
.\.venv\Scripts\python.exe -m core.ipc.rust --check                        # generated Rust types are current
.\.venv\Scripts\python.exe design\preview_look.py --low                    # render the Qt look to PNG (design/LOOK.md)

cd desktop; cargo fmt --check; cargo clippy --locked --all-targets -- -D warnings; cargo test --locked
```

- Android app, from `android/` (JDK 17, SDK 36): `./gradlew :app:lintDebug :app:testDebugUnitTest :app:assembleDebug`. See `android/README.md`.
- Full suite: `python -m pytest -q tests`. Run targeted files locally and leave the full suite to GitHub Actions. One test: `tests/test_x.py::test_name`.
- Qt window to PNG: `design\preview_window.py` (main window), `design\preview_screens.py <name>` (dialogs and panels).
- Tests are meant for Windows; a result from a Linux container does not verify a change.
- On a local PC run one pytest at a time: overlapping runs can fail on the shared temp folder.
- Close any running JARVIS before starting one: one profile allows one instance.
- No Python linter or formatter is configured.

## User data

- From source, `.env` is created with `DEBUG=true`, which puts the profile **inside this checkout**: `config/api_keys.json` (all settings, not only keys), `memory/`, `databases/`, `logs/`. These are git-ignored and hold real keys and chats.
- Installed builds use `%LOCALAPPDATA%\JARVIS-data`, so the two do not share settings.
- To run the app without touching real data: `$env:JARVIS_PROFILE_DIR = "$env:TEMP\jarvis-try"`. Tests already use a temporary profile.
- Take paths from `core/runtime_paths.py`; read and save settings through `memory/config_manager.py`.

## Architecture

- `main.py` assembles the core: tool declarations, dispatch, life cycle. `jarvis_core/` is the same core without a window and what it offers one.
- Two voice paths: Gemini Live (one connection), or a pipeline of speech recognition, model and voice from `providers/`.
- A tool call goes: gateway and policy, question (`core/confirm.py`), run beside the conversation (`core/tool_lanes.py`), then `core/secret_filter.py` cleans the result before the model sees it.
- The core knows the window only through `core/ui_port.py` (`UiPort`) and must work with Qt uninstalled; CI tests this.
- The Qt window (`gui/`) runs in the core's process. The Rust window (`desktop/`) is a separate process that starts the core with `--connect`.
- `core/ipc/messages.py` is the only source of the IPC message types. After changing it run `python -m core.ipc.rust`; never hand-edit `desktop/crates/protocol/src/generated.rs` or `tests/examples.json` beside it.
- Settings and setup for the Rust window are defined in `jarvis_core/` and only drawn by the window. The Qt window has its own pages (`gui/settings/registry.py`).
- Tools and plugins that need a model call use `core.gemini` (`text`, `as_json`, `call`), never their own client: it adds timeouts, fallback and the user's chosen provider.

## Tools

- Every call goes through `core/tool_gateway.py`. `core/tool_policy.py` decides allow, ask or deny; a tool it does not know is HIGH, so a new tool usually needs an entry. `confirmed=true` style arguments from the model are ignored. Some tools ask for themselves (listed in that file's docstring).
- Actions: `actions/*.py` with a `TOOL` dict. Plugins: `plugins/*.py`, copied from `plugins/_template.py`. Skills: `skills/<name>/SKILL.md`. Connected apps: `docs/connected_apps.md`. Files starting with `_` are helpers, not tools.
- A new plugin must be listed in `docs/plugins.md` (a test compares it with the code).
- A new tool needs a request in `tools/tool_requests.py`: with the short tool list (off by default) it is only found by search.
- Bundled plugins run in-process unless `PLUGIN["isolation"] = "process"`; user-added plugins always run in a separate process.

## House rules

- Only `core/system/` may ask which operating system this is. Older checks are counted in `tests/test_system_checks.py`; a count may only go down.
- No model requests from window code.
- Network requests and external programs need a time limit.
- Text for people goes into `locales/ui/` in English, Russian and Uzbek. The Qt window (`gui/`, except `gui/stage*.py`) is English only, with its texts in the code.
- A fixed bug gets a test.

## CI and releases

- `tests.yml` runs on pull requests, not on branch pushes; a job runs only when its code changed, and a release runs all of them.
- Tests of the desktop program are Windows only: add no macOS or Linux test jobs, and a failure that only happens there needs no work.
- `android.yml` builds the APK on Ubuntu and starts it in an emulator, only for pull requests that touch `android/`. The APK is an artifact of that run, not part of a release.
- `origin` is `Demonad112/Jarvis-2.0`; `upstream` is read-only. Pass `--repo Demonad112/Jarvis-2.0` to `gh`.
- **Every change merged to `main` publishes a release**, except `*.md`, `docs/` and `LICENSE`. That includes a change to `android/` alone. The version comes from `pyproject.toml` if it was raised, otherwise the patch number goes up. Publishing needs the `RELEASE_TOKEN` repository secret.
- `requirements.txt` (used by `setup.py` and CI) and `pyproject.toml` must name the same packages for the same systems; only version limits may differ.

## Further reading

`docs/ARCHITECTURE.md`, `docs/development.md`, `docs/modernization/DECISIONS.md` (why the design is as it is). Handoff notes go at the top of `HANDOFF.md`.

`docs/claude-plugin/jarvis-expert/` is the source of the `jarvis-expert` Claude Code plugin: notes on this repository and `scripts/scan.py` (`impact` tells whether a branch publishes a release, `drift` what the notes miss). It is not a JARVIS plugin.
