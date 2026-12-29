"""A request with several steps, kept by code and not by the model's memory.

    lists().start(title, steps)      what is to be done, each step with its tool
    call = lists().call_of(args)     the tool call that a step stands for
    run = lists().begin(call)        this step, now; ValueError says why not
    run.settle(result)               what the tool itself said came of it

A step is no permission. main.py turns it into a call of the step's own tool
before core/tool_gateway sees it, so the policy, the question to the person and
the record are those of that tool.

WHEN A STEP COUNTS
    Only with `status=done` (core/outcome) at the start of the result of a call
    that ran for it, of the tool and the action that were named beforehand.
    There is no way for the model to say that a step is done. A result without
    a status is "not confirmed". A step that failed may be tried once more, one
    that may have happened is never repeated without the person.

AFTER A RESTART
    An unfinished list is paused. It is offered, and goes on only with the
    person's yes. Of a step that was running then, nobody knows whether it
    happened. Arguments are never written to the file.

A CHORE THAT IS DONE AGAIN (core/chores)
    A list whose arguments were saved: the model gives only what is blank. What
    was allowed earlier does not count for it (core/trust). It stops at the
    first step that no longer fits or does not go as it did. With the program
    its values are gone, so it is over then and never offered.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from core import chores, confirm, outcome, secret_filter, tool_gateway, tool_policy
from core.i18n import t

NAME = "work_list"
LEAST, MOST = 3, 20  # steps
_KEEP = 10  # lists
_LONGEST = 160

# A step
WAITING, RUNNING, ASKING = "waiting", "running", "asking"
STARTED, DONE, UNVERIFIED = "started", "done", "unverified"
FAILED, UNKNOWN, SKIPPED = "failed", "unknown", "skipped"
_PASSED = (STARTED, DONE, UNVERIFIED, SKIPPED)  # the next one may begin
_STEP_STATES = (WAITING, RUNNING, ASKING, *_PASSED, FAILED, UNKNOWN)
_TRIES = 2
# Seconds that a step of a chore waits: until the one before has reported how it
# ended, and until its program is in front.
REPORT_WAIT, FRONT_WAIT = 25.0, 3.0
# A list, beside RUNNING
PAUSED, FINISHED, STOPPED = "paused", "finished", "stopped"
_LIST_STATES = (RUNNING, PAUSED, FINISHED, STOPPED)


@dataclass
class Step:
    what: str
    tool: str
    action: str = ""  # the tool's `action`, when it has one
    check: str = ""  # how one can see that it worked
    state: str = WAITING
    tries: int = 0
    note: str = ""  # for the person: why it is not done
    # Never saved (_ONLY_HERE):
    args: dict = field(default_factory=dict)  # of the last call
    ran_here: bool = False  # by this program, so that args says what it did
    place: str | None = None  # the program that its keys went to; "" unknown
    saved: chores.Saved | None = None  # of a chore: what it has to be this time


_ONLY_HERE = ("args", "ran_here", "place", "saved")


@dataclass
class WorkList:
    title: str
    steps: list[Step]
    state: str = RUNNING
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    created: float = field(default_factory=time.time)
    again: bool = False  # a chore that is repeated

    def next(self) -> int:
        """The number of the step whose turn it is; 0 when none is left."""
        return next(
            (n for n, s in enumerate(self.steps, 1) if s.state not in _PASSED), 0
        )

    def count(self, *states: str) -> int:
        return sum(step.state in states for step in self.steps)

    @property
    def all_done(self) -> bool:
        return self.count(DONE) == len(self.steps)


@dataclass(frozen=True)
class Call:
    """What a step stands for. Nothing has begun yet."""

    list_id: str
    number: int
    tool: str
    args: dict
    again: bool = False  # of a chore: everything is asked anew


class Run:
    """One try of one step. Only the first result counts; one that says
    "started" can still be followed by how it ended."""

    def __init__(self, lists: WorkLists, work: WorkList, number: int) -> None:
        self._lists, self._work, self._number = lists, work, number
        self._step = work.steps[number - 1]
        self._open = True
        self.caller: Any = None  # who asked for it

    def settle(self, result: Any) -> str:
        """Returns the state that the step was in, or "" when it was settled."""
        text = str(result or "")
        state = outcome.status(text)
        if text.startswith("[CONFIRMATION_PENDING]"):
            state = ASKING
        elif state == outcome.ASK:
            return self.release()  # nothing was done, the tool wants to know more
        elif not state:
            # core/confirm says "I cannot ..." when it could not even ask.
            no = text.startswith("I cannot ") or outcome.reads_as_failure(text)
            state = FAILED if no else UNVERIFIED
        return self._become(state, "" if state in (DONE, ASKING) else text)

    def failed(self, reason: Any) -> str:
        return self._become(FAILED, str(reason))

    def answered(self, answer: Any) -> None:
        """The gate gave no permit (core/tool_gateway.Answer)."""
        if answer.status == "pending":
            self._become(ASKING)
        elif answer.status == "blocked":
            self.release(answer.text)  # not now, whatever is asked for
        else:
            self.failed(answer.text)

    def release(self, reason: str = "") -> str:
        """Nothing ran, so it was no try either."""
        with self._lists.lock:
            before = self._become(WAITING, reason)
            if before:
                self._step.tries -= 1
                self._lists.save()
            return before

    def left(self) -> None:
        """Nobody waits for the call any more. Its end still counts."""
        with self._lists.lock:
            if self._open and self._step.state == RUNNING:
                self._step.state = UNKNOWN
                self._lists.save()

    def _become(self, state: str, note: str = "") -> str:
        with self._lists.lock:
            step, before = self._step, self._step.state
            if not self._open or before == state:
                return ""
            step.state = state
            # It is written down, and a tool may repeat what it had to type.
            step.note = _clean(
                chores.without_private(note, step.tool, step.action, step.args)
            )
            self._open = state in (ASKING, STARTED)
            if self._work.state == RUNNING and not self._work.next():
                self._work.state = FINISHED
            elif step.saved and (
                state == FAILED or (state == UNVERIFIED and step.saved.checked)
            ):
                self._lists.halt(self._work)
            self._lists.save()
        self._lists.tell_person(self._work, self._number)
        return before

    def told(self) -> str:
        """For the model: what came of the step and what comes next."""
        with self._lists.lock:
            return self._lists.told(self._work, self._number)


class WorkLists:
    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self._path, self._clock = path, clock
        self.lock = threading.RLock()
        # Set by the program: what a tool's name means, a line for the person,
        # and how the model hears that the person pressed Continue.
        self.find_tool: Callable[[str], Any] = lambda _name: None
        self.show: Callable[[str], object] = lambda _line: None
        self.go_on: Callable[[str], object] = lambda _told: None
        self.tell: Callable[[str], object] = lambda _result: None
        self._lists = self._read()

    # ── what there is ────────────────────────────────────────────────────────

    def all(self) -> list[WorkList]:
        """The newest first."""
        with self.lock:
            return list(reversed(self._lists))

    def current(self) -> WorkList | None:
        with self.lock:
            return next((w for w in self._lists if w.state == RUNNING), None)

    def paused(self) -> list[WorkList]:
        return [w for w in self.all() if w.state == PAUSED]

    def find(self, id: str) -> WorkList | None:
        return next((w for w in self.all() if w.id == id), None)

    def last_done(self) -> WorkList | None:
        """The newest list with every step done, with the arguments of its calls
        while this program runs. They may hold secrets: see core/secret_filter."""
        return next((w for w in self.all() if w.all_done), None)

    def to_save(self, id: str = "") -> WorkList:
        """The list to make a chore of: the newest that is over, if nothing in
        it was left out. ValueError says why it cannot be."""
        over = [w for w in self.all() if w.state == FINISHED]
        work = self.find(id) if id else next(iter(over), None)
        if work is None or work.state != FINISHED:
            raise ValueError("Not saved: there is no finished work list to save.")
        if work.count(DONE, UNVERIFIED) == len(work.steps):
            if all(step.ran_here for step in work.steps):
                return work
            raise ValueError(
                f'Not saved: "{work.title}" was done before JARVIS was started, and '
                "what its steps were given is not kept. It has to be done once more."
            )
        older = self.last_done()
        raise ValueError(
            f'Not saved: "{work.title}" did not go to its end.'
            + (f' "{older.title}" did (id {older.id}).' if older else "")
        )

    # ── the list ─────────────────────────────────────────────────────────────

    def start(self, title: str, steps: Any) -> WorkList:
        """The list that was running is paused, not lost."""
        rows = [self._step(n, row) for n, row in enumerate(steps or (), 1)]
        if len(rows) < LEAST:
            raise ValueError(
                f"A list needs at least {LEAST} steps. Do this without one: call the "
                "tools directly."
            )
        if len(rows) > MOST:
            raise ValueError(f"A list has {MOST} steps at most.")
        return self._begin_list(
            WorkList(_clean(title) or rows[0].what, rows, created=self._clock())
        )

    def do_again(self, title: str, chore: chores.Chore, values: Any) -> WorkList:
        """A list of the steps of a chore. ValueError: nothing has begun."""
        values = chores.given((*chore.blanks, *chore.private), values)
        if missing := [name for name in chore.blanks if name not in values]:
            raise ValueError(
                "Nothing was done: values are missing. Ask the user for: "
                f"{', '.join(missing)}."
            )
        if len(chore.steps) > MOST:
            raise ValueError(f"A list has {MOST} steps at most.")
        # The others may be secrets, and texts are written down and shown.
        open_ones = {
            name: value
            for name, value in values.items()
            if name in chore.blanks and not chores.looks_secret(value)
        }
        rows = []
        for number, saved in enumerate(chore.steps, 1):
            step = self._step(
                number,
                {
                    "what": chores.shown(saved.what, open_ones),
                    "check": chores.shown(saved.check, open_ones),
                    "tool": saved.tool,
                    "action": saved.action,
                },
            )
            step.saved = replace(saved, args=chores.fill(saved.args, values))
            if problem := self.misfit(step):
                raise ValueError(
                    f"Nothing was done: step {number} no longer fits: {problem}. Tell "
                    "the user; they can change or remove this skill in the settings."
                )
            rows.append(step)
        for name, value in open_ones.items():
            title = title.replace(f"({name})", value)
        return self._begin_list(
            WorkList(_clean(title), rows, created=self._clock(), again=True)
        )

    def _begin_list(self, work: WorkList) -> WorkList:
        with self.lock:
            if (old := self.current()) is not None:
                old.state = PAUSED
            self._lists.append(work)
            self._must_save()
        self.show(f"{t('Work list')}: {work.title}")
        for number, step in enumerate(work.steps, 1):
            self.show(f"{number}. {step.what}")
        return work

    def _step(self, number: int, row: Any) -> Step:
        if not isinstance(row, Mapping):
            raise ValueError(f"Step {number} has to be an object.")
        step = Step(*(_clean(row.get(k)) for k in ("what", "tool", "action", "check")))
        if not (step.what and step.tool and step.check):
            raise ValueError(f"Step {number} needs what, tool and check.")
        tool = None if step.tool == NAME else self.find_tool(step.tool)
        if tool is None:
            raise ValueError(f"Step {number}: there is no tool '{step.tool}' for it.")
        schema = tool.schema or {}
        if "action" in (schema.get("required") or ()) and not step.action:
            raise ValueError(
                f"Step {number}: name the action of {step.tool} that it needs."
            )
        return step

    def resume(self, id: str = "") -> WorkList:
        """Only after the person said yes: see core/tool_policy."""
        with self.lock:
            paused = self.paused()
            work = self.find(id) if id else next(iter(paused), None)
            if work is None or work.state != PAUSED:
                raise ValueError("There is no paused work list with this id.")
            if (old := self.current()) is not None:
                old.state = PAUSED
            work.state = RUNNING
            self._must_save()
            return work

    def press_continue(self, id: str) -> bool:
        """The person's own button."""
        try:
            work = self.resume(id)
        except ValueError:
            return False
        self.go_on(self.told(work))
        return True

    def end(self, id: str = "") -> bool:
        with self.lock:
            work = self.find(id) if id else self.current()
            if work is None or work.state not in (RUNNING, PAUSED):
                return False
            self.halt(work)
            self.save()
            return True

    def stop(self) -> None:
        """Stop everything. What is paused stays offered."""
        self.end()

    def forget(self, id: str) -> bool:
        with self.lock:
            kept = [w for w in self._lists if w.id != id]
            gone = len(kept) < len(self._lists)
            self._lists = kept
            self.save()
            return gone

    # ── a step ───────────────────────────────────────────────────────────────

    def call_of(self, args: Any) -> Call:
        """The call of the step's own tool. Changes nothing."""
        args = args if isinstance(args, Mapping) else {}
        with self.lock:
            work, number, step = self._named(args.get("step"))
            given = args.get("arguments")
            if isinstance(given, str):
                try:
                    given = json.loads(given) if given.strip() else {}
                except ValueError:
                    given = "?"
            given = {} if given is None else given
            if not isinstance(given, Mapping):
                raise ValueError(
                    "Nothing was done: 'arguments' has to be one JSON object with "
                    f"the arguments of {step.tool}."
                )
            given = dict(given)
            if step.saved:
                given = self._completed(number, step, given)
            if step.action:
                action = given.setdefault("action", step.action)
                if str(action).strip().casefold() != step.action.casefold():
                    raise ValueError(
                        f"Nothing was done: step {number} is {_named_tool(step)}, not "
                        f"'{str(action)[:40]}'. Call other actions directly."
                    )
            return Call(work.id, number, step.tool, given, work.again)

    @staticmethod
    def _completed(number: int, step: Step, given: dict) -> dict:
        """The saved arguments, with what the model adds for open blanks."""
        fixed = step.saved.args
        same = {**fixed, "action": step.action}
        given = {k: v for k, v in given.items() if k not in same or same[k] != v}
        names = chores.open_blanks(fixed)
        given = chores.given(names, given)
        if missing := [name for name in names if name not in given]:
            raise ValueError(
                f"Nothing was done: step {number} needs, as arguments: "
                f"{', '.join(missing)}. Ask the user, unless a step before told it."
            )
        return chores.fill(fixed, given)

    def ready(self, call: Call) -> None:
        """For a step of a chore, on a thread: a program that was opened a moment
        ago gets the time to come to the front. `begin` decides."""
        since, front = time.monotonic(), 0.0
        while (now := time.monotonic()) - since < REPORT_WAIT + FRONT_WAIT:
            with self.lock:
                work = self.current()
                if work is None or work.id != call.list_id:
                    return
                begun = now - since < REPORT_WAIT and work.count(STARTED)
                step = work.steps[call.number - 1]
            if not begun:
                front = front or now
                if now - front >= FRONT_WAIT or not self._elsewhere(step, call.args):
                    return
            time.sleep(0.1)

    def misfit(self, step: Step, args: dict | None = None) -> str:
        """Why the step of a chore cannot be done as it was; "" when it can.
        Without `args` before the chore begins, when values may be missing."""
        tool = self.find_tool(step.tool)
        if tool is None:
            return f"there is no tool '{step.tool}' any more"
        schema = tool.schema or {}
        wanted = {**step.saved.args, "action": step.action} | (args or {})
        known = schema.get("properties") or {}
        if gone := [name for name in step.saved.args if known and name not in known]:
            return f"{step.tool} no longer takes '{gone[0]}'"
        if lost := [name for name in schema.get("required") or () if name not in wanted]:
            return f"{step.tool} now also needs '{lost[0]}'"
        if args is None:
            return ""
        try:
            tool_gateway.normalise(args, schema)
        except ValueError as problem:
            return str(problem)
        return self._elsewhere(step, args)

    @staticmethod
    def _elsewhere(step: Step, args: dict) -> str:
        """The keys would go to another program than when it was saved."""
        now = tool_policy.place_of(step.tool, args)
        if now is None or now.casefold() == step.saved.program.casefold() != "":
            return ""
        return (
            f"{now or 'a program that JARVIS cannot name'} is in front, and it was "
            f"done in {step.saved.program or 'an unknown program'}"
        )

    def begin(self, call: Call) -> Run:
        with self.lock:
            work = self.current()
            if work is None or work.id != call.list_id:
                raise ValueError(_NO_LIST)
            step = work.steps[call.number - 1]
            turn = work.next()
            if problem := self._not_now(work, call.number, turn):
                raise ValueError(f"Nothing was done: {problem}")
            if step.saved and (problem := self._begun_or_misfit(work, step, call)):
                step.state, step.note = FAILED, _clean(problem)
                self.halt(work)
                self.save()
                self.tell_person(work, call.number)
                raise ValueError(
                    f"Nothing was done for step {call.number}: {problem}. "
                    + self.told(work, call.number)
                )
            before = replace(step)
            step.state, step.note, step.args = RUNNING, "", dict(call.args)
            step.ran_here = True
            step.place = tool_policy.place_of(step.tool, call.args)
            step.tries += 1
            try:
                # Before it runs: a program that ends now must not do it twice.
                self._must_save()
            except ValueError:
                work.steps[call.number - 1] = before
                raise
            return Run(self, work, call.number)

    def _begun_or_misfit(self, work: WorkList, step: Step, call: Call) -> str:
        if work.count(STARTED):
            return "a step before it has not reported that it is done"
        return self.misfit(step, call.args)

    def _not_now(self, work: WorkList, number: int, turn: int) -> str:
        step = work.steps[number - 1]
        if step.state in _PASSED:
            return f"step {number} was already dealt with ({_WORDS[step.state]})."
        if number != turn:
            return f"it is the turn of step {turn}. {self._advice(work)}"
        if step.state != WAITING and (step.state != FAILED or step.tries >= _TRIES):
            return self._advice(work)
        return ""

    def skip(self, number: Any) -> WorkList:
        """Go on without it. Only after the person said yes."""
        with self.lock:
            work, number, step = self._named(number)
            if number != work.next() or step.state in (RUNNING, ASKING):
                raise ValueError("Only the step whose turn it is can be left out.")
            step.state = SKIPPED
            if not work.next():
                work.state = FINISHED
            self._must_save()
        self.tell_person(work, number)
        return work

    def repeat(self, number: Any) -> WorkList:
        """A step that may have happened may run again. Only after a yes."""
        with self.lock:
            work, number, step = self._named(number)
            if step.state != UNKNOWN:
                raise ValueError("Only a step whose outcome is unknown can be repeated.")
            step.state = WAITING
            step.tries = _TRIES - 1
            self._must_save()
            return work

    def _named(self, number: Any) -> tuple[WorkList, int, Step]:
        work = self.current()
        if work is None:
            raise ValueError(_NO_LIST + (_RESUME if self.paused() else ""))
        try:
            number = int(number)
            if not 1 <= number <= len(work.steps):
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError(
                f"Give the number of the step, 1 to {len(work.steps)}."
            ) from None
        return work, number, work.steps[number - 1]

    # ── in words ─────────────────────────────────────────────────────────────

    def told(self, work: WorkList, number: int = 0) -> str:
        """For the model. The words are the program's, what came of it too."""
        with self.lock:
            parts = [f"[WORK LIST {work.id}]"]
            if number:
                state = _WORDS[work.steps[number - 1].state]
                parts.append(f"Step {number} of {len(work.steps)}: {state}.")
            if work.state == RUNNING:
                parts.append(self._advice(work))
            elif work.state == PAUSED:
                parts.append("The list is paused." + _RESUME)
            elif work.state == STOPPED:
                parts.append(_CHORE_ENDED if work.again else _ENDED)
            elif work.all_done:
                parts.append(f"All {len(work.steps)} steps are done. Say so briefly.")
            else:
                parts.append(
                    f"The list is over, but only {work.count(DONE)} of "
                    f"{len(work.steps)} steps are done. Tell the user plainly: "
                    + "; ".join(
                        f'"{s.what}": {_WORDS[s.state]}'
                        for s in work.steps
                        if s.state != DONE
                    )
                    + "."
                )
            return " ".join(parts)

    def status(self, work: WorkList) -> str:
        rows = [
            f"{n}. {s.what} ({_named_tool(s)}): {_WORDS[s.state]}"
            for n, s in enumerate(work.steps, 1)
        ]
        return "\n".join([f'"{work.title}"', *rows, self.told(work)])

    @staticmethod
    def _advice(work: WorkList) -> str:
        number = work.next()
        step = work.steps[number - 1]
        name = f'step {number}, "{step.what}"'
        if step.state in (RUNNING, ASKING):
            return (
                f"Wait for {name}: it is {_WORDS[step.state]}. Its result follows. "
                "Do no other step before that."
            )
        if step.state == UNKNOWN:
            return (
                f"Whether {name} happened is unknown. Look, without changing "
                "anything, and tell the user. Then action=skip if it did happen, or "
                "action=repeat. JARVIS asks them."
            )
        if step.state == FAILED and step.tries >= _TRIES:
            return (
                f"Do not try {name} again. Tell the user plainly that it failed and "
                "why. action=skip goes on without it (JARVIS asks them), action=end "
                "ends the list."
            )
        given = f"with the arguments of {_named_tool(step)}"
        if step.saved:
            names = chores.open_blanks(step.saved.args)
            given = "without arguments, they are saved"
            if names:
                given = (
                    f"with arguments that give only: {', '.join(names)}. Ask the user "
                    "for them, unless a step before told it"
                )
        call = f"action=step, step={number}, {given}. To check: {step.check}"
        if step.state == FAILED:
            return f"You may try it once more, if you can correct the cause: {call}"
        return f"Next is {name}: {call}"

    def situation(self) -> str:
        """For the prompt of a new session."""
        if work := self.current():
            return self.told(work)
        if work := next(iter(self.paused()), None):
            return (
                f'Unfinished from before: "{work.title}" (id {work.id}), '
                f"{work.count(DONE)} of {len(work.steps)} steps done. Mention it once, "
                f"when it fits.{_RESUME}"
            )
        return ""

    def tell_person(self, work: WorkList, number: int) -> None:
        step = work.steps[number - 1]
        self.show(
            t(
                "Step {number} of {count}: {what} - {state}",
                number=number,
                count=len(work.steps),
                what=step.what,
                state=label(step.state),
            )
        )

    # ── the file ─────────────────────────────────────────────────────────────

    def save(self) -> None:
        try:
            self._must_save()
        except ValueError as exc:
            print(f"[WorkList] {exc}")

    def _must_save(self) -> None:
        # The oldest that are over go first.
        while len(self._lists) > _KEEP:
            over = [w for w in self._lists if w.state in (FINISHED, STOPPED)]
            self._lists.remove((over or self._lists)[0])
        rows = [asdict(work) for work in self._lists]
        for row in rows:
            for step in row["steps"]:
                for name in _ONLY_HERE:
                    del step[name]
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            part = self._path.with_suffix(".tmp")
            part.write_text(
                json.dumps({"lists": rows}, ensure_ascii=False), encoding="utf-8"
            )
            part.replace(self._path)
        except OSError as exc:
            raise ValueError(
                f"The work list could not be saved ({type(exc).__name__})."
            ) from exc

    def _read(self) -> list[WorkList]:
        """The lists of an earlier program: what was running is paused."""
        try:
            rows = json.loads(self._path.read_text(encoding="utf-8"))["lists"]
            found = [
                WorkList(**{**row, "steps": [Step(**step) for step in row["steps"]]})
                for row in rows
            ]
            if not all(
                w.steps
                and w.state in _LIST_STATES
                and all(s.state in _STEP_STATES for s in w.steps)
                for w in found
            ):
                raise ValueError("unknown state")
        except FileNotFoundError:
            return []
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(f"[WorkList] The lists cannot be read: {type(exc).__name__}")
            return []
        for work in found:
            if work.again and work.state in (RUNNING, PAUSED):
                work.state = STOPPED
            if work.state == RUNNING:
                work.state = PAUSED
            self._cut_off(work)
        return found

    def halt(self, work: WorkList) -> None:
        work.state = STOPPED
        self._cut_off(work)

    @staticmethod
    def _cut_off(work: WorkList) -> None:
        """Nobody waits for its calls any more. A question may have been answered
        with yes just before, so that is not known either."""
        for step in work.steps:
            if step.state in (RUNNING, ASKING):
                step.state = UNKNOWN
            elif step.state == STARTED:
                step.state = UNVERIFIED


