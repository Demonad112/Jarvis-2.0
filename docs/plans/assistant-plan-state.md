# Assistant plan: state

Plan: [assistant-plan.md](assistant-plan.md) · Updated 2026-12-29 · **Being built**

## How it runs

- Item branches (`claude/ap-<item>`) merge when green into `claude/awesome-mendel-pkt2mw`.
- At the end one pull request goes from there to `main`, which publishes one release.
- Merged items are in the history of that branch: `git log --first-parent`.

## Limits that stay

- The approval gate, Stop everything, and asking before risky actions. Gemini is the default. Texts in English, Russian and Uzbek.
- On the user's laptop: one test or build at a time, no benchmarks or long runs, a throwaway `JARVIS_PROFILE_DIR`.
- Never read keys, `.env`, chats or memory. Never push to `upstream`.

## Left for the live test

Filled in with each item.
