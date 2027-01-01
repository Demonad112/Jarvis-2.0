# Data and settings

**Private:** `config/api_keys.json`, `.env`, `memory/*.json`, `logs/`, chats and task results hold real keys and conversations. In a source checkout they lie inside the repository folder (git-ignored). Do not read, print or copy them; ask for the one fact that is needed.

## Which profile

`core/runtime_paths.py::PATHS` is the only source of paths. `core/paths.py` answers the same for plugins.

| Run | Data |
|---|---|
| Source, `DEBUG=true` in `.env` (made at the first run) | The checkout itself |
| Source, `DEBUG=false` | `<base>/profiles/development` |
| Installed on Windows | `%LOCALAPPDATA%\JARVIS-data` (the program is in `%LOCALAPPDATA%\JARVIS`, which the installer owns and deletes) |
| Portable | `<base>/profiles/portable` |
| `JARVIS_PROFILE_DIR=<path>` | That folder, empty at first, nothing copied in |
| `JARVIS_PROFILE=<name>` / `shared` | `<base>/profiles/<name>` / `<base>` |

Base: `%LOCALAPPDATA%\JARVIS-data`, `~/Library/Application Support/JARVIS`, `~/.local/share/JARVIS`.

So **a source run and an installed JARVIS have different settings, keys and chats**. "My setting is gone" is usually that.

One JARVIS per profile (`core/instance_lock.py`).

## What is where

| Folder | |
|---|---|
| `config/` | `api_keys.json` = **all settings**, not only keys; `voiceprint.json` (Voice ID, no recordings); `ui_chats.json` = chats; open items, work lists, cards, where the person stopped; clap listener |
| `memory/` | `long_term.json`, conversation transcripts by day |
| `databases/` | `routines.json`, reminders, `day_meter.json`, journals of tidied folders |
| `tasks/` | One JSON per task, workspaces, reports |
| `logs/` | `jarvis.log`, `approvals.jsonl`, `tool_calls.jsonl`, `usage.jsonl`, `clap_listener.log` |
| `plugins/`, `skills/`, `agents/` | Added by the person |
| `cache/`, `lectures/`, `updates/` | |

## Reading and saving settings

Through `memory/config_manager.py` only: a getter with a default and a checking `save_…` per setting. Below it, `core/user_data.py` locks across processes and replaces atomically. Never open the JSON yourself, and never write a whole dictionary back.

- `update_settings`, `update_config` patch keys; unknown keys are kept.
- `subscribe_config_changes` tells listeners the names that changed.
- `CONFIG_SCHEMA_VERSION` is 1; there is no schema of the whole file.
- Per plugin: `get_plugin_config(namespace)`, `get_plugin_setting(namespace, key, default)`.
- Two old keys switch the plugin system; off in either is off.

## Secrets

`core/config_secrets.py` → `core/secretstore.py`: DPAPI on Windows; elsewhere a key kept by the OS (`core/oskey.py`). Model keys are protected, and so are passwords and tokens of plugins: a field counts as secret by its name or when the plugin declares it as `password`. Older plain ones are sealed at the next start. A protected value opens only for the same user on the same computer.

## Memory

- `memory/memory_manager.py`: categories identity, preferences, projects, relationships, wishes, notes; values up to 380 characters; about 900 characters go into the prompt, plus an index of other keys under `[ALSO REMEMBERED]`. `long_term.json` is the only truth (ADR-013). Search is by words; `memory/semantic_index.py` adds a local vector cache that can be rebuilt. Its setting is on, but **without model files in the profile it does nothing** and nothing downloads them.
- The search found 70 % with a topic word and 20 % with the question as asked, below the 90 % that was set (`docs/plans/assistant-plan-state.md`).
- `memory/conversations.py`: transcripts, off by default, 90 days.
- `core/chat_store.py`: chats for the windows. Deleting a chat does not delete memory, and the reverse.

## Languages

Interface texts: `locales/ui/en.json`, `ru.json`, `uz.json`; the **English phrase is the key**. Use `core/i18n.py::t` in the core, `_t` in `jarvis_core/setting.py`, `words.rs` in Rust. The Qt window is English only, with its texts in the code; only `gui/stage*.py` is translated, because the Rust window shows it. Unknown phrases fall back to English without an error, so run the coverage tool. It finds damaged texts everywhere but untranslated ones only in `gui/stage*.py`; for settings of the new window `tests/test_settings_list.py` does it. What JARVIS speaks is decided by the model from the person's last message, not by this setting.

## Adding a setting

1. Getter and saver in `memory/config_manager.py` with default and check.
2. `jarvis_core/settings.py`: one `_toggle`, `_choice`, `_text` or `_number` in the right group; `confirm=` if it lowers safety or deletes.
3. If it belongs in the Qt window too: `gui/settings/registry.py` and its page.
4. Text in three languages.
5. Only if harmless and undone by one sentence: `jarvis_core/own.py`, and the `setting` text of `change_my_settings` in `main.py`.
6. Tests: `tests/test_settings_list.py` or `tests/test_settings_more.py`.

Rust needs no change unless it is a new kind of control.
