"""The tool for requests with several steps. The list itself is in
core/work_list; action=step never gets here, main.py makes it a call of the
step's own tool."""

from __future__ import annotations

from core import cards, work_list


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
        "in words first. Not for one or two steps."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "start|step|status|skip|repeat|resume|end",
            },
            "title": {"type": "STRING", "description": "For start: the request, short"},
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
                "description": "For step: the tool's arguments as one JSON object",
            },
            "id": {"type": "STRING", "description": "A list that is not running"},
        },
        "required": ["action"],
    },
    "handler": handle,
}
