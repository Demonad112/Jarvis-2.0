# How the run works

Written 2026-12-29 for the Duet channel, which coordinates from here on. The session that did it before has stopped. Its subagents are replaced by separate parallel tasks. The plan is `docs/plans/assistant-plan.md`; its "Approved" list wins over its text, and this file wins over both.

## The user's rules

- One pull request per batch, into `claude/awesome-mendel-pkt2mw`. No other target: GitHub's tests run only there and on `main`.
- Merge nothing. Do not fix, wait for or watch GitHub checks; that happens in another chat. Note each result once at the end.
- No API key, no model setup, no real accounts. The user does the live test, the merges and the release.
- Never: `main`, `upstream`, force-push, keys, `.env`, chats, memory, spending, deleting releases, weakening or skipping tests.
- All nine recommendations of section 9 are accepted. Mail reading (4.2) and projects (3.5) stay switched off until the user turns them on. 6.4 is left out.
- Unclear: the smallest sensible choice, and note it. Risky: leave it and list it for the user.

## Branches

`claude/ap-batch-1` (PR 13) is in `claude/ap-batch-2` (PR 15), that is in `claude/ap-batch-3` (PR 16), and that in `claude/ap-batch-4` (PR 17), which holds all that is built. Batch 5 starts from batch 4, so the last one holds everything. PR 14 goes from the collection branch to `main`: the user's last step, which publishes the release. Other `claude/ap-*` branches are finished parts; `claude/ap-gF` is empty.

## Batches

| Batch | Tasks in parallel | Needs | State |
|---|---|---|---|
| 3 | A: 3.4 and 4.3 · B: 5.2 · C: 2.2 · D: rest of 2.1 | - | Built, PR 16; "done when" is a live test |
| 4 | A: 4.2 · B: 5.4 · C: 2.3 | 5.4 needs 5.2; 2.3 needs 2.1 | Built, PR 17; "done when" is a live test, the look is approved |
| 5 | A: 6.1 · B: 6.2 | - | Not started, waits for the user's word |

What only the user can show for batch 3 (points 13 to 17; batch 4: points 18 to 20) in `docs/plans/assistant-plan-state.md`:

| Item | Shown by tests or measured here | Live test |
|---|---|---|
| 2.1 | Quick actions still appear; pictures of all states | Idle load on the laptop, the look, the clipboard on real Windows |
| 2.2 | Same tool list; start about 31 % shorter in the cloud (median of 20: 1.09 s to 0.75 s) | 30 % on the laptop |
| 3.4 | The card appears without a model and names a source that fails | 10 of 10 days match real sources, within 10 s; the look |
| 4.3 | On time and never for a cancelled event, with a made-up calendar | 10 of 10 real events, a real mailbox |
| 5.2 | A step counts only with its tool's own `status=done` | 18 of 20 of the task set, 0 claimed but not done |

The coordinator starts the tasks, reads every diff, merges the task branches into the batch branch, runs the full Python suite and, if Rust changed, clippy and `cargo test` once, pushes, opens the pull request and starts the next batch.

## Notes for the items left

- **6.1:** off by default. The trial on real speakers is the user's; without it the item is "built, not proven".
- **6.2:** runs on GitHub, started by hand, with a made-up model. Never on the user's laptop.

## Known gaps in what is built

- 3.1: only the Rust window shows cards; no line in the user guide.
- 3.2: no docs, no "add" button on the page, reminders set earlier are not items.
- 1.2: no test through the whole receive loop. A local pipeline still makes the voice for silent answers.
- 1.4: counts at paid prices also with a free key. 1.6: its sentence test is skipped where espeak-ng is missing, as on GitHub.
- PR 15 on Windows: `in_low_resource_mode_nothing_is_scheduled` fails (`assistant.rs`, last assertion). Probable cause, not proven: the runner has animations turned off, so the pointer is not followed there either. For the fixing chat.
- 2.1: the clipboard listener has not run on real Windows. The pictures lack the fonts and the glass of Windows, and the test that draws them runs only by hand, because it needs a graphics driver.
- 2.2: "From start to ready" in JARVIS can be up to a second off on Linux; Windows was not checked.
- 3.4, 4.3: the field names come from Google's reference only. The filter for secrets works by patterns. The previous window has no cards for meetings or the evening.
- 5.2: a tool that reports no status always reads "not confirmed". The previous window shows the steps only as log lines.
- `tests/test_stop.py::test_the_screen_tools_can_be_stopped` failed once when the test files ran in another order (`ImportError: module plugins.screen_agent not in sys.modules`), on the state of batch 2. In the normal order it passes. The cause is not known.
- 4.2: no `agents/mail.md`, the calendar is not read, only Google's own Gmail connection works. A stranger's mail could get another stranger's mail sorted as ignorable; the card names only the first six of these.
- 5.4: only the program in front is compared, not the document in it. A password that is an ordinary word cannot be recognised, so the question shows the whole text. Clicks at fixed screen positions cannot be saved.
- 2.3: the previous window keeps its old look and English boards; the network and electricity boards are still English. Drawn on Linux only.
- The file tool can write anywhere in the home folder, so also a skill file, without the question that saving a chore asks. Older than batch 4.
- Also only in another order of the test files: `test_reminders_that_are_not_the_alarm_of_an_item` in `tests/test_day_brief.py` after `test_live_session.py` or `test_mail_ahead.py` (`module 'actions' has no attribute 'reminder'`), and 10 tests in `tests/test_monochrome_theme.py` in one split.
- The message format stays at `MINOR = 16` until the release; `main` has 15.
