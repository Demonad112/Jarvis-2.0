"""The tool for requests with several steps. The list itself is in
core/work_list; action=step never gets here, main.py makes it a call of the
step's own tool."""

from __future__ import annotations

import json

from core import cards, chores, confirm, outcome, skills, work_list
from core.i18n import t


def _values(parameters: dict) -> dict:
    given = parameters.get("arguments") or {}
    try:
        given = json.loads(given) if isinstance(given, str) else given
    except ValueError:
        given = None
    if not isinstance(given, dict):
        raise ValueError(
            "Nothing was done: 'arguments' has to be one JSON object with the name "
            "and the value of each blank."
        )
    return given


def _save(lists: work_list.WorkLists, id: str, title: str, values: dict) -> str:
    """Asks with the whole text of the skill, and writes exactly that text."""
    work = lists.to_save(id)
    try:
        made = chores.draft(title or work.title, work.steps, values)
    except ValueError as exc:
        raise ValueError(f"Not saved: {exc}") from None
    for number, saved in enumerate(made.chore.steps, 1):
        step = work_list.Step(saved.what, saved.tool, saved.action, saved=saved)
        if problem := lists.misfit(step):
            raise ValueError(f"Not saved: step {number} cannot be repeated: {problem}.")
    about = t("When I ask to do “{name}” again.", name=made.name)
    lines = [
        t("Name: {name}", name=made.name),
        t("When to use it: {about}", about=about),
        t(
            "JARVIS will do exactly these steps when you ask for it. What needs your "
            "yes asks again each time. You can change or remove the skill in the "
            "settings."
        ),
    ]
    if made.chore.private:
        lines.append(
            t(
                "Not saved, JARVIS will ask for it each time: {names}",
                names=", ".join(made.chore.private),
            )
        )
    unsure = [n for n, one in enumerate(made.chore.steps, 1) if not one.checked]
    if unsure:
        lines.append(
            t(
                "JARVIS could not check these steps, so save only if they worked: {steps}",
                steps=", ".join(map(str, unsure)),
            )
        )
    whole = {"name": made.name, "about": about, "text": made.text}

    def write() -> str:
        try:
            skill = skills.create(**whole)
        except (OSError, ValueError) as exc:
            return outcome.failed("save_chore", str(exc))
        return outcome.done("save_chore", name=skill.name, id=skill.id)

    return confirm.request(
        key="work_list:save",
        title=t("Save these steps as a skill of yours?"),
        detail="\n".join([*lines, "", made.text]),
        run=write,
        risk=confirm.Risk.HIGH,  # an instruction that stays: at this computer only
        action="work_list.save",
        args=whole,
        report=lists.tell,
    )


def _do_again(lists: work_list.WorkLists, id: str, values: dict) -> work_list.WorkList:
    skill = skills.get(id)
    if skill is None or not (skill.own and skill.on):
        known = [
            f"{one.id} ({one.name})"
            for one in skills.every()
            if one.own and one.on and chores.holds_steps(one.text)
        ]
        raise ValueError(
            "Nothing was done: there is no saved chore with this id. There are: "
            f"{', '.join(known) or 'none'}."
        )
    return lists.do_again(skill.name, chores.read(skill.text), values)


def handle(parameters: dict, response=None, player=None, session_memory=None) -> str:
    from memory.config_manager import get_work_list_enabled

    if not get_work_list_enabled():
        return "The work list is switched off. Call the tools directly."
    lists = work_list.lists()
    action = str(parameters.get("action") or "status").strip().lower()
    id = str(parameters.get("id") or "").strip()
    try:
        if action == "start":
            work = lists.start(parameters.get("title", ""), parameters.get("steps"))
        elif action == "save":
            title = str(parameters.get("title") or "")
            return _save(lists, id, title, _values(parameters))
        elif action == "do_again":
            work = _do_again(lists, id, _values(parameters))
        elif action == "resume":
            work = lists.resume(id)
            cards.board().drop(f"work:{work.id}")
        elif action == "skip":
            work = lists.skip(parameters.get("step"))
        elif action == "repeat":
            work = lists.repeat(parameters.get("step"))
        elif action == "end":
            work = lists.find(id) if id else lists.current()
            if work is None or not lists.end(work.id):
                return "There is no unfinished work list with this id."
            cards.board().drop(f"work:{work.id}")
        elif action == "status":
            work = lists.find(id) if id else lists.current()
            work = work or next(iter(lists.paused()), None)
            return lists.status(work) if work else "There is no unfinished work list."
        else:
            return "Unknown action."
    except ValueError as exc:
        return str(exc)
    return lists.told(work)


TOOL = {
    "name": "work_list",
    "description": (
        "For a request with three or more steps that change something: each is done "
        "once, in order, and checked. Call start with all steps first, then "
        "action=step for each: it calls the step's own tool and answers with the "
        "result and what comes next. Looking something up is no step: call those "
        "tools directly. Tell the user plainly which steps failed or are not "
        "confirmed. resume, skip and repeat ask the user themselves, so do not ask "
        "in words first. Not for one or two steps. Only when the user wants to keep "
        "a finished list for another time: save, which shows them all of it. "
        "do_again starts a saved one."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "start|step|status|skip|repeat|resume|end|save|do_again",
            },
            "title": {"type": "STRING", "description": "For start and save: the request, short"},
            "steps": {
                "type": "ARRAY",
                "description": "For start. what and check in the user's language",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "what": {"type": "STRING"},
                        "tool": {"type": "STRING", "description": "Its exact name"},
                        "action": {
                            "type": "STRING",
                            "description": "The tool's action, if it has one",
                        },
                        "check": {
                            "type": "STRING",
                            "description": "How one sees that it worked",
                        },
                    },
                    "required": ["what", "tool", "check"],
                },
            },
            "step": {"type": "INTEGER", "description": "Its number, from 1"},
            "arguments": {
                "type": "STRING",
                "description": (
                    "One JSON object. For step: the tool's arguments. For save: what "
                    'changes next time, with its value now, {"month": "March"}. For '
                    "do_again: the new values"
                ),
            },
            "id": {"type": "STRING", "description": "A list that is not running; for do_again the skill"},
        },
        "required": ["action"],
    },
    "handler": handle,
}
