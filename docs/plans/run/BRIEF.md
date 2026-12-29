# Worker brief
You build the item(s) named in your prompt from /home/user/Jarvis-2.0/docs/plans/assistant-plan.md, then stop. Read first: runs/2026-12-29-assistant-plan/PLAN.md (in /home/user/Jarvis-2.0), the item, the "approved with these changes" list, the matching gap in section 3, and CLAUDE.md. Line numbers in the plan are hints; check the code. If the plan is wrong about the code, say so and build what fulfils the intent.

Rules
- Work ONLY in your own git worktree (path given). Never edit, checkout or commit in /home/user/Jarvis-2.0 itself. Commit on your branch; do NOT push, open PRs or merge: the coordinator does.
- The approval gate, Stop everything and asking rules stay. Never weaken, skip or delete a test to get green. If an existing test asserts behaviour the plan deliberately changes, adapt it and name it in your report.
- New switches go in settings (jarvis_core/settings.py; the Qt window reads the same config keys). People-facing text in locales/ui en, ru AND uz: real translations. No provider/model request except through core.gemini. OS questions only in core/system/. Time limits on network and programs. New tool: entry in core/tool_policy.py and tools/tool_requests.py.
- After changing core/ipc/messages.py run `python -m core.ipc.rust`. Update docs/user-guide.md (and ARCHITECTURE/DECISIONS if a design decision was made) briefly. Match the surrounding code style; no needless abstractions, no comments that narrate.
- No keys, no network model calls. Tests use fakes and an injected clock, not long sleeps.
- No model names or AI identifiers in commits except the given trailer lines.
- Ask nothing. Try a failing step 3 times, then report the exact error. Never work around a denial.

Commands (from your worktree root)
S=/tmp/claude-0/s/811896031459/scratchpad; PY=$S/venv/bin/python
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 $PY -m pytest -p no:cacheprovider -q tests/<files>
$PY -m tools.i18n_coverage --strict ; $PY -m core.ipc.rust --check
cd desktop && CARGO_TARGET_DIR=$S/target cargo fmt --check && ... cargo clippy --locked --all-targets -- -D warnings && ... cargo test --locked   (only if desktop/ or core/ipc changed)
Before reporting run ONLY the test files that cover your change (find them with grep), prefixed with 'xvfb-run -a'. Do not run the full suite: the coordinator does that once per batch. Other workers edit other parts of the repo at the same time, so keep edits to shared files (main.py, settings.py, locales, user-guide) small and local.

Commit trailer (end of each message, after a blank line):
Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_019gtuk6vpmLEniVEfarU5va

Report (15 lines or fewer)
Item / done, partly or failed / commits / files changed / exact check commands with result lines / each "Done when" part: proven by which test, or needs live test / choices made / gaps and errors.

Time: aim to report within 25 minutes. One commit per item. Up to 9 other workers are building other items from the same starting point; keep to your files and make shared edits small. The machine has 4 cores: run only the tests you need, and give cargo its own target dir named after your worktree ($S/target-<worktree>), only if you change Rust.
