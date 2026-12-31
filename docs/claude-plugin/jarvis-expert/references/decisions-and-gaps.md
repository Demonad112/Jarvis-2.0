# Decisions and known gaps

Titles and status of every decision: `scan.py adr`. Full text: `docs/modernization/DECISIONS.md`. Every repaired bug with its test: `docs/modernization/MIGRATION_STATUS.md` (B1 to B102 when this was written). Search both before "fixing" something odd: it is often on purpose.

## Decisions that shape daily work

| Rule | Why | ADR |
|---|---|---|
| One Python monolith plus one window; no microservices | One person, one machine | 001 |
| Core without Qt first | Nothing else could connect to it | 002, 022 |
| Pipe or socket, no localhost HTTP | Web pages and other users could reach a port | 004 |
| One policy for all tools; unknown = asks | 49 plugins used to skip the checks | 005 |
| Risk levels and narrow trust | Too many questions teach people to stop reading | 011 |
| Redesign, not a port of the Qt window | | 012, 015 |
| Memory stays JSON with word search | No measured problem | 013 |
| Gemini Live first, others behind one shape | | 018 |
| Settings and lists are data from the core | A new plugin or setting needs no Rust | 021, 025 |
| Lessons are data; the voice is the clock | Estimated times drift | 023, 035 |
| A closed list of settings JARVIS may change | A web page could at worst change a colour | 029 |
| The window updates, not the core | A broken core must not block its repair | 040 |
| Data beside the program folder | The installer deletes its folder | 040 |
| Short tool list built, but off | A model chose clearly worse with it: 19 of 30 right against 24 | 042 |
| This computer only, no server | A second engine and a server to keep safe, for one person | 043 |
| Tools run beside the conversation | A slow tool froze it and lost its result | 044 |

**Superseded or set aside:** Slint (003, 008 still "proposed" although GPUI Kit is used); joined-points orb and "no glass" (027, 038 replaced them); fast live control of the screen (017, 020); free drawings in lessons (035); a separate media channel (016) is designed but not built.

`PRODUCT.md`, `PHASE_2_PLAN.md` and the older parts of `ROADMAP.md` describe plans. Where they differ from the code or from a later ADR, the code and the later ADR hold.

## The assistant plan

`docs/plans/assistant-plan.md` (approved, with its evidence) and `docs/plans/assistant-plan-state.md` (what is built, what waits). Everything but 6.1, 6.2 and 6.4 is built and merged (PR 14).

- **Built is not proven.** The state file lists 20 points for a live test with real accounts, voices and the laptop. Do not call one of these features tried because its tests pass.
- Not started, and only on the user's word: 6.1 talking over JARVIS, 6.2 the eight-hour day. Left out: 6.4 typed chat on a text model.
- Section 8 of the plan lists what the user agreed **not** to build, such as sending mail by itself. Name it when a request touches it. Its line about the Qt look is overtaken by Graphite, approved later and now built.
- `docs/plans/run/PLAN.md` lists the known gaps of each item. Its branch and pull request steps are done: do not follow them again.

## Known gaps

From the project's own documents; confirm in the code before relying on one.

- `plugins/telegram_remote.py` `start` does not ask. The user has closed this question; do not raise it again.
- Shipped plugins run inside the core with all rights; isolation of added plugins is no full sandbox.
- Built but without effect: `core/barge_in.py` (nothing uses it) and `memory/semantic_index.py` (no model files are shipped or downloaded).
- The Android app has no signed release and no update path; its APK is only a CI artifact. A merge of it alone still publishes a Windows release.
- Never tried for real: sign-in of the one-press apps, lessons with a real model, handing work to another assistant, Holo Desk with real hands.
- macOS and Linux are no longer tested: Qt window only, from source; tray, global stop and call-up keys, known window places, current project, session trust and quick actions are Windows only. Wayland forbids reading and controlling other windows.
- The network and electricity boards still have English texts; the globe, build guide and Holo Desk keep their own look.
- Document review is only a text in the new window. Cursor assistant, editor, terminal and developer page exist only in Qt.
- Every tool schema is sent with every session: about 25,700 tokens at 73 tools; the short list takes about 7,500 but stays off (ADR-042). Measure with `tools/tool_list_size.py`.
- `main.py` still holds sound, reading answers and the prompt; `gui/app/main_window.py` is one huge file.
- Licence: the project is MIT, but PyQt6 and piper-tts are GPL (ADR-007, undecided).
- The installer is unsigned, so Windows warns.
- `gemini-live-1` is an opt-in experiment. A real conversation with it, with the shorter prompt and with tools running beside it is still to be tried.

## Good next steps, in the project's own direction

The live test of the plan; a better local memory search (6.3 missed its goal); a short tool list that chooses as well as the full one; plugin boards as data or in Rust; the remaining Qt-only functions; a session with visible start and end for screen control; signing the installer. Check `docs/modernization/ROADMAP.md` for what is ticked.
