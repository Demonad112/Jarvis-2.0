# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Python 3.12–3.14 (3.14 is used for releases). Commands are PowerShell, run from the repository root with the venv's Python.

```powershell
# Install dependencies, Playwright browsers and the `jarvis` command
.\.venv\Scripts\python.exe setup.py

# Run
.\.venv\Scripts\python.exe main.py            # previous window (Qt)
.\.venv\Scripts\python.exe -m jarvis_core     # core only, in the terminal; cannot approve actions
.\.venv\Scripts\python.exe main.py doctor     # environment check

# Tests
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe -m pytest -q tests/test_tool_policy.py             # one file
.\.venv\Scripts\python.exe -m pytest -q tests/test_tool_policy.py -k "name"   # one test

# Checks
.\.venv\Scripts\python.exe -m tools.i18n_coverage --strict   # en/ru/uz text coverage; CI runs this
.\.venv\Scripts\python.exe -m core.ipc.rust --check          # generated Rust message types are current

# Look changes: render the Qt centrepiece and colours to PNG (see design/LOOK.md)
.\.venv\Scripts\python.exe design\preview_look.py --low
```

No Python linter or formatter is configured.

On a local PC, run one pytest at a time (overlapping runs can fail on the shared temp folder) and only the files that cover your change; the full suite takes many minutes on a slow machine, so leave it to CI. This limit is for local machines only: cloud runs may run as many as they like.

The new window is a Rust workspace in `desktop/`. It needs the `.venv` too, because it starts the Python core:

```powershell
cargo run --release --manifest-path desktop/Cargo.toml -p jarvis-desktop
cd desktop; cargo fmt --check; cargo clippy --locked --all-targets -- -D warnings; cargo test --locked
```

Close any running JARVIS first: one profile allows one instance.

## User data

- From source, `.env` is created with `DEBUG=true`, which puts the profile **inside this checkout**: `config/api_keys.json` (all settings, not only keys), `memory/`, `databases/`, `logs/` and so on. These are git-ignored and hold real keys and chats.
- Installed builds use `%LOCALAPPDATA%\JARVIS-data` instead, so the two do not share settings.
- To run the app without touching real data, set `$env:JARVIS_PROFILE_DIR = "$env:TEMP\jarvis-try"`.
- `tests/conftest.py` already gives tests a temporary profile, removes API keys from the environment and blocks the network.
- Always take paths from `core/runtime_paths.py`, and read or save settings through `memory/config_manager.py`.

## Architecture

JARVIS is two programs: a **window** that draws, and a Python **core** that listens, talks to the model and runs tools.

- **Assembly:** `main.py` (`JarvisLive`) puts the core together: tool declarations, the live session, audio and dispatch. `jarvis_core/` runs the same core without Qt.
- **Interface boundary:** the core only knows `core/ui_port.py` (`UiPort`). The Qt window implements it in the same process (`gui/app/main_window.py`, about 20,000 lines; `ui.py` only re-exports it). The Rust window (`desktop/crates/app`) is a separate process that starts the core with `--connect`. The core must keep working with Qt uninstalled; CI tests this.
- **IPC:** `core/ipc/messages.py` is the only source of the message types. After changing it, run `python -m core.ipc.rust` to regenerate `desktop/crates/protocol/src/generated.rs` and `tests/examples.json` beside it. Never edit those by hand.
- **Settings and setup for the Rust window** are defined in the core (`jarvis_core/settings*.py`, `setup.py`) and only drawn by the window. The Qt window has its own settings pages, listed in `gui/settings/registry.py`.
- **Models:** either Gemini Live (`core/live_session.py`) or a pipeline of speech recognition, model and voice (`providers/`). Tools and plugins that need a model call go through `core.gemini` (`text`, `as_json`, `call`), never their own client: it adds timeouts, model fallback and the user's chosen provider.
- **Qt binding:** `core/qt` selects PyQt6 (default) or PySide6 (`QT_API=pyside6`).

### Tool calls

Every tool goes through one gate, `core/tool_gateway.py`: `authorise()` returns a permit, and `execute()` runs exactly that call once.

- `core/tool_policy.py` decides allow, ask or deny. Operation risk is declared there, and a tool it does not know is HIGH, so a new tool usually needs an entry. `confirmed=true` style arguments from the model are ignored.
- `core/confirm.py` asks the person, and `core/trust.py` holds session-limited approvals.
- Running an action or plugin without a permit raises `NotAuthorised`.
- Some tools ask for themselves with better wording; the docstring of `tool_policy.py` lists them.

### Adding a tool

| Kind | Where | Contract |
|---|---|---|
| Action (built in) | `actions/*.py` | `TOOL` dict with `name`, `description`, `parameters`, `handler`; discovered automatically |
| Plugin (optional) | `plugins/*.py`, from `plugins/_template.py` | `PLUGIN` dict and `run()`; add it to `docs/plugins.md`, which a test compares with the code |
| Connected app | `core/connected_apps/` | An adapter or an MCP server; see `docs/connected_apps.md` |
| Skill (instructions only) | `skills/<name>/SKILL.md` | Text the model reads through `use_skill`; the user's own live in the profile |

With the short list of tools (`core/tool_search.py`, off by default) a new tool is only found by search; add a request for it to `tools/tool_requests.py`, which a test checks.

Files starting with `_` are helpers, not tools. Bundled plugins run in-process unless they set `PLUGIN["isolation"] = "process"`; plugins added by the user always run in a separate process.

## House rules

- Only `core/system/` may ask which operating system this is.
- No model requests from window code.
- Network requests and external programs need a time limit.
- Text for people goes into `locales/ui/` in English, Russian and Uzbek. Only the Qt window (`gui/`, without `gui/stage*.py`) is in English alone, with its texts in the code.
- A fixed bug gets a test.

## CI and releases

- `tests.yml` runs on pull requests, not on branch pushes. On a pull request, a test job runs only when its code changed; a release runs all of them. Everything is tested on Windows only: add no macOS or Linux test jobs, and a failure that only happens there needs no work.
- `origin` is `Demonad112/Jarvis-2.0`; `upstream` is read-only. Pass `--repo Demonad112/Jarvis-2.0` to `gh`.
- **Every change merged to `main` publishes a release**, except changes to documents only (`*.md`, `docs/`, `LICENSE`). The version comes from `pyproject.toml` if it was raised, otherwise the patch number goes up.
- Dependencies are listed in both `requirements.txt` (used by `setup.py` and CI) and `pyproject.toml`. Both must name the same packages for the same systems (`tests/test_requirements.py`); only the version limits can differ.

## Further reading

`docs/ARCHITECTURE.md` (overview and approval table), `docs/development.md`, and `docs/modernization/DECISIONS.md` (the reasons behind design decisions).
