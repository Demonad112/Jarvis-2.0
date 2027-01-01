# Tools and safety

The part to be most careful with. Current names and risks: `scan.py tools`, `scan.py risk`, `scan.py tool NAME`.

## The one door

```
model → JarvisLive._execute_tool
        → ToolGateway.authorise(name, args, caller)  → Permit | Answer(unknown, invalid, blocked, denied, pending)
        → ToolGateway.execute(permit)                → runs once, exactly these arguments
```

`core/tool_gateway.py` always does: resolve → normalise arguments to the schema (a private copy; "5" becomes 5, the unreadable is refused) → identify caller and what its channel may reach → decide → confirm → execute → record in `logs/tool_calls.jsonl` (argument names, never values).

Why it cannot be bypassed: the action registry, plugin registry, connected apps and the mouse/keyboard code call `claim()` or `may_act()` themselves. Without a matching permit they raise `NotAuthorised`. So tests and new code that call a handler through its registry need a permit: see `tests/through_gateway.py`.

| Helper | For |
|---|---|
| `core/tool_gateway.py::nested` | A tool that uses another. The inner tool's rules still apply; it is refused if it would ask, unless that tool **and action** are listed in `core/tool_policy.py::USES` |
| `core/tool_gateway.py::lease` | Tools that go on after returning (screen agent, chat takeover); settings are read again before each step |

Callers (`core/tool_gateway.py::CHANNELS`): `conversation`, `telegram`, `window` can wait for a person. `task`, `card` and `mail` cannot, so anything that would ask is refused there. `ONLY_READS` limits `mail` to tools that only read Gmail, before the policy is asked.

**Instant commands** (`core/instant_commands.py`) skip the model, not the gateway: they authorise like any call. **Voice ID** (`core/voice_id.py`) only filters the microphone; it never approves anything or lowers a risk.

## Who decides

`core/tool_policy.py::evaluate` returns ALLOW, ASK or DENY. Nothing the model sends can lower a risk; `confirmed=true` is ignored.

| Risk | Asks | May approve |
|---|---|---|
| none (`_PLAIN`) | no | |
| LOW, MEDIUM | yes | the window, the Telegram chat that asked, or a thumb shown to the camera (`gesture_control`) for a question asked at this computer |
| HIGH | yes | only the JARVIS window |
| DESTRUCTIVE | yes, always | only the window; never trusted for longer |
| PRIVILEGED | yes, always | only the window; the OS right is checked too |

- An unknown tool, or a plugin the person added, is HIGH.
- `RULES` holds risk per action for shipped tools. A new shipped tool needs an entry or `tests/test_tool_policy.py` fails.
- Tools in `COMPUTER_TOOLS` follow the computer-control setting instead.
- Some tools allow at the policy and ask by themselves with better wording, or by a function of their own (`open_items`, `work_list`); `scan.py risk` marks them.
- **Google's own Gmail and Calendar servers**: a fixed list of tools (`_GOOGLE_READS`, `_GOOGLE_WRITES`). Everything else is refused whatever the server says, so nothing sends mail, deletes or invites guests. A draft always asks and shows all of it.

## Computer control: one setting

`memory/computer_control.py`: **Off** (answers and reads), **Ask** (default: opening programs, files, volume, windows run; mouse and keyboard ask), **On** (does not ask for those; at most 60 minutes, then Ask).

- With Ask, a question names the program in front and holds for that program until the person's next request. If another program is in front by the time of the answer, nothing is done.
- Every single step asks in terminals, file managers, editors, system settings and password managers (`_NO_TRUST_IN`), and for keys that leave or close a program.
- Off also stops tools that press a few keys in one program (`PRESSES`: YouTube, WhatsApp calls).
- Sending messages, `dev_agent`, deleting files, tidying a folder and closing apps ask in every mode. So do restart, shutdown and Wi-Fi, by themselves.
- With Ask, `screen_agent` asks once for the whole task when it was requested at this computer, and at each step when requested from Telegram.
- In code: Off = `mode` chat; Ask = `access_level` approve; On = full; `ask` = the older "every action" level.

## Asking: `core/confirm.py`

`request(key, title, detail, run, risk=…, args=…)` parks the work, shows the question and **returns at once** with a `[CONFIRMATION_PENDING]` sentence for the model. When the window approves, `run` is executed and the result is told to the model as `[APPROVED TOOL RESULT]`.

