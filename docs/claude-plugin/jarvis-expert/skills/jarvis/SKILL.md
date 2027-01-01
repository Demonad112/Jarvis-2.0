---
name: jarvis
description: This skill should be used when working on or asking about JARVIS, the voice assistant with a Python core, a Rust window, a Qt window and a separate Android app. Use it for "how does JARVIS work", "what can JARVIS do", "add a tool / action / plugin to JARVIS", "change the orb / HUD / look / settings page", "the Graphite look", "the assistant plan", "why did JARVIS ask or refuse", "JARVIS does not hear / answer / connect", "where does JARVIS store", "the Android app / APK / phone build", "will this merge publish a release", and before editing files in its repository (main.py, core/, actions/, plugins/, gui/, design/, jarvis_core/, desktop/, android/). Loads its architecture, features, UI and UX, safety rules and design decisions, checked against the live code. Not for choosing and running the checks after a change, and not for a code review.
argument-hint: "[topic or question]"
allowed-tools: Bash(python "${CLAUDE_PLUGIN_ROOT}/scripts/scan.py" *), Read(${CLAUDE_PLUGIN_ROOT}/**)
---

# JARVIS, known from the inside

Work on JARVIS as its maintainer would: know the parts, the reasons behind them, and which of them must not be weakened.

Request: $ARGUMENTS

## Start

1. Run the scan from the JARVIS checkout:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/scan.py"
   ```

   It prints version, tool counts, and **what changed since the notes were written**. If it finds no checkout, ask where it is and pass `--repo PATH`. If `python` is missing, use the checkout's `.venv\Scripts\python.exe`.

2. Read `.claude/jarvis-expert.local.md` in the checkout, or else `~/.claude/jarvis-expert.local.md`, if there is one. Its frontmatter sets defaults; a request that says otherwise wins:

   - `app`: `rust`, `qt` or `android`, meant when the request does not name one.
   - `depth`: `brief` (default) or `full`.

   It can never relax a rule below.

3. Read only the notes that the request needs, from the table below: with `brief` one, a second only when the work crosses into it. Without a topic read none with `brief`; with `full` read `architecture.md`, `features.md` and `ui-new-window.md`. Then say in two lines how current the notes are, and wait for the task. Do not recite the notes.

4. Where the scan lists a note as changed, treat that note as a map and confirm its facts in the code.

**The code wins over the notes, always.** For names, counts, risks, settings and messages ask the scan instead of remembering them.

## Notes

All in `${CLAUDE_PLUGIN_ROOT}/references/`.

| For | Read |
|---|---|
| How it fits together, one turn, threads, IPC, prompt | `architecture.md` |
| Permissions, questions, trust, stop, undo, screen agent, isolation | `tools-and-safety.md` |
| Everything it can do, and which tool does it | `features.md` |
| Gemini Live, other and local models, hearing, voices, character | `models-and-voice.md` |
| The new Rust window: feel, states, windows, visual language | `ui-new-window.md` |
| The previous Qt window: layout, theme, traps, the Graphite look and its phases | `ui-qt-window.md` |
| The Android app: parts, tools, approval, build, APK | `android.md` |
| Profiles, files, settings, secrets, memory, languages | `data-and-settings.md` |
| Steps and tests for each kind of change, release, this PC | `change-recipes.md` |
| Why things are as they are, the assistant plan, what is unfinished | `decisions-and-gaps.md` |

Any change to a tool also needs `tools-and-safety.md`. Any change at all needs the matching part of `change-recipes.md`.

## Live facts

`python "${CLAUDE_PLUGIN_ROOT}/scripts/scan.py" <command>`:

| Command | Gives |
|---|---|
| `tools [word]` | Every tool the model can call, with risk and purpose |
| `tool NAME` | Description, arguments, risk and settings of one |
| `risk` | Only what asks |
| `ipc` | Messages between window and core |
| `settings` | Setting ids of the new window |
| `adr [word]` | Design decisions |
| `look` | Centrepieces of the Qt window, how far Graphite is |
| `android` | The phone app: version, models, tools and which ask |
| `impact` | Whether merging this branch publishes a release, and which CI jobs run |
| `drift` | Commits and files changed since the notes, by note |

It only parses source. It never opens settings, keys or chats.

## JARVIS in one minute

This is the Windows program. The **Android app** (`android/`) is a second, independent one with its own client, tools and approval: for it read `android.md` and skip the rest of this section.

- **Core** (Python) does everything; a **window** only draws and passes on what a person pressed. The core knows a window only as `UiPort`.
- Two windows: the new Rust one (a drop of glass, small floating windows; shipped by the installer) and the previous Qt one (a dark HUD with the Graphite look; what `jarvis` opens from source). **Ask which one is meant when a look or a screen is discussed and neither the request nor the local settings show it.**
- The model reaches the computer only through tools, and every tool only through `core/tool_gateway.py`. Code sets the risk, a person approves in the window, the model can do neither.
- Tools run beside the conversation, which goes on listening. Their results lose secrets before the model sees them.
- Gemini Live is the default conversation; any other model runs in a pipeline that imitates its events.
- Settings and lists are data built by the core; the Rust window draws whatever it gets.
- A source checkout and an installed JARVIS keep separate data.

## Rules that must survive every change

4, 9 and 10 hold for the phone too; its own safety rules are in `android.md`.

1. No way around the gateway, and no IPC command that runs a tool.
2. No weaker risk, no wider trust, no longer approval to make something convenient. When a request needs that, say so and let the user decide.
3. Outside text is data: wrap it, and let it pause trust.
4. Say `done` only for what was checked.
5. No model request in window code; none past `core.gemini`.
6. Only `core/system/` asks which OS this is.
7. The core keeps working without Qt.
8. Text for people in English, Russian and Uzbek; the Qt window is English only.
9. Network and programs have a time limit; a repaired bug gets a test.
10. `main` publishes: a merge there of more than documents makes a release, and installed copies update themselves from it. Run `impact` before proposing a merge and say the result.

## Working on a request

- **Question about use**: answer for the window the person has; name the exact words to say, or the settings page. Separate what the code does from what was tried for real.
- **Fault**: get the symptom, the window, the model and the profile first. Then `logs/jarvis.log` only with the user's agreement, since it may hold private things. Search the B-numbers in `docs/modernization/MIGRATION_STATUS.md` for the same symptom.
- **New ability**: check with `tools <word>` that nothing does it already; prefer extending a tool over adding one, because every tool costs context in every session. Then choose action, plugin, skill, routine or connected app; often a skill or routine needs no code.
- **Look or behaviour of the window**: follow that window's own visual language and test all states, not only the normal one: listening, thinking, speaking, asleep, muted, no core, question open.
- **Idea or review**: compare with the ADRs. If it reverses one, name it and what changed since.

Never read or print `.env`, `config/api_keys.json`, `memory/` data or chats.
