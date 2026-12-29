# Review: tool-approval code

Scope: `core/tool_gateway.py`, `core/tool_policy.py`, `core/confirm.py`, `core/trust.py`, with callers read to check findings.
Branch: `claude/look-guide-and-claude-md`, 2026-12-28. Nothing in the code was changed. No High finding.

**Upstream note.** The branch is 4 commits behind `origin/main`. One of them, `2a97ebd` ("hide secrets from the model and answer what JARVIS has done"), touches `core/tool_policy.py`: it adds `action_history` to `RULES` and `QUIET`. It does not change any finding, but `tool_policy.py` line numbers below are 1–2 lower than on `origin/main`.

## Status, 2026-12-29

The findings below describe the code as it was reviewed. Line numbers and "current code" are not updated.

| # | Status |
|---|---|
| 1 | The Cloud Agent is removed. The phone dashboard had the same fault; fixed. |
| 2, 3, 5, 6, 7, 8, 9, 11 | Fixed. |
| 4 | A test now fails when a self-asking tool gets an action nobody reviewed. |
| 10 | Open, a product decision: `telegram_remote` `start` does not ask. `cloud_agent` is removed. |
| 12 | Docstring and shutdown rule tidied; `evaluate` is not restructured. |

"Probe" below means a throwaway script, run against this checkout with a temporary profile and a stand-in interface.

---

## 1. A request from the phone through the cloud counts as a request at the desk

**Type:** Bug · **Severity:** Medium
**Path:** `plugins/cloud_agent.py:2293`, `main.py:1324`, `main.py:2130`

**Issue.** Only the Telegram plugin tells `core/confirm` that a request is remote (`confirm.bind_session_probe`, `plugins/telegram_remote.py:2387`). A phone request relayed by the cloud link goes straight to `on_text_command`, so its session is `desktop` and its channel is `conversation`.

**Scenario.** "Phone control from the cloud" (`accept_commands`, off by default) is on. At the desk you allow "messages to Anna until I lock or quit" and walk away without locking. A request from the phone, or from someone holding it, sends Anna a message with no question. `trust.py` and the gateway intend the opposite: a Telegram request neither gets nor uses that permission.

**Current code** (`plugins/cloud_agent.py`)
```python
            fn(text)
```

**Improved code** (behaviour changes: a phone request, and the rest of that request, asks again)
```python
            from core import trust

            trust.note_outside()  # a phone's words: nothing allowed at the desk covers them
            fn(text)
```
`_on_text_command` then calls `begin_request()`, which raises the counter only to 1, so the trust stays paused. A fuller fix is a remote session of its own for cloud requests, so questions are also labelled as remote.

**Verified by** reading the path `_run_command` → `fn(text)` → `_on_text_command` → `_tool_caller`, and searching for every `bind_session_probe` caller. `core/phonegate.py` is a stub and marks nothing. Not run end to end.
**Confidence:** High for the code path; needs the opt-in, an active trust and an unlocked computer.

---

## 2. A game update can shut the computer down without the question saying so

**Type:** Bug · **Severity:** Medium
**Path:** `core/tool_policy.py:820`, `plugins/game_updater.py:2704`

**Issue.** The handler falls back to the stored setting `shutdown_when_done` when the argument is absent. The policy looks only at the argument.

**Scenario.** The setting is on. "Update my games" asks "Update games" at MEDIUM risk, which a Telegram chat or a thumbs-up may approve. After the download the PC turns off. With the argument set, the same operation is PRIVILEGED, window only.

**Current code**
```python
    if name == "game_updater" and str(args.get("shutdown_when_done")).lower() in (
        "true",
        "1",
        "yes",
    ):
```

**Improved code** (behaviour changes: with the setting on, install and update ask the PRIVILEGED shutdown question)
```python
    if name == "game_updater" and _shuts_down_after(args, action):
```
```python
def _shuts_down_after(args: Mapping, action: str) -> bool:
    """Read as plugins/game_updater reads it: the argument, else the setting."""
    wanted = args.get("shutdown_when_done")
    if wanted is None:
        if action not in ("install", "update"):
            return False
        from plugins.game_updater import _setting_bool

        return _setting_bool("shutdown_when_done", False)
    return str(wanted).lower() in ("true", "1", "yes")
```

**Verified by** reading both sides and the call to `_watch_and_shutdown` in the plugin.
**Confidence:** High. The setting is opt-in, so the shutdown itself is wanted; the question and its risk level are what is wrong.

---

