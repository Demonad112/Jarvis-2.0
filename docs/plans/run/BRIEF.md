# Brief for a task

Build the items named in your prompt from `docs/plans/assistant-plan.md`, then stop. Read first: `CLAUDE.md`, `docs/plans/run/PLAN.md`, the item, and its gap in section 3. Line numbers in the plan are old: check the code. Where the plan is wrong about it, say so and build what it is meant to do.

- Work in your own checkout, on `claude/ap-<item>`, started from the batch branch named in your prompt. Push only that branch. Open no pull request and merge nothing.
- The approval gate, Stop everything and the asking rules stay. Never weaken, skip or delete a test. A test of behaviour that the plan changes may be adapted; name it.
- New switches go into `jarvis_core/settings.py`. Texts in English, Russian and Uzbek, really translated. Model calls only through `core.gemini`. Questions about the system only in `core/system/`. A new tool needs an entry in `core/tool_policy.py` and `tools/tool_requests.py`.
- After a change to `core/ipc/messages.py`: `python -m core.ipc.rust`. A new nested type must be added to the list in `core/ipc/rust.py`. Leave `MINOR` at 16.
- No keys, accounts or model calls. Tests use stand-ins and a clock of their own.
- Others work at the same time: keep edits to `main.py`, `settings.py`, `locales/` and the user guide small.
- Ask nothing. After 3 failed tries report the exact error. Never work around a refusal.

## Setup on Linux

```bash
apt-get update && apt-get install -y libegl1 libpulse0 libva-drm2 xvfb
apt-get install -y libxkbcommon-dev libxkbcommon-x11-dev  # only if you build desktop/
uv venv --python 3.14 .venv
VIRTUAL_ENV=.venv uv pip install -r requirements.txt
```

Qt needs `libegl1` to load, and `libpulse0` and `libva-drm2` for video. `xvfb` gives `tests/test_computer_control_coordinates.py` a screen; the window itself is drawn without one. The Rust window links the two `-dev` libraries.

## Checks

```bash
QT_QPA_PLATFORM=offscreen xvfb-run -a .venv/bin/python -m pytest -q tests/<your files>
.venv/bin/python -m tools.i18n_coverage --strict
.venv/bin/python -m core.ipc.rust --check
cd desktop && cargo fmt --check && cargo clippy --locked --all-targets -- -D warnings && cargo test --locked
```

The last line only if `desktop/` or `core/ipc/` changed. The first Rust build takes minutes: on a shared machine one at a time. The full Python suite is the coordinator's (about 3 minutes; expect 0 failures).

## Report, 15 lines at most

Item and whether it is done, partly done or failed · branch and commits · files · each check with its result line · every "Done when": which test proves it, or "live test" · choices · gaps and exact errors.
