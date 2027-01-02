# Handoff: focus session and demo board (Windows, 2027-01-01)

Section 2, last part, of the "selected changes" plan, which is complete with this. The merge publishes the one Windows release for PR 55, 57 and this one. Use is described in `docs/CLI.md`.

- One timer: `core/focus.py`. `plugins/pomodoro.py` only speaks and draws for it now; what the card starts has no breaks and makes no model request. A block is in `focus.json` while it runs. After a restart it goes on to the same end, without breaks; if the end passed meanwhile, also during sleep, it is told as missed and not counted. Daily totals are still in `pomodoro_state.json`.
- The start card: `jarvis_core/focus_card.py` writes every line, `_tell_focus` in `remote.py` sends it (event `focus`, IPC MINOR 19) when it changes, and looks again every 10 seconds while Development is on. The window counts no time. `Day.next_event` gives the calendar as it was read last, never a request.
- The shortcut: setting `focus_shortcut`, command `focus.open`, which names nothing; `JarvisLive._open_shortcut` takes what is saved through ToolGateway as `open_app`. That tool opens a folder now, but only one the person has named (`projects.own_folder`); no system says whether it was shown, so that is unverified.
- Receipts: `JarvisLive._do_here` runs a local command and tells the window its status (event `action`), again at the end of one that waited or started. Any other interface needs only a method `show_receipt`.
- The board: `desktop/crates/app/src/board.rs`, opened by `Desk::open_board`. It says "volume 30" or "volume 50" into the open chat like a typed message, so no command runs a tool. An answer without a receipt (instant commands switched off) is shown as not confirmed. Its orb moves although the preset keeps the rest still; it closes with Development, and `closing_the_board_ends_all_that_moves` proves that nothing of it is left.
- `windows.json` has the new windows; only these entries were made anew. The look checks (Linux or macOS) pass for them in three languages.
- Not verified: the real Surface. Calculator is not on the board, because opening a program is not checked reliably enough.

---

# Handoff: a code project on the Holo Desk (Windows, 2027-01-01)

"Show my project on the holo desk": files as dots, folders as clusters, pulled apart by hand. Use is described in `docs/user-guide.md`.

- `plugins/_code_map.py` reads (no Qt): `listed` (Git, else a walk with `code_checks.Protection`), one reader of import lines per language in `_READ`, one way to find the file in `_FIND`. A new language is an entry in both and in `LINKED`. Kotlin is shown without links on purpose: files of one package use each other without an import line, so links would be missing without a word.
- The readers are regular expressions and not `ast`, because `ast.parse` of `gui/app/main_window.py` holds up the desk's picture. A test compares them with `ast` on `plugins/`, `core/` and `tests/`.
- Nothing of the project is run: Git with `core.fsmonitor=false` and no outside diff; failing tests only from `.pytest_cache`. The result of another test program is not read yet.
- `plugins/_holo_project.py` draws. State: `open` (folder), `file`, `out` (where the pulled one is), `spread`. `_targets` says where everything belongs, `_change()` starts the glide from what was drawn last.
- New for every panel in `_holo_desk_core.py`: `grip(pt)` says what a pinch inside takes ("orbit", "pull" or the panel), then `pull` and `put_down`; `closer` is the wheel; `stretches` lets two hands inside pull apart what is shown and not size the panel. They replace the checks for `kind == "model"`.
- Which folder: a name from "Your projects", else `projects.current()`, else `projects.folder()`. The tool takes no path. A layout keeps the name only.
- Limits: 4000 files read, 1200 dots, 110 files of an open folder; the panel says when it shows fewer.
- Not verified: the real Surface and camera, above all whether a hand hits single files of a big folder, and how smooth it is there.

---

# Handoff: `jarvis dev`, the Development preset (Windows, 2027-01-01)

Section 2, first part, of the "selected changes" plan. The focus session and the demo board come next and build on it. Use is described in `docs/CLI.md`.