## 3. The result of an approved connected-app call never reaches the model

**Type:** Bug · **Severity:** Medium
**Path:** `core/tool_gateway.py:267`, `core/connected_apps/service.py:818`

**Issue.** `ToolGateway.call` takes no `approved` callback. Connected-app tools go through such an inner gateway, so after approval the result only goes to the activity log.

**Scenario.** You ask for something from a connected app that needs a yes. You press Confirm, the tool runs, and JARVIS cannot tell you the answer. It was told only "confirmation pending".

**Current code**
```python
    def call(self, name: str, args: Any, caller: Caller) -> Any:
        """Both steps, for callers that treat every refusal alike."""
        permit = self.authorise(name, args, caller)
```

**Improved code** (behaviour changes: the model hears the result)
```python
    def call(
        self,
        name: str,
        args: Any,
        caller: Caller,
        *,
        approved: Callable[[Any], None] | None = None,
    ) -> Any:
        """Both steps, for callers that treat every refusal alike."""
        permit = self.authorise(name, args, caller, approved=approved)
```
`service._through_gateway` then passes `approved=`, using a hook that `JarvisLive` sets to `_tell_approved_result`.

**Verified by** probe: after approving a `gateway.call`, the only output was the log line `Confirmed — tool. RESULT`. `service.py:827` and `agent.py:313` pass no callback.
**Confidence:** High.

---

## 4. Tools that ask for themselves are allowed as a whole, whatever the action

**Type:** Best practice · **Severity:** Medium
**Path:** `core/tool_policy.py:193` (and the other `_PLAIN` entries named in the module docstring)

**Issue.** For `gmail_control`, `code_helper`, `printer_control`, `whatsapp_call`, `whatsapp_guard` and `cloud_agent`, the policy returns ALLOW and relies on an `if action ...` inside the plugin. The policy therefore fails open for these: a new or renamed action runs without a question, and the test that requires a rule checks only the tool name.

**Scenario.** Someone adds `trash` to `gmail_control` and forgets to add the `confirm.request` branch. No test fails.

**Current code**
```python
    "gmail_control": _PLAIN,
```

**Improved code** (no behaviour change; a test that makes a new action a conscious decision)
```python
# tests/test_tool_policy.py
REVIEWED = {"gmail_control": {"check", "search", "read", "mark_read", "draft", "send"}}

def test_self_asking_tools_have_no_unreviewed_action():
    for name, actions in REVIEWED.items():
        assert declared_actions(name) == actions
```
This is a sketch: `declared_actions` has to read each tool's schema, and the lists need checking against each plugin.

**Verified by** reading the `confirm.request` condition in each of these plugins. I found no action that is unguarded today.
**Confidence:** High on the structure.

---

## 5. Wrong codes from one Telegram chat lock out another

**Type:** Bug · **Severity:** Low
**Path:** `core/confirm.py:399`

**Issue.** Any remote chat's wrong id counts against the waiting question, also a chat that did not ask.

**Scenario.** Two approved phones. Five mistyped `/approve` codes on the second stop the first from approving its own question.

**Current code**
```python
        if p is None or p.id != request_id:
            if p is not None and isinstance(approver, RemoteApprover):
                p.misses += 1
```

