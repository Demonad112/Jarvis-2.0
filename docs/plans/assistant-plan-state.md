# Assistant plan: state

Plan: [assistant-plan.md](assistant-plan.md) · Updated 2026-12-29 · **Being built, coordinated by the Duet channel**

## Progress

| State | Items |
|---|---|
| Built | 1.1 to 1.8, 3.1, 3.2, 3.3, 3.5, 4.1, 5.1, 5.3, 6.3 |
| Partly | 2.1: the clipboard is still looked at 4 times a second; a test and pictures are missing |
| Not started | 2.2, 2.3, 3.4, 4.2, 4.3, 5.2, 5.4, 6.1, 6.2 |
| Left out | 6.4, until the day meter shows a need |

6.3 found 70 % with a topic word and 20 % with the question as asked, below the 90 % set. A plan for a better local search comes next (ADR-013).

## How it runs

- The Duet channel coordinates, and each item is built in a task of its own. Next: `claude/ap-batch-3`, from `claude/ap-batch-2`.
- Items are collected in batch branches, each built on the one before: `claude/ap-batch-1` (PR 13), `claude/ap-batch-2` (PR 15), and so on. The last one holds everything.
- The user merges: the last batch into `claude/awesome-mendel-pkt2mw`, then PR 14 from there to `main`, which publishes one release.
- Failing GitHub checks are fixed in a chat of their own.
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