- What is not stated counts as DESTRUCTIVE.
- One question at a time; 90 seconds on two clocks; bound to id, digest of the arguments and session.
- `bind()` gives the approver token to the interface only. Over IPC the answer must carry the id **and** the nonce of the shown question; the token stays in the core.
- The new window ignores Allow for the first 700 ms, and Enter in its input line never approves. In the Qt window Cancel has the focus, so Enter refuses.
- Without an interface it refuses. Anyone may cancel, from anywhere.

## Trust: `core/trust.py`

"Allow until I lock or quit": one chat, one plugin, one connected tool, or mouse and keyboard in one program. In memory, one hour at most, ends on lock, sleep, quit or Stop everything. Never above HIGH.

It **pauses after JARVIS has read outside content** (web, mail, file, screen) for that request and the next, because such text may carry someone else's instructions. A tool whose answer cannot contain foreign text belongs in `QUIET`; do not add one lightly. Offered on Windows only, where the lock state is known.

Inside `core/trust.py::every_time` nothing allowed earlier counts and nothing longer is offered: used for repeated chores and for drafts a model wrote. `read_outside()` also blocks changes to open items and saving a chore.

## Outside content

Text from web, files, screen or messages must be wrapped with `core/outcome.py::untrusted`; the prompt tells the model it is data. The gateway also wraps by itself what connected apps, added plugins and the tools in `core/tool_gateway.py::_WRAP_EXTERNAL_TOOLS` return. A text counts as wrapped only when the whole of it is one wrapper (`core/outcome.py::is_wrapped`): a page can write a marker. Wrap in new tools, or list them there.

## Secrets

`core/secret_filter.py::for_model` replaces keys, passwords, card numbers and login codes in results before the model gets them, by patterns, so an unusual one can slip through. A call whose arguments hold the marker is refused, or it would overwrite the real value. On by default; the model cannot switch it off. Pictures, typed text and whole files are not covered.

## What a tool says when done

`core/outcome.py`: `done` only when *checked*, `unverified` when requested but not confirmed, `failed`, `started`, `ask`. The activity log, the model and the work list read `status=…`, and only at the very start of the result. Never return a cheerful sentence for something not verified; that fault is why the module exists.

## Stopping and taking back

- `core/stop.py`: `register(name, stop)`; `everything()` is called by the window, tray, `Ctrl+Alt+F9`, a typed or spoken phrase, `/stopall`. It never goes through the model and needs no permission. Anything that runs on by itself must register.
- `core/undo.py`: `push_undo` for every reversible change; depth 10. It asks first when undoing would lose a file. Only tidying a folder survives a restart: `actions/_tidy.py` writes a journal before each move.

## Several steps: `core/work_list.py`

The list gives **no permission**: a step becomes a call of its own tool before the gateway. A step is done only when that call's result starts with `status=done`; the model cannot declare it. After a restart the list is paused until the person says yes. A finished list can be saved as a skill and repeated (`core/chores.py`): secrets and typed text become blanks, every question is asked again, and it stops at the first step that no longer fits.

## Screen agent

`plugins/screen_agent.py` (shell) → `plugins/_screen_loop.py` (look, decide, aim, act, measure, check) → `core/screenview.py` (eyes: accessibility tree first, OCR and vision as fallback; always logical coordinates) and `core/screenact.py` (hands). Rules that hold: a click lands on an element found by its description, not on a guessed point; secret fields and JARVIS's own window are refused; anything that posts, sends, buys or deletes is asked first; done needs on-screen evidence. Handing work to another assistant: `core/assistants.py`.

## Plugins the person adds

`core/plugin_loader.py` reads their `PLUGIN` literal without running code, then runs them in a child process with a time limit (`core/plugin_isolation.py`). They get no window (`player` is None), no session memory and no `on_app_start`. This guards against crashes; it is **not** a full sandbox: on Windows a job object (`core/system/sandbox.py`) limits its memory, stops it from starting programs and ends it with the core, but the child runs with the person's rights and can read their files, the settings file included.

## Background agents

`core/tasks/security.py` is a separate, stricter allowlist: `SAFE_TASK_TOOLS`, and computer tools only while control is On.
