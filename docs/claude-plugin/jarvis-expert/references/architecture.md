# Architecture

## Shape

One modular Python **core** (hears, thinks through a model, speaks, runs tools) and one **window** (draws, takes input). Two windows exist and never run together on one profile:

| | New window | Previous window |
|---|---|---|
| Code | Rust, `desktop/crates/app/` (GPUI Kit) | Python Qt, `gui/app/main_window.py` |
| Process | Its own; starts the core as a child | The same process as the core |
| Implements `UiPort` through | `jarvis_core/remote.py::RemoteUi` over IPC | `gui/app/main_window.py::JarvisUI` |
| Started by | The Windows installer, or `cargo run` | `jarvis` / `main.py` from source, `jarvis classic` |
| Status | Where new work goes | No new features, but it has the Graphite look (see `ui-qt-window.md`); default on macOS and Linux |

`jarvis_core/console.py::ConsoleUi` is a terminal; `RemoteUi` extends it. It cannot approve anything.

The core must never know which one it has. It may only use what `core/ui_port.py::UiPort` declares. CI holds a conversation with Qt uninstalled.

The phone app in `android/` is a separate program without this core: `android.md`.

## Three ways in

- `main.py::main`: smoke test flag, `SingleInstance`, settings migrations, `JarvisUI`, then `JarvisLive.run()` in a daemon thread `jarvis-live` with its own asyncio loop, Qt main loop on the main thread.
- `jarvis_core/__main__.py`: no Qt. Plain = terminal. `--connect` = serve a window: reads one JSON line `{endpoint, secret, pid}` from stdin, plus `resume` (chat, muted, locked) after a restart, keeps stdin open, ends when it closes. Exit codes: 0 ended, 2 not set up, 3 already running, 4 the person asked JARVIS to go (the window then closes too instead of restarting it), 64 wrong call.
- `cli/app.py`: the `jarvis` command (`doctor`, `cli install`, `clap …`, `classic`), dispatched before any GUI or AI import.

With `--connect` the conversation runs on a side thread and the **main thread is kept free for Qt** (`core/guithread.py`), because plugins with their own boards and the video player still need it. Qt starts only when something draws.

## JarvisLive, the assembly

`main.py::JarvisLive` owns everything; about 4,700 lines and still the largest knot. `__init__` in order: wire UI callbacks → cards, work lists, `Day` and `Mail` → `EngineChoice` and `LiveSession` → presence, routines → tool gateway → supervisor, monitors → situation sources → `discover_actions` → `safe_discover_plugins` → plugin startup hooks → wake word, push to talk.

`run()`: task engine → bind `core/confirm.py` to the UI → register stoppers → audio device prefetch → dashboard object (not listening yet) → `LiveSession.run()` until shutdown → orderly teardown.

`session_opened()` starts the six tasks that *are* the conversation; if one fails the session ends:

`watch_requests`, `watch_answers`, `_send_realtime`, `_listen_audio`, `_receive_audio`, `_play_audio`

Everything else goes through `core/supervisor.py::Supervisor` (retry after 5, 15, 60, then 300 s; one message per failure, none repeated within an hour) and can never end the conversation. `core/monitors.py::Monitors.jobs` lists the periodic jobs (routines, presence, cards, computer health, watched topics, own remarks, held messages).

## One turn, end to end

1. Sound (16 kHz mono in) or text reaches the session. Typed text goes through `JarvisLive._on_text_command`: lock check → "stop everything" phrase (never reaches the model) → instant command, if it is one (`core/instant_commands.py`, never reaches the model) → `trust.begin_request()` → language hint → asleep check → queue if the chat's session is not open → send, with the time of day.
2. `_receive_audio` reads Live-shaped events: audio (24 kHz out), transcripts, tool calls, resumption handles, turn end.
3. A batch of tool calls goes to `core/tool_lanes.py::ToolRunner` and the loop **goes on listening** (ADR-044). Mouse, keyboard and screen tools share one lane, the others a second. Each call: `_execute_tool` → `ToolGateway.authorise` → `execute` (worker threads) → secrets hidden → `FunctionResponse`. After 8 s, or when the person types or speaks, the model is told "still running" and the result follows as a message. After Stop or a lock the thread runs on; only its result is dropped.
4. `_play_audio` writes sound, drives the level and mouth shapes, and times the echo tail, during which only JARVIS's own sound is filtered out.
5. `turn_complete` closes the turn; lines go to `core/chat_store.py`. Before that `UiPort.show_partial` sends the words as they are written.