- Way of a start: `jarvis.cmd` puts the terminal's folder into `JARVIS_CALLED_FROM` -> `cli/app.py` takes it -> `cli/commands/development.py` starts `jarvis-desktop dev <folder>` -> `dev.rs` leaves the folder in `window-development.txt` before `once::claim`, so a window that runs already finds it when it is called. The lock is unchanged. `dev` is the one argument that `main.rs` does not hand to the core.
- `cli/command_install.py`: cmd goes on in a replaced script at its old byte. The new launcher therefore has the end of the script at the byte where the first one went on; keep `_first_windows_launcher` as it is.
- The preset: `memory/preset.py` (what is set, and the way back, in the settings file and in the same write), `core/development.py` (on, off, project). `_update_config` calls `keep_changes` after every write, so a setting that the person changes leaves the notes at once. Add a setting to the preset in `_WANTED` only.
- The project: `projects.for_folder`. In Development `projects.current()` is the chosen project. `projects.folder()`, where the `workspace_files` tool reads, does not follow it unless "Know the current project" is on: the folder is context and no permission.
- IPC MINOR 18: commands `development.enter`, `development.project`, `development.leave`; events `development` (one or none; after a snapshot without it the preset is off) and `microphone`, which is sent only while the preset is on.
- Microphone: the input stream stays open for the whole session, also muted and while push to talk waits; only between sessions or without a microphone is it closed (`JarvisLive._microphone`). The window says so. Releasing the input is not built.
- The Development view is `desktop/crates/app/src/assistant/development.rs`, `development_view`, under the line to type in. A card goes in there as a child, with its data in `DevelopmentInfo` (`_developing` in `jarvis_core/remote.py`) or an event of its own; a view on demand is a button there that opens a window through `desk.rs`.
- The preset stays on over an ordinary start of the compact window until it is left. The Qt window has no button for it, so its start ends it.
- Not verified: the real Surface, and the look of the view; no picture of it was made.

---

# Handoff: drafts, true answers to local commands, progress (Windows, 2027-01-01)

Part 1 of the "selected changes" plan, Windows only. `jarvis dev`, the focus session and the demo board come after it.

- Local commands: `instant_commands.dispatch` returns a `Receipt` (`status`, `text`). A command that matched is always answered there and never goes on to the model. Statuses: done, started, unverified, failed (core/outcome), pending, blocked. After an approval, `later` writes the end into the same chat. `volume_set` is unverified when the level read back is more than 2 points off.
- Who takes the typed text writes the "You:" line (`RemoteUi._send`, `ConsoleUi`, `_dispatch_text`, a card); `_on_text_command` never does.
- Before the first session the assistant's name was "JARVI    S", so an answer given offline was stored and shown as a remark. It is the saved name now.
- `why_not_now(text, chat)` of `UiEvents`: an interface asks before it writes the line down. The Rust window gets the reason as a refusal and puts the words back. The Qt window does not use it yet.
- Window: words that no core took, or that it never answered, come back as `Update::Unsent` and are never sent again by themselves. Into the line when it is empty, else beside it with "Put it into the line". Messages name their chat.
- New IPC state `connecting` (MINOR 17): the core says `CONNECTING` while it opens a session and while it waits to try again; before, that was "Thinking" and "Asleep". The window also shows Writing and, after an approval, Doing it.
- A typed message replaces the answer that Gemini Live is giving: its rest is neither shown nor stored (`_replaced` in main.py, until "interrupted" or "turn_complete"). Sound already queued still plays. A local model finishes its answer first, so nothing changes there.
- Typed replies need no new setting: `read_answers_aloud` "spoken" (default) is silent for typed text and aloud for speech; "never" is silent for both.
- Not verified: the real Surface. Check volume and time with Wi-Fi off, the look of Connecting and of the returned message, and a typed message during a spoken answer.

---

# Handoff: Android replies while they are written (2027-01-01)

- User: "add text-first streaming and optional playback" (selected-changes plan, Android parts 1 and 4). The Android part of that plan is complete with this.
- `Gemini.stream` uses `streamGenerateContent?alt=sse`. `readStreamedReply` returns only a reply that Gemini itself ended (`finishReason`), so `TurnLoop` never sees part of a call. Anything else is an `InterruptedReply`. The parts go back to Gemini as they came, thought signatures included. "Test and save" still uses `generateContent`.
- `Turns.draft` is the reply to the last request, `savedAs` the number of its saved line. Chat shows the draft until the list has that line, so the reply neither blinks nor appears twice. `Turns.write` ignores a turn that was stopped or replaced.
- Decided: an interrupted reply is not saved. It stays on the screen, marked, until the next request or another chat. After an action its outcome becomes the answer (`Answer.problem` holds the reason) and nobody listens again. At the length limit (2048 tokens) the text is saved with a note, since asking to go on works then.
- The HUD now shows the last request and its reply, and a smaller orb above them.
- The request is saved before the key is read, so it is no longer lost when the key cannot be read.
- Not verified: a real phone, and a real stream from Gemini; the tests use made-up streams in the format Google documents.

