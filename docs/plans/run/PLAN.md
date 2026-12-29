# Plan: JARVIS assistant plan
Run folder: this folder | Created 2026-12-29 | Worker mode: subagents (Sonnet, medium)
Full plan with approved changes: /home/user/Jarvis-2.0/docs/plans/assistant-plan.md

## Goal and done
Every item of phases 1-6 except 6.4 built, merged into claude/awesome-mendel-pkt2mw with green CI; then one PR to main merged when green, release published. User live-tests afterwards.
An item is done when its Tests are written and pass, and every part of its "Done when" that needs no key, account, laptop or human passes; the rest is listed for the live test.

## Never touch
Keys, .env, user chats/memory, upstream, main directly, other repos, existing releases. No force-push. No skipped/weakened tests. Unclear: smallest sensible choice, note it; risky: park.

## Approvals (this run only)
| Date | Action | Target | Limit |
|---|---|---|---|
| 2026-12-29 | commit, push, open PR | Demonad112/Jarvis-2.0, claude/ap-* and claude/awesome-mendel-pkt2mw | this plan only |
| 2026-12-29 | merge PR when green | same repo, own PRs of this run, #12; final PR to main | coordinator only |
| 2026-12-29 | all 9 recommendations of plan section 9 | | mail reading + projects default OFF |
| 2026-12-29 | one release at the end via merge to main | | one |

## Limits
2 workers, never on same source files (locale files: additive only). No token ceiling or deadline given.

## Handover (user, 2026-12-29)
When the coordinator's context passes 400k tokens (it may run on longer if quality is still good, but never past 450k): let running workers finish, push every branch, commit state to docs/plans/assistant-plan-state.md (this folder does not survive in a new container, so copy PLAN, BRIEF, state.json, REVIEW, FOR-USER content into that commit), then start one new Opus cloud session with create_session on the collection branch as the new coordinator. It uses Sonnet medium subagents under the same approvals. The old coordinator starts no more work after that.

## Faster mode (user asked for fewer checks and batches, 2026-12-29). Replaces the per-item PR and the 2-worker limit
- Up to 4 workers, each in its own worktree. Two may touch the same file in different places; the coordinator merges.
- Workers run only the test files covering their change. The coordinator reviews the diff, then runs the full Python suite (and cargo tests if Rust changed) ONCE per batch.
- One PR per batch (3-5 items) into the collection branch. Nobody waits for its checks: the next batch starts from the batch branch at once. The PR still merges only when green; a red check is fixed in the running batch.
- Not dropped: approval-gate tests, a test for each new behaviour, full Windows/Rust checks on the final PR before the release.

## No CI fixing, no merging (user, 2026-12-29). Replaces "merge when green" and the final merge to main
- Build every item, push every batch, open its PR, go on. Do not wait for, watch or fix GitHub checks. Do not subscribe to PR activity.
- The user bundles the PRs, has failures fixed in another chat, and merges to main. The coordinator merges NO further PR, not into the collection branch either.
- To make bundling easy the batches are stacked: each batch branch starts from the one before; every PR targets claude/awesome-mendel-pkt2mw (CI runs there). So the last batch PR contains everything.
- Workers' own tests must still pass before an item counts as built. The coordinator's one full local run per batch stays: breaks from combining items are fixed, anything else is recorded in the PR text and FOR-USER.md.
- End: record each PR's check result once in the handoff, with the names of failing jobs/tests, for the fixing chat.

## Deadline (user, 2026-12-29 ~17:45 UTC): finished within 2.5 hours, by 20:15 UTC
- Up to 10 workers, 1-2 related items each. 6.1 and 6.2 come last and are listed as not built if time runs out. 19:45: no new items; 20:15: everything built is pushed and handed over.

## Usage limit (user, 2026-12-29 ~17:35 UTC): about 45 % of the 5-hour allowance is left, it resets at 4:00 user time
- Finish the 10 running workers first. Then start only, in this order while usage lasts: 3.4+4.3, 5.2, 4.2, 5.4, 2.3. Not started before the reset: 6.1, 6.2.
- Every commit of every worker is pushed within minutes (push loop), so a stop loses little. After a stop: read state.json, list the branches claude/ap-*, continue.
- If the limit hits, resume after the reset from here; do not repeat what is merged into the batch branch.
- 17:39 UTC: user reports 59 % used (was 55 %). Started 5.2 (wF, ap-gF).
- CORRECTION: earlier figure was 41 % used; now 59 % (18 points in ~6 min). Stopped 5.2 (nothing kept). All workers told to commit and wrap up. No new items until the reset. Then: 5.2, 3.4+4.3, 4.2, 5.4, 2.3, 6.1, 6.2.
- PR 13 = batch 1 -> collection. PR 14 (made by the user's app) = collection branch -> main, the final bundle PR: create no other one. Unsubscribed from 13; do not act on CI.