_NO_LIST = "Nothing was done: no work list is running."
_RESUME = (
    " Go on only when the user wants to: action=resume. JARVIS asks them, so do "
    "not ask in words first."
)
_ENDED = "The list was ended. Do none of its other steps."
_CHORE_ENDED = (
    "The saved chore has ended here. Do none of its other steps, and none of them "
    "in another way. Tell the user plainly which steps were done and why it stopped."
)
_WORDS = {
    WAITING: "not begun",
    RUNNING: "running",
    ASKING: "waiting for the user's yes",
    STARTED: "started, NOT confirmed",
    DONE: "done",
    UNVERIFIED: "NOT confirmed, do not say it is done",
    FAILED: "FAILED",
    UNKNOWN: "unknown whether it happened",
    SKIPPED: "left out",
}


def _named_tool(step: Step) -> str:
    return f"{step.tool} ({step.action})" if step.action else step.tool


def _clean(text: Any) -> str:
    """One short line without secrets, for the file, the page and the prompt."""
    text = " ".join(str(secret_filter.hide(str(text or ""))).split())
    return text if len(text) <= _LONGEST else text[: _LONGEST - 1] + "…"


def label(state: str) -> str:
    """A state of a step or a list for the person."""
    return {
        WAITING: t("Waiting"),
        RUNNING: t("Running"),
        ASKING: t("Needs your answer"),
        STARTED: t("Started"),
        DONE: t("Done"),
        UNVERIFIED: t("Not confirmed"),
        FAILED: t("Failed"),
        UNKNOWN: t("Unknown whether it happened"),
        SKIPPED: t("Left out"),
        PAUSED: t("Paused"),
        FINISHED: t("Finished"),
        STOPPED: t("Stopped"),
    }[state]