**Improved code** (behaviour changes: only the asking chat's misses count; other chats still cannot approve)
```python
        if p is None or p.id != request_id:
            if (
                p is not None
                and isinstance(approver, RemoteApprover)
                and approver.session == p.session
            ):
                p.misses += 1
```

**Verified by** probe: after five wrong codes from `telegram:2`, `telegram:1` got "Too many wrong codes" with the right id.
**Confidence:** High.

---

## 6. "Could not ask" is reported and logged as "waiting for approval"

**Type:** Bug · **Severity:** Low
**Path:** `core/tool_gateway.py:197`, `core/confirm.py:297`

**Issue.** `confirm.request` returns a sentence both when the question is shown and when it is not (another one waiting, no interface, interface error). The gateway always records `asked` and returns `PENDING`.

**Scenario.** A second protected call while a banner is up: the console shows `[TOOL AWAITING USER]` and `tool_calls.jsonl` says `asked`, but nothing is waiting for it. `screen_agent.py:564` likewise waits out its timeout for a question that was never shown.

**Current code**
```python
        _record("asked", tool, caller, args)
        return Answer(PENDING, text)
```

**Improved code** (behaviour changes: the status is BLOCKED; `gateway.call` then raises `Refused`)
```python
        if not text.startswith("[CONFIRMATION_PENDING]"):
            _record("blocked", tool, caller, args)
            return Answer(BLOCKED, text)
        _record("asked", tool, caller, args)
        return Answer(PENDING, text)
```

**Verified by** probe: the busy case returned status `pending` with "I cannot ask to confirm…".
**Confidence:** High.

---

## 7. A cancelled or failed approved call is not reported to the model

**Type:** Bug · **Severity:** Low
**Path:** `core/tool_gateway.py:189`

**Issue.** `approved` is called only on success. The "Action cancelled" return and a raised exception go to the activity log only.

**Scenario.** You confirm, but another program is now in front, or the handler raises. JARVIS does not know, and may act as if it is still pending.

**Current code**
```python
            if reason:
                _record("denied", tool, caller, args)
                return f"Action cancelled: {reason}"
            result = self.execute(self._issue(tool, args, caller))
```

**Improved code** (behaviour changes: the model is told)
```python
            if reason:
                _record("denied", tool, caller, args)
                if approved is not None:
                    approved(f"Action cancelled: {reason}")
                return f"Action cancelled: {reason}"
            try:
                result = self.execute(self._issue(tool, args, caller))
            except Exception as error:
                if approved is not None:
                    approved(f"Tool '{name}' failed: {error}")
                raise
```
`_tell_approved_result` returns early for computer tools, which would need revisiting for the failure case.

**Verified by** reading `run()`, `confirm._worker` and `main._tell_approved_result`.
**Confidence:** High.

---

## 8. A blocked tool of a built-in connected app still runs if approved afterwards

**Type:** Bug · **Severity:** Low
**Path:** `core/connected_apps/service.py:803`

**Issue.** MCP tools re-read "enabled" and "blocked" at run time (`_run_mcp_tool`). Native adapter tools do not, and the inner gateway's second decision uses facts captured when the question was asked. The inner gateway also has no `blocked` hook, so plan mode switched on meanwhile is not seen.

**Scenario.** A question is on screen, you block that tool in Settings, then press Confirm. It runs.

**Current code**
```python
        def execute(given):
            claim(f"{cid}/{tool_name}", given)
            return adapter.execute(cid, tool_name, given)
```

**Improved code** (behaviour changes: refuses in that case)
```python
        def execute(given):
            claim(f"{cid}/{tool_name}", given)
            now = self.store.get_connection(cid)
            if not now or not now.get("enabled", True):
                raise RuntimeError("Connected app is no longer enabled")
            if tool_name in set((now.get("metadata") or {}).get("blocked_tools") or []):
                raise PermissionError("This tool is blocked by Connected Apps permissions")
            return adapter.execute(cid, tool_name, given)
```

**Verified by** comparing `call_native_tool` with `_run_mcp_tool`. I did not read each adapter's `execute` for its own check.
**Confidence:** Medium.

---

## 9. Deeply nested JSON in an object argument raises instead of being refused

**Type:** Bug · **Severity:** Low
**Path:** `core/tool_gateway.py:477`, `core/tool_gateway.py:482`

**Issue.** `json.loads` raises `RecursionError`, which `_typed` does not catch. `authorise` catches only `ValueError`, and `main._execute_tool` does not wrap `authorise`, so it reaches the receive loop. Nothing runs, so it still fails closed.

**Scenario.** A model, steered by hostile text, sends `"[[[[…"` for an OBJECT argument and the live session drops.

**Current code**
```python
    except (ValueError, TypeError, OverflowError):
```

**Improved code** (behaviour changes: an `invalid` answer)
```python
    except (ValueError, TypeError, OverflowError, RecursionError):
```

**Verified by** running `normalise` with 100,000 `[`: it raised `RecursionError`.
**Confidence:** High for the exception; the effect on the session is from reading.

---

## 10. Some actions that open or send things never ask

**Type:** Best practice · **Severity:** Low
**Path:** `core/tool_policy.py:159`, `core/tool_policy.py:220`

**Issue.** `cloud_agent` `delegate` sends free text off the computer and `export_data` writes the whole cloud memory to a file. `telegram_remote` `start` (also the default when no action is given) reopens remote control for phones already paired. None asks.

**Scenario.** Text read from a web page steers the model into `delegate` with private details, or into restarting the bridge after you stopped it.

**Current code**
```python
    "cloud_agent": _PLAIN,
```

**Improved code** (behaviour changes: more questions; this is your call)
```python
    "cloud_agent": Rule(
        actions={"delegate": Risk.HIGH, "export_data": Risk.HIGH},
        target=("task",),
        detail="JARVIS will send or save data from your cloud memory.",
    ),
```
New text needs en/ru/uz entries.

**Verified by** reading both handlers. `delegate` goes to your own server, which limits the harm.
**Confidence:** Medium that this is worth a question.

---

## 11. A nested call is "covered" by name only, not by what was promised

**Type:** Best practice · **Severity:** Low
**Path:** `core/tool_gateway.py:322`, `core/tool_policy.py:265`

**Issue.** `USES` states "the most that they do with it", but `nested` ignores the arguments. `flight_finder` declares `go_to` and also calls `get_text`.

**Scenario.** Latent. If a later `browser_control` action is riskier than `go_to`, `flight_finder` could use it under a question that did not cover it, or with no question.

**Current code**
```python
    covered = name in tool_policy.USES.get(outer.tool.name, ()) and not (
        outer.tool.external
    )
```

**Improved code** (no behaviour change today, once `USES` lists `{"go_to", "get_text"}`)
```python
    allowed = tool_policy.USES.get(outer.tool.name, {}).get(name)
    covered = (
        allowed is not None
        and (not allowed or args.get("action") in allowed["actions"])
        and not outer.tool.external
    )
```
`evaluate` would then check each listed action.

**Verified by** searching all `nested(` calls (two plugins). Today both browser actions get the same decision at every access level.
**Confidence:** High.

---

## 12. What makes the policy risky to change

**Type:** Readability · **Severity:** Low
**Path:** `core/tool_policy.py:768`, `core/tool_policy.py:23`, `core/tool_policy.py:631`

**Issue.**
- `evaluate` mixes the plugin fallback, capability denials, two special-case tools, nested needs and the generic question. Its `try` stops halfway (`:811`); this is safe only because the gateway also catches.
- `_computer_decision` depends on the order of its early returns.
- The list of self-asking tools in the module docstring omits `file_controller` (large overwrite) and `undo` (`core/undo.py`).
- Special cases repeat a handler's own parsing (`game_updater`, `send_message`, `computer_settings` free text), so the two can drift, as in finding 2.

**Scenario.** A new special case placed after `if risk is None` would never apply to a tool without a default risk.

**Current code**
```python
connected_apps (execute), window_control, screen_agent (each step), and
computer_settings for restart, shutdown and Wi-Fi.
```

**Improved code** (no behaviour change)
```python
connected_apps (execute), window_control, screen_agent (each step),
file_controller (overwriting a large file), core/undo, and
computer_settings for restart, shutdown and Wi-Fi.
```
Also worth doing: move the `chat_takeover` and `game_updater` branches into their own functions.

**Verified by** reading the file and searching for `confirm.request(`.
**Confidence:** High.

---

## Answers

1. **Run without a permit, twice, or with other arguments?** No path found: `execute` consumes the permit under a lock and checks the digest, and `claim` allows one handler; `claim` itself takes no lock, but I found no way two threads reach it and did not check every handler.
2. **Do unknown tools, bad arguments and exceptions fail closed?** Yes: unknown tools are refused or asked at HIGH, and `_decision` turns any exception into DENY; one exception type escapes `normalise` (finding 9).
3. **Races in `confirm.py`?** None found: `_take` under the lock makes approve, cancel and expire exclusive, and late, double and wrong-session approvals are refused; only the miss counter is too broad (finding 5).
4. **Can a trust grant outlast or overreach?** Time, lock and stop limits hold; it does cover cloud phone requests (finding 1), and a plugin grant covers any arguments for that plugin, which is as documented.
5. **Risk too low or stale entries?** No stale `RULES` or `_REMOTE` entry found; see findings 2 and 10.
6. **What makes it risky to change?** Self-asking tools allowed by name (finding 4) and the shape of `evaluate` (finding 12).
7. **Important behaviour without a test?** I found none for: the cloud phone path and trust, the `shutdown_when_done` setting fallback, the result of an approved connected-app call, misses from another chat, a busy question reported as pending, cancel racing approve, and the size and depth limits in `normalise`. This comes from test names and searches, not a coverage run.

## Checked and skipped

- Ran only `tests/test_tool_gateway.py`: 62 passed (venv Python 3.13).
- Not run: other test files, the full suite, the app itself.
- Not reviewed: MCP runtime and adapter internals, the `screen_agent` and `chat_takeover` loops, the Telegram menu commands, the Qt confirmation banner.
- Not merged: `origin/main`.
