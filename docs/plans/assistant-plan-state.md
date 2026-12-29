# Assistant plan: state

Plan: [assistant-plan.md](assistant-plan.md) · Updated 2026-12-29 · **Batch 4 is built; batch 5 waits for the user's word**

## Progress

| State | Items |
|---|---|
| Built | 1.1 to 1.8, 2.1 to 2.3, 3.1 to 3.5, 4.1 to 4.3, 5.1 to 5.4, 6.3 |
| Not started | 6.1, 6.2 |
| Left out | 6.4, until the day meter shows a need |

"Built" means that code and tests are in. Where the plan's "Done when" needs the laptop, a real account or a person's eye, it is only met after the live test: for batch 3 and 4 see points 13 to 20 below.

6.3 found 70 % with a topic word and 20 % with the question as asked, below the 90 % set. A plan for a better local search comes next (ADR-013).

## How it runs

- The Duet channel coordinates, and each item is built in a task of its own. Next, when the user says so: `claude/ap-batch-5`, from `claude/relaxed-planck-ckca7g`.
- Items are collected in batch branches, each built on the one before: `claude/ap-batch-1` (PR 13), `claude/ap-batch-2` (PR 15), `claude/ap-batch-3` (PR 16), `claude/ap-batch-4` (PR 17), and so on. The last one holds everything.
- The user merges: the last batch into `claude/awesome-mendel-pkt2mw`, then PR 14 from there to `main`, which publishes one release.
- Failing GitHub checks are fixed in a chat of their own.
- The checks that failed on PR 15 to 17 are repaired in `claude/relaxed-planck-ckca7g` (PR 18), which holds batches 1 to 4. It goes into `claude/awesome-mendel-pkt2mw` in place of PR 17, and batch 5 (items 6.1 and 6.2) starts from it, not from `claude/ap-batch-4`. PR 15 and 16 stay red.
- Open: the Python tests on macOS once ran into the 30 minutes of their job (PR 15), and nothing said where. A run that hangs now ends by itself and prints the place (`tests/conftest.py`).
- How the run works, for whoever goes on: `docs/plans/run/`.

## Limits that stay

- The approval gate, Stop everything, and asking before risky actions. Gemini is the default. Texts in English, Russian and Uzbek.
- On the user's laptop: one test or build at a time, no benchmarks or long runs, a throwaway `JARVIS_PROFILE_DIR`.
- Never read keys, `.env`, chats or memory. Never push to `upstream`.

## Left for the live test

1. **Conversation:** ask for something slow, type meanwhile, and get an answer to that first. The result follows once. Stop ends it.
2. **`gemini-live-1`:** connects, uses tools, hears the end of a sentence with "Only speech leaves the microphone" on.
3. **Typed questions:** words appear while written, without sound; a spoken one gets a voice; a lesson still speaks.
4. **Settings to look at:** "My Gemini key is a paid one" (off at first), the monthly limit ($10), "Remarks of its own" (off), low-resource mode.
5. **Spending:** the page "How I am doing" against Google's own page after a few days.
6. **Frozen core:** wake the laptop from sleep; no restart may happen.
7. **Cards and open items:** promise something with a date, answer yes, see the card when it is due; the cards' look.
8. **Ctrl+Alt+J** from another program; "Where was I?" after a restart.
9. **Projects:** switch on, name two, go back and forth.
10. **Google sign-in:** `docs/google.md`. Then read a thread and make a draft in it.
11. **Tidy a folder** with test files, restart, undo.
12. **The twenty tasks:** `docs/plans/task-set.md`.
13. **Low-resource mode (2.1):** folded and at rest, the window uses 0.5% of one core or less on the laptop. Copy text in another program and the quick actions appear. Look at `docs/plans/run/pictures`; the state sign touches the right eye of the folded ball.
14. **Start (2.2):** the median of 5 starts to "ready" on the laptop, against "Load all plugins at the start" switched on. The plan asks for 30 % less.
15. **Plan and evening (3.4):** with a real Google calendar, the morning card shows within 10 s and matches the calendar and the open items on 10 days, also without a model. The evening card at 18:00 moves, reminds and drops.
16. **Meeting card (4.3):** ten minutes before, with the right people and last mail, for 10 events; none for a cancelled one.
17. **Work list (5.2):** a request with three or more steps, one of them failing; close JARVIS in the middle and continue. Then the twenty tasks: 18 done and 0 claimed but not done.
18. **Mail (4.2):** switch it on with Google's own Gmail connection. Sort 50 real mails yourself and compare: 0 missed that need an answer, 5 at most wrongly raised. Look at the card on Windows.
19. **Do that again (5.4):** save 3 real chores and repeat each 5 times; once with another program in front.
20. **One look (2.3), on Windows:** the glass over a bright wallpaper, the fonts, and a wide card near the edge of the screen, which may move the ball.
