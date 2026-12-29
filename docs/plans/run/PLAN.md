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

`claude/ap-batch-1` (PR 13) is in `claude/ap-batch-2` (PR 15), which holds all that is built. Batch 3 starts from `claude/ap-batch-2`, batch 4 from batch 3, and so on, so the last one holds everything. PR 14 goes from the collection branch to `main`: the user's last step, which publishes the release. Other `claude/ap-*` branches are finished parts; `claude/ap-gF` is empty.

## Batches

| Batch | Tasks in parallel | Needs |
|---|---|---|
| 3 | A: 3.4 and 4.3 · B: 5.2 · C: 2.2 · D: rest of 2.1 | - |
| 4 | A: 4.2 · B: 5.4 · C: 2.3 | 5.4 needs 5.2; 2.3 needs 2.1 |
| 5 | A: 6.1 · B: 6.2 | - |

The coordinator starts the tasks, reads every diff, merges the task branches into the batch branch, runs the full Python suite and, if Rust changed, clippy and `cargo test` once, pushes, opens the pull request and starts the next batch.

## Notes for the items left

- **Rest of 2.1:** `desktop/crates/app/src/copied.rs` looks at the clipboard every 250 ms. On Windows let the system report changes (`platform.rs`); keep looking elsewhere. Also missing: a test that quick actions still appear, and pictures of the states.
- **3.4:** goes where `_send_startup_briefing` in `main.py` is. 1.8 added `get_brief_options` / `save_brief_options` (news, extra) and `routines` changes them by words: keep both working. Use `core.cards.add`, `core.open_items.listing`, `core.stopped_at.stopped_at`. A source that fails is named. It must appear without a model.
- **4.3:** a card from the event, one mail search and open items; same new file `core/day_brief.py`.
- **5.2:** the list gives no permission: every step goes through `core/tool_gateway.py`. A step is done only by `status=done` of a tool result that ran for it, never by what the model says; no status means unverified. One retry. After a restart it is offered, not run; a step that was running is unknown (`core/running.py`). Stop ends it.
- **2.2:** `isolated_plugin_declaration` reads a description without running the plugin. Same tool list name by name, same switches, isolation and approval. Loading must be safe from several threads, because tools run beside the conversation (`core/tool_lanes.py`). Measure before and after.
- **4.2:** the reader may only use the reading tools named in `core/tool_policy.py` (`_GOOGLE_READS`). No web, no sending, deleting or running. Ten hostile mails as tests. Off by default. `core.day_meter.over_limit()` pauses it.
- **5.4:** text, not a program; no secrets saved; risky steps ask each time.
- **2.3:** the look of the cards (`quiet_card` in `assistant.rs`) has not been seen by anybody yet.
- **6.1:** off by default. The trial on real speakers is the user's; without it the item is "built, not proven".
- **6.2:** runs on GitHub, started by hand, with a made-up model. Never on the user's laptop.

## Known gaps in what is built

- 3.1: only the Rust window shows cards; no line in the user guide.
- 3.2: no docs, no "add" button on the page, reminders set earlier are not items.
- 1.2: no test through the whole receive loop. A local pipeline still makes the voice for silent answers.
- 1.4: counts at paid prices also with a free key. 1.6: its sentence test is skipped where espeak-ng is missing, as on GitHub.
- PR 15 on Windows: `in_low_resource_mode_nothing_is_scheduled` fails (`assistant.rs`, last assertion). Probable cause, not proven: the runner has animations turned off, so the pointer is not followed there either. For the fixing chat.
- The message format stays at `MINOR = 16` until the release; `main` has 15.
