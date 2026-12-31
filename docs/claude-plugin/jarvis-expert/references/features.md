# Features and abilities

Of the Windows program. The phone app has its own, smaller set: `scan.py android`.

What JARVIS can do, grouped by what a person wants. Exact arguments: `scan.py tool NAME`. The full live list: `scan.py tools`. Plugins can be switched off and may need a device, account or program.

## Work on the computer

| Ability | Tool | Notes |
|---|---|---|
| Open programs, files, media | `open_app` | Answers `started`, confirms later; `core/installed_apps.py` and `core/appidentity.py` find what was meant |
| Windows of a program: snap, focus, monitor, per-app volume, close all others | `window_control` | |
| Volume, brightness, dark mode, Wi-Fi, lock, restart, shutdown, shortcuts | `computer_settings` | Restart, shutdown, Wi-Fi always ask |
| Mouse, keyboard, close a program | `computer_control` | |
| A task of several steps on screen | `screen_agent` | Also `show_me` (teaches) and handing work to ChatGPT, Claude and others |
| Look at screen or camera | `screen_process`, `close_camera` | Images go to the model |
| Browser: open, read, click, fill | `browser_control` | Playwright with the person's own browser |
| Files and folders | `file_controller`, `desktop_control` | Delete goes to the trash and asks |
| Tidy a folder | `file_controller` `tidy_preview`, then `tidy_apply` | Shows every move, asks once, one undo also after a restart |
| Several steps in one request | `work_list` | Kept and checked by code; a finished one can be saved and done again |
| "What did you just do, did it work?" | `action_history` | From the record of tool calls: names and outcomes, no contents |
| Work on a given file: PDF, Word, Excel, image, audio, video, archive | `file_processor` | Also saved lectures |
| Make an Excel file from a description | `excel_writer` | Saved to the Desktop |
| Write projects and code | `dev_agent`, `code_helper`, `workspace_files` | Projects open inside the Qt editor |
| Clear one-step requests without a model: volume, media, brightness, time, apps, lock | `core/instant_commands.py` | On by default. Typed always; spoken only in the pipeline, not with Gemini Live |
| Take back the last change | `undo` | Only JARVIS's own changes |

## Know and explain

`web_search` (search, news, research, price, compare), `weather_report`, `explain_visually` (lessons), `quiz`, `spaced_repetition` (SM-2 cards), `document_review`, `video_summarizer`, `trading_agent` (information only), `flight_finder`, `shop_assistant` (never pays), `build_guide` (looks at real parts, draws wiring).

**Lessons** (`core/lessons/`): a text model writes the whole lesson as data; pictures come from Wikimedia Commons; the end of the voice is the clock. Only the new window shows them.

## Remember

- `save_memory`, `recall_memory`: facts by category; about 900 characters ride in the prompt, the rest is searched.
- `recall_conversation`: old conversations, off until the person switches it on, 90 days by default.
- Chats: kept separately, one resumable session each.
- `open_items`: promises and deadlines until the person marks them done; adding and closing asks. A reminder becomes one too.
- "Where was I?": `core/stopped_at.py`, one short note, no model.
- Current project (`core/projects.py`, off by default, Windows): window titles are compared here and forgotten.
- `event_countdown`, `shopping_list`, `obsidian_vault`.

## Later, repeated and in the background

| | Tool | Engine |
|---|---|---|
| Once at a time | `reminder` | The system's scheduler (Task Scheduler, launchd, systemd/at), so it comes when JARVIS is closed |
| Repeated, or once: say, prompt, task, or built in (briefing, check-in, system check) | `routines` | `core/routines/engine.py`, only while JARVIS runs; quiet hours |
| Long work | `task_engine`, `background_tasks` | `core/tasks/engine.py`: checkpoint after every round, time and round budgets, steer, finish early |
| Deep research | same, agent `researcher` | `core/tasks/research.py`: plan, investigate, review, write, verify; quotes are checked in code |
| Watch a topic daily | `manage_monitor` | `actions/background_monitor.py` |
| Focus timer | `pomodoro` | |

Agents are Markdown profiles in `agents/`; people can add their own in the profile.

**Presence** (`core/presence.py`): idle and lock signals only, no camera. Holds messages while away.
**First hello**, **clap greeting** and the spoken news brief (only if chosen): sent when a session opens, at most once per start, never after the person has already written.