def reporter() -> Callable[[str], object]:
    """For a tool that answers "started": call it with how it ended. Taken while
    the tool runs, because its own thread knows nothing of the step."""
    return confirm.hearing.get() or (lambda _result: None)


def offer(board) -> None:
    """A card for the newest list that an earlier program left unfinished."""
    from core.cards import Button, Card

    found = lists()
    board.on_command("work.continue", lambda args: found.press_continue(args["id"]))
    board.on_command("work.end", lambda args: found.end(args["id"]))
    if work := next(iter(found.paused()), None):
        args = {"id": work.id}
        board.add(
            Card(
                "work",
                t("Unfinished work"),
                (work.title, progress(work)),
                (
                    Button(t("Continue"), command="work.continue", args=args),
                    Button(t("Drop"), command="work.end", args=args),
                ),
                t("JARVIS ended before all steps were done."),
                expires=time.time() + 24 * 3600,
                key=f"work:{work.id}",
            )
        )


def progress(work: WorkList) -> str:
    return t(
        "{done} of {count} steps done", done=work.count(DONE), count=len(work.steps)
    )


_the_lists: WorkLists | None = None
_making = threading.Lock()


def lists() -> WorkLists:
    """The ones of this program."""
    global _the_lists
    with _making:
        if _the_lists is None:
            from core.runtime_paths import PATHS

            _the_lists = WorkLists(PATHS.config_dir / "work_lists.json")
        return _the_lists


def tool_of(args: Any) -> str:
    """The tool that a call of this list will run; "" when it runs none."""
    if not is_step(args):
        return ""
    try:
        return lists().call_of(args).tool
    except ValueError:
        return ""


def is_step(args: Any) -> bool:
    if not isinstance(args, Mapping):
        return False
    return str(args.get("action") or "").strip().casefold() == "step"