---

# Handoff: Android turns, Stop and local replies (2027-01-01)

- User: "Implement the attached Jarvis 2.0 selected-changes plan". This is its Android part 2 and 3; part 1 and 4 (text as Gemini writes it, partial results) come next.
- `Turns.kt` owns the running request: job, question, actions, `spoken` and follow-up. New work on a turn goes through `mustOwn`, `ask`, `carryOut` and `answer`, so that Stop or a newer request ends it. For streaming, keep the draft in `Turns` too and clear it in `stop()` and in the `finally` of `start()`.
- Stop before an action starts prevents it. An action that started runs to its end (`NonCancellable`), and its outcome goes to the notice and the chat. The 90 seconds now cover only the question; before, a slow approved action could be reported as expired although it ran.
- `send()` while a request runs replaces it. No button does this today: the chat's Send stays off while JARVIS works.
- `Answer.local` and the new column `Line.local` (database version 3) mark replies made on the phone; `makeSpeech` in `ReplySpeech.kt` never gives those to Gemini's or ElevenLabs' voice. An APK from before this change cannot open the updated database.
- Includes fc0fa9e (everyday wording offline, Look to talk switch on the HUD), which was not on `main` yet.
- Seen, not changed: when Android has no voice of its own, the caller's name of an incoming call is spoken by the chosen engine, which can be a cloud one (`IncomingCallPrompt` in `MainActivity.kt`).
- Not verified: a real phone.

---

# Handoff: jarvis-expert plugin in the repository (2026-12-31)

- `docs/claude-plugin/jarvis-expert/` (0.3.0) is now the source of the Claude Code plugin; under `docs/` so that a merge of it publishes no release. The copy on claude.ai is separate and must be uploaded again after a change.
- Notes compared with 730cf35: new `android.md`, Graphite marked finished, new hearing filters, instant commands, Voice ID, usage log, 30 voices.
- New in it: `scan.py android`, `scan.py impact`, optional defaults in `.claude/jarvis-expert.local.md`, and one note at a time by default.
- Found, not changed: a merge of `android/` alone publishes a Windows release (`release.yml` ignores only documents); `core/barge_in.py` is used by nothing; semantic memory is on but has no model files, so it does nothing.

---

# Handoff: untrusted markers, test and CI review (2026-12-31)

- PR 40 also fixes outside tool results that could pass as already marked (`core/tool_gateway.py`, tests in `tests/test_tool_gateway.py`).
- Removed: CI triggers for branches that no longer exist, one duplicate compile test, the tracked `.pytest-profile/` file.
- Open: on 9fb6cfa the Python 3.12 job (run 52963819660) ended with exit 1 at 44% and named no test. efcc50a passed 3.12 and 3.14. Cause unknown.
- Removed (user: "Yes"): the two tests that never ran on the Windows-only CI, in `test_ipc_gateway.py` and `test_trust.py`.

---

# Handoff: release workflow restored (2026-12-31)

- `.github/workflows/release.yml` is back as in `ccf9f6c^` (user: "Restore release workflow"); `release.yml.txt` is removed. In effect once PR 40 is merged.
- Open: the run of 2026-12-31 11:26 UTC failed in "Publish" because the `RELEASE_TOKEN` secret was not configured. Without it the next release fails the same way.
- With `github.token`, the run before it got HTTP 403 on creating the release. Latest release: v2.0.12.

---

# Handoff: Graphite look of the Qt window (2026-12-31)