Flags worth knowing in `JarvisLive`: `_stopped` (blocks every tool until the person asks again), `_interrupted` (drops audio until the turn ends).

## What the model is told

`_build_config` is rebuilt for every connection. Order of the system instruction: current situation (`core/situation.py`) → date and time → identity, address, personality, length → background task routing → project folder → lecture recordings → where the person stopped → skills list → memory → `core/promt.txt` (spelled that way) → this chat's transcript, only when no resumption handle exists.

`core/promt.txt` has `{assistant_name}`, `{platform}`, `{capabilities}`, `{limits}` filled at run time. Keep it short: routing rules belong in the tool's own description, not in the prompt. `{capabilities}` holds tool names only; the descriptions are in the declarations.

Tools offered = inline + actions + enabled plugins + connected-app tools (`mcp_…`), minus what the operating system (`core/system/capabilities.py`) or the engine cannot do. With the short list (`core/tool_search.py`, off by default, ADR-042) only everyday tools are declared and the others found with `find_tools` and called with `use_tool`, which the gateway sees as the real tool.

Bundled plugins are only *described* at the start, from a cache (`core/plugin_descriptions.py`), and their file runs at first use or a minute later. Those with `on_app_start` or `PLUGIN["load_at_start"]` load at once. So import errors of a plugin can show late.

## Process and thread map

| Where | What |
|---|---|
| Main thread | Qt loop, or `guithread.serve` |
| `jarvis-live` | asyncio loop: session, audio, monitors |
| Worker threads | Every tool run, `gemini` side calls, panels (`panel-<key>`), lessons, `ipc-writer` |
| Child processes | User plugins (`core/plugin_isolation.py`), stdio MCP servers, TShark, Playwright |
| Detached | Clap listener (`cli/commands/clap_listener.py`), only while JARVIS is closed |

UI methods may be called from any thread; the implementation moves the work to its own. Never call into the asyncio loop directly from a tool: use `player.request_say(...)`.

## The IPC line

`core/ipc/messages.py` defines every message (pydantic, `extra="forbid"`, strict, frozen). `python -m core.ipc.rust` writes the Rust side. Transport is a named pipe restricted to this user, or a 0600 Unix socket; never a TCP port. Frames are length-prefixed JSON with `kind` command / ok / error / event, plus `seq`.

- First message `Hello` with the secret; then a full `Snapshot`; then events. A reconnect simply starts again.
- The core sends a sign of life every 5 s from the conversation's own loop. After 20 s of silence the window says so, after 40 s it starts the core again with the same chat. A tool that was running is reported as unknown and never repeated (`core/running.py`).
- Levels are latest-wins. Everything else is kept in order; a client that stops reading is disconnected. The last 50 notices are kept for the next window.
- A higher MINOR only adds. A breaking change raises MAJOR.
- **There is deliberately no command that runs a tool, and none may be added.**

## Dependency directions

`plugins`, `actions` → `core`, `memory`. Window → core only by callbacks or IPC. `jarvis_core/settings.py` is plain data, so both an IPC window and a test can use it. Only `core/system/` may test which OS this is; `tests/test_system_checks.py` lists the old exceptions and may only shrink.

## Phone

JARVIS runs on this computer only; the server half was removed (ADR-043).

- `dashboard/server.py`: FastAPI page for a phone in the same network; listens only after the person connects a phone; HTTPS with an own certificate.
- `plugins/telegram_remote.py`: outbound polling, chat allowlist; can approve LOW and MEDIUM only.