**Quiet cards** (`core/cards.py`) wait for a pause, at most three an hour; a kind closed three times rests a week. A button's tool call goes through the gateway. Only the new window shows them.

| Card | When | Code |
|---|---|---|
| Plan of the day | Start, and each new day | `core/day_brief.py`, sources in `core/day_sources.py`; no model |
| Meeting | 10 minutes before | the same; no model |
| Evening | 18:00 | the same; the model is asked once for two facts, the person decides |
| Mail | 9:00 and 13:00, **off by default** | `core/mail_ahead.py`: a model without tools sorts; a draft only after a press |

**Speaking unasked** waits for a good moment (`core/moment.py`); small talk of its own is off by default.

**How I am doing** (`core/day_meter.py`): reply times, tools, tokens, cost against a monthly limit. Numbers only. `core/telemetry.py` keeps tokens, estimated cost and reply time of each turn in `logs/usage.jsonl` (on by default, no contents); `live_panels` shows it with `usage`.

## People and messages

`send_message` (WhatsApp, Telegram including Unigram, others; text or a file), `telegram_remote` (JARVIS by phone through a bot), `gmail_control`, `calendar_control`, `whatsapp_call`, `whatsapp_guard` (incoming calls; WhatsApp forbids automation, say so), `chat_takeover` (replies in the person's name, asks at each start), `notification_reader` (Windows).

## Show in windows

`live_panels` (system, weather, battery, usage), `disk_map`, `network_radar`, `network_intelligence` (needs Wireshark), `planet_watch` (globe, quakes, aircraft, ISS), `pc_electricity_cost`, `holo_desk`, `video_player`, `youtube_controller`, `arrange_my_windows`, `show_jarvis_settings`, `change_my_settings`.

Drawing differs: `live_panels` gives data that the new window draws itself (`core/panels.py`); the other boards are Qt widgets shown in `gui/stage.py`.

**Holo Desk**: camera picture with glass panels moved by hand, and 3D models from words (`plugins/_shapes.py`), exported as `.obj`.

## Hands, face, home, media

`gesture_control`, `auto_pause_eyes`, `face_activation` (PIN and optional face; an app lock, not a system login), `home_assistant` (Tuya light, despite its name), `printer_control` (Bambu Lab), `game_updater` (Steam, Epic), `media_downloader`.

## Ways to talk to it

Voice; typing; files by drop or paper clip; wake word; push to talk; double clap (even while closed); quick actions on copied text (new window, Windows); phone page; Telegram; a call-up key for the input line from any program (Windows, `jarvis_core/callup.py`); typed or spoken "stop everything". A typed message is answered in writing, a spoken one aloud.

**Quick actions** on copied text: nothing leaves the window before a press; what a password manager marks is not read.

## Extending without code

- **Skills**: a folder with `SKILL.md` (same form as Claude's). Shipped ones in `skills/`; own ones, and saved chores, in the profile. Text only: programs in the folder are never started.
- **Google**: Gmail and Calendar through Google's own servers, with a client the person makes once (`docs/google.md`). Never sends or deletes.
- **Connected apps**: native adapters (GitHub, Google Calendar, Telegram personal) in `core/connected_apps/adapters/`; one-press apps with browser sign-in in `jarvis_core/app_directory.py`; MCP templates in `core/connected_apps/catalog.py`; own http(s) servers. A tool that is not marked read-only asks.
- **Plugins**: `scan.py tools` shows the shipped ones; names and descriptions written for people are in `jarvis_core/shelf.py`.

## Easily confused

| Ask | Not |
|---|---|
| `system_status` = numbers in words | `live_panels` = a panel |
| `reminder` = one alarm by the system scheduler, once, also when JARVIS is closed | `routines` = repeated or once, only while JARVIS runs |
| `task_engine` = any long work | `background_tasks` = older, research only |
| `github_sentinel` = plugin, public data and local git | GitHub in connected apps = account with OAuth or token |
| `calendar_control`, `gmail_control` = older plugins with own Google key | Google's own connection, or the native Google Calendar, in connected apps |
| `open_items` = what is still owed | `work_list` = the steps of one request; `task_engine` = work in the background |
| `computer_settings` undo = Ctrl+Z in a program | `undo` = JARVIS's own change |