- Goal: the look in `design/graphite/` replaces the present one in `gui/`; no change in behaviour. The plan has phases 0 to 9 and was approved by the user on 2026-12-30.
- Pull requests: one for phase 0, the next one for phase 1 (user: "Merge on green and start phase 1 in the next"). That replaces the plan's single pull request. Every merge publishes a release, so a phase must leave the window complete.
- Phase 0: the Style and Showcase fault is fixed, fonts, icons and the specification are in the repository, `design/preview_window.py` and `preview_look.py --time` exist.
- Phase 1: the sphere is `gui/components/sphere.py` (with `ground.py` for the grid), since phase 3 the default centrepiece. In a cloud container at 640x650 it takes 4.7 ms (95%: 5.2) at scale 1 and 7.5 ms (8.1) at 1.5; Helix takes 4.1 and 5.4. Nothing of the plan's drop list was needed.
- Phase 2: the Graphite palette, the type scale and the settings step are in (`gui/themes/`, `migrate_qt_look` in `memory/config_manager.py`). An accent changes ice only; the default accent is `#8ccbdb` and is never written to the config. Words use the `_TEXT` tokens everywhere, so they can be read with every accent.
- The user said on 2026-12-30 to start phase 2 without the laptop measurement (`design\preview_look.py --time`; limit at scale 1: median 8 ms, 95% 12 ms, at most 1.3 times Helix). It is still open.
- Phase 3: `HudCanvas` stands on the bare ground without a card and draws the sphere by default; Helix, Orbital and Reactor stay in the Style list. Name, state chip, sound bars and hint are the same for all four. The falling digits are gone. `hud_style: helix` becomes `graphite` once. With push-to-talk on, the listening hint names the keys to hold (`HudCanvas.talk_keys`), because the microphone is closed until then; that text is not in the specification. In a cloud container at 640x650 the sphere takes 3.7 ms while listening (95%: 3.9) at scale 1, Helix 3.1; inside the window at 798x716 4.0 ms (4.3). Not verified: a real Windows PC.
- Phase 4: the System tab holds four rings in a square, the load history and the system details, all in `gui/panels/system_monitor/widgets.py`. The temperature is a row in the details instead of a fifth ring, and keeps its orange and red. Network and disk traffic never turn orange or red, because their full scale is only a reference. The history keeps memory as a dashed grey line, so the average is in the tooltip. Advanced telemetry appears from 580px (before: 480), with its two charts one above the other. LIVE TELEMETRY and REFRESH 2S are gone.
- Different from the specification in phase 4: "Active threads" and "Latency" have no source and are left out; logical processors, processes, system and user are there instead. `design\preview_window.py --left 330` sets the width of the panel.
- A style sheet without a selector on a panel takes the background from the tooltips inside it. Name the widget in the rule, as `SystemBody` does.
- Phases 0 to 4 are on `main` (#23, #25).
- Phase 5: header, footer and side panels. `gui/components/panel.py` holds their parts (`SidePanel`, `PanelTabs`, `Tag`, `ShortLabel`, `IconButton`). The header names the core, the connection with the provider, the goal of the chat, the time and the chosen microphone; everything that shows or hides a part is in the View menu. The side panels are 330px wide (from 260 and 300), and `_wider_side_panels` drops the saved `main` and `root` widths once. The default window is 1440x860.
- Phase 6: conversation and message field. Requests stand right and answers left, without bubbles; copy and delete are small marks under them. A failed answer has the word Error and a colour. The computer-control pill (`ModePill`), Interrupt and Stop everything stand below every tab; Interrupt turns red while JARVIS thinks or speaks. The message field holds mute, a + menu (File, Set a goal, Lecture recordings), lecture recording and send. Goal, screenshot and file are chips above it. At 1440x810 the load history and the detail rows give way a little, so every row is in view.
- Phases 5 and 6 share one pull request with a commit each (user, 2026-12-31: "Merge 5 and 6 together"). Merged in #29.
- Different from the specification in phases 5 and 6: the window buttons stand on the right, as on Windows; no network icon, no "Voice session · Agent ready" line and no weather chip, because nothing real stands behind them; no author line in the footer, because the user took that credit out in #24; the date stands under the time; Interrupt has a button of its own beside Stop everything; the goal is shown as written.
- User, 2026-12-31: "Remove the light theme. And remove any language not English from this." This took the place of phase 8 of the plan and was merged with them (#28, inside #29).
- Dark only: `gui/themes/tokens.py` has one palette (`_DARK`). The registry value `appearance/theme` of earlier versions is no longer read and is left there; the theme of the Rust window is another setting (`look`) and did not change.
- English only: the texts of `gui/` stand in the code, `gui/i18n.py` only fills placeholders. The saved `ui_language` belongs to the Rust window; the Qt window neither reads nor writes it, and `core.i18n.keep_to("en")` in `main.py` keeps the core's texts there in English. What JARVIS speaks still follows the saved language (`i18n.saved()` in `core/briefing.py`). 451 texts that only the Qt window had are out of the three catalogs, and `tools.i18n_coverage` reads only `gui/stage*.py`, which the Rust window shows.
- Phase 9: the `_tr()` helpers, `translator=` arguments, `gui/i18n.py` and `SetupOverlay` are gone; texts in `gui/` are plain strings, with `.format()` where they have placeholders. 98 catalog entries that nothing used are out of the three catalogs. Before removing an entry, note that some are looked up at run time in another casing: `plugins/_disk_map_core.py` asks for `kind.capitalize()` ("Code & dev", "Other"). `docs/images/window.png` is the final picture. Release before this phase: v2.0.8 (phases 5 to 7).
- Releases: v2.0.9 holds phase 9 (#31), v2.0.10 the restart text (#32), v2.0.11 the panels and the lock (#33). The release run for #34 (52904471586) was cancelled before it started, so that removal is in no release yet; the next code merge includes it.
- User, 2026-12-30: skip the Windows check again; leave the seven windows as they are for now; do not publish a release just for #34.
- After phase 9: the task, reminder, context and activity panels and the lock have the Graphite look (`controls_qss()` on each panel; `tests/test_graphite_panels.py`; `preview_screens.py activity tasks reminders lock`). `_apply_design_system` had been taking the outlines off every button on these panels; it now skips them. Task rows were cut in half: a list row's margin and outline must be added to its size hint. Not verified: a real Windows PC.
- The text "I had to start again. ..." is inside `translations` in all three catalogs. `tests/test_i18n.py` fails for a text beside `translations`, and for a literal text of the core that `en.json` lacks.
- `tests/test_theme_manager.py` straight before `tests/test_cursor_assistant_ui.py` can crash in Qt (`test_controls_drawer_...`), also on `main` before this change. In the usual order it does not.
- Tests run on Windows only since #23 (user: "Remove mac and Linux needing to have anything done from this entirely going forward"). The code for macOS and Linux stays, untested. `changes`, CodeQL and `publish` still use Ubuntu machines, but test nothing there. That made Windows with Python 3.12 a new combination; its clock `time.monotonic()` moves only every 15.6 ms, so a test must not compare it with an exact wait (`tests/test_frozen_core.py`).
- Phase 7: menus, questions, the command palette, the settings pages and the setup. One style sheet, `gui/components/controls.py`, serves the controls in all of them; the main window hands it to every message and input box (`dialog_qss`). `design/preview_screens.py` draws them. The user approved its merge on green, after #27 and #28 (2026-12-31).
- Phase 7 leaves these in the older shape, with the new fonts, colours and corners only: remote key, clipboard, quick actions, screen region, quiz, results and camera. The task, reminder, context and activity panels and the lock were restyled after phase 9 (below).
- User, 2026-12-31: remove the mini orb, the toasts and `_build_quick_drawer`, with their helpers and icons, because nothing opened them. All ten buttons of the quick drawer are in Settings or the command palette. News such as "Lecture recording saved" stays a message box. `design/graphite/` still describes `MiniOrb` and `Toast`; that is the specification, not the window.
- Different from the specification in phase 7: menus have square corners, because a rounded popup needs a see-through window, which has turned light grey on Windows before; Connect buttons in Connected Apps are plain, because three would be accent buttons at once.
- For the user to check on Windows: a real conversation through all four states, double click to mute, low-resource mode, 150% scaling, the push-to-talk hint, the left panel at rest and under load, dragging and resizing the window by its header, the View menu, a lecture recording, and a file dropped on the window.
- `qt_look` in the config counts the finished steps of `_QT_LOOK_STEPS`; add new steps at the end. 
- Still the old look after phase 6, for phase 7: menus, dialogs, Settings, the tabs and tables of the panel at the bottom, and the pages Activity, Explorer, Context and Tasks inside their new frames. (Activity, Context and Tasks are done since; Explorer is not.)
- "Resting" (asleep, starting, idle) is not in the specification: a dim ice core without a ring or a hint.
- Not verified: painting time on the user's laptop; the window on a real Windows PC.

---

# Handoff: JARVIS, approval fixes and first CI runs (2026-12-29)

## Goal
Get the merged work proven on GitHub (tests green, a release published), then land PR 11. Done: PR 11's checks pass and it is merged, and `gh release list` shows a release.

## Decisions made
- Everything goes to `Demonad112/Jarvis-2.0`, never `upstream` (user, earlier; in memory).
- Gemini stays the provider. Asked about NVIDIA ("keep both"), the user chose "Change nothing".
- One test or build job at a time; the full suite is left to GitHub Actions (user, 2026-12-29; saved to memory and `~/.claude/CLAUDE.md`).
- The open question about `telegram_remote` `start` not asking for confirmation: user said "disregard this". Do not raise it again.

## Standing approvals
- "merge 9" and "merge 10" (user, 2026-12-29). Both done. Neither covers PR 11.
- Auto-fix is on in the app for this session's PRs: fix what its events report, commit, push to the PR branch. It does not cover merging.

Approvals apply to this job only. Ask again for anything not listed.

## Current state
- the local checkout, branch `claude/tool-safety-fixes`, head `6357b23`, pushed and level with origin.
- Uncommitted: `.claude/` (local settings and a worktree; leave it out) and this `HANDOFF.md`.
- Worktree: `.claude/worktrees/secrets-history` on `claude/secret-filter-action-history` (not from this session).
- PR 9 and PR 10 merged. PR 11 open, no longer a draft: https://github.com/Demonad112/Jarvis-2.0/pull/11
- On GitHub still running or queued: Release on `main` (run 52560812383), PR 11 Tests (run 52561551059).
- Still running here: the targeted tests (task b1q0bddsi), no output yet. It ends with this session or may be abandoned.
- The app has auto-archive on close turned on for this session.

## Verified
- GitHub now runs this repo's workflows. Proof: `gh run list` shows Tests, Release and CodeQL runs since PR 10.
- CodeQL passed on PR 11. Proof: `gh pr checks 11`.
- No release exists. Proof: `gh release list` printed nothing.
- Translation coverage passed after the ru/uz repair. Proof: `tools.i18n_coverage --strict`, all missing=0.
- `gemini-2.5-flash` returns 404 for this key, `gemini-3.5-flash` hit a 5-a-minute free limit, `gemini-3.5-flash-lite` answered one tool request. Proof: single requests run in this session.

## Unverified
- The approval fixes (`f0421d7`), including `tests/test_tool_review_fixes.py`: never run to completion. Check PR 11's Tests run.
- Shorter tool list: the repaired check (`5f11bd1`) now runs. One run on `gemini-3.5-flash-lite`: full list 24 of 30 right, short list 19 of 30, 2 unanswered in each (server errors), so formally undecided. The short list did clearly worse; leave it off. The check exits 2 while any request is unanswered.
- The code merged in PR 9 has Windows test failures. The user's own run (on the fix branch with then-uncommitted fixes, while another pytest run overlapped) showed many `F` and three `E`, then crashed with `PermissionError` on the pytest temp folder, so no names were printed. Check the Windows job of the Release run on `main`.
- A voice session with the shorter prompt from PR 3 has not been tried.

## Later the same day (replaces the run states and test notes above)
- The user said: "stop all these checks and fix this to only run when the code is changed for that test". All unfinished GitHub runs were cancelled, including the Release on `main` (run 52560812383), so there is still no release. The user then chose "Restart release"; run 52560812383 was restarted and was queued at that point.
- PR 11 gained two commits, pushed with `[skip ci]`: the `Permit` slots fix (the first fix broke every tool call) and path filters in `tests.yml` and `codeql.yml`. No GitHub run has exercised either.
- Last local result: the targeted files had 2 failures after the slots fix; both stand-ins were corrected and their files pass (25 tests). The full suite has not been run.

## Blockers
- None. A release depends on the tests passing on `main`.

## Next command
Run in the local checkout:

```powershell
gh run list --repo Demonad112/Jarvis-2.0 --limit 8
```
Expected result: the state of the Release run on `main` and the Tests run for PR 11. For a failed run, `gh run view` with its id and `--log-failed` names the failing tests.

## Update, 2026-12-29 about 16:45 UTC (replaces everything above on PR 11, runs and tests)
- PR 11 is merged (`fe8bed9`). `claude/tool-safety-fixes` has nothing that `main` lacks; `claude/secret-filter-action-history` is merged too and its worktree is clean.
- Release run 52560812383 (`526db40`, before PR 11): every test job passed, Windows included; the installer was still building. Run 52563700993 (`fe8bed9`, with PR 11) waits behind it. No release exists yet.
- PR 11's code: 11 covering test files run here, 234 passed, 1 skipped. The full suite has not run on it; run 52563700993 will do that.
- The `PermissionError` at the end of local pytest runs came from a broken link, `pytest-current` in the pytest temp folder. It was deleted on 2026-12-29; a normal pytest run now exits cleanly, without `--basetemp`.
