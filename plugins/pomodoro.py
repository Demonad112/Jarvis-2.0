"""
JARVIS plugin — Pomodoro focus timer.

Runs the classic Pomodoro technique entirely in the background: a focus
block (default 25 min), then a short break (default 5 min), with a longer
break after every 4th focus block. When each phase ends JARVIS *speaks* —
"time for a break", "back to work" — through the live speech channel, so
the user never has to watch a clock.

The time itself is kept by core/focus.py, which also has the block that is
started in the Development view: there is one timer, so "how many minutes are
left" and "stop the timer" mean that one too. Every completed focus block is
logged there, so the user can ask "how much have I focused today?" and JARVIS
remembers across sessions.

Pure Python, no third-party dependency, works on every OS and in every
language (the spoken lines are phrased by Gemini in the user's language;
the HUD panel stays language-neutral: emojis + numbers).
"""

import time

from core import focus

PLUGIN = {
    "name": "pomodoro",
    "description": (
        "Runs a POMODORO focus timer in the background and speaks when it is "
        "time for a break or time to get back to work, and remembers how much "
        "the user has focused today. Use for: 'start a pomodoro', 'start a "
        "50 minute focus session', 'stop the timer', 'how much have I focused "
        "today', 'how many minutes are left'. This is a repeating focus/break "
        "timer with study tracking — do "
        "NOT use the 'reminder' tool (that is for one-off OS notifications) or "
        "'agent_task' for these requests."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": (
                    "What to do: 'start' to begin a focus timer, 'stop' to end "
                    "it, 'status' for how much time is left in the current "
                    "phase, 'stats' for today's total focus. Default 'start'."
                ),
            },
            "work_minutes": {
                "type": "INTEGER",
                "description": "Length of a focus block in minutes (default 25).",
            },
            "break_minutes": {
                "type": "INTEGER",
                "description": "Length of a short break in minutes (default 5).",
            },
            "task": {
                "type": "STRING",
                "description": "Optional: what the user is focusing on (logged per task).",
            },
        },
        "required": [],
    },
}

# ── HUD helpers (all no-ops when player is None) ──────────────────────────────


def _log(player, msg: str) -> None:
    if player:
        try:
            player.write_log(msg)
        except Exception:
            pass


def _panel(player, title: str, text: str) -> None:
    if player:
        try:
            player.show_content(title, text, key="pomodoro")
        except Exception:
            pass


def _say(player, instruction: str) -> None:
    """Ask JARVIS to speak (thread-safe; phrased in the user's language)."""
    if player and hasattr(player, "request_say"):
        try:
            player.request_say(instruction)
        except Exception:
            pass


def _mmss(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    return f"{seconds // 60}:{seconds % 60:02d}"


def _bar(frac: float, width: int = 18) -> str:
    """A language-neutral block progress bar."""
    frac = max(0.0, min(1.0, frac))
    filled = int(round(frac * width))
    return "▓" * filled + "░" * (width - filled)


def _remember_focus() -> None:
    """Overwrite a single rolling memory note with today's focus total, so JARVIS
    can answer 'how much did I focus' in a later conversation. One fixed key →
    it replaces the previous value instead of piling up (memory never bloats)."""
    try:
        from memory.memory_manager import remember

        s = focus.timer().today()
        if s.get("sessions"):
            remember(
                "focus_today",
                f"Focused for {s['minutes']} minutes across {s['sessions']} "
                f"pomodoro session(s) on {s['date']}.",
                "notes",
            )
    except Exception:
        pass


# ── what is shown and said while the timer runs ──────────────────────────────


class _Aloud(focus.Teller):
    every = 1.0  # a live countdown

    def __init__(self, player) -> None:
        self._player = player

    def tick(self, block: focus.Block) -> None:
        total = max(0.001, block.ends - block.began)
        remaining = max(0.0, block.ends - time.time())
        icon, label = ("🎯", "FOCUS") if block.phase == "focus" else ("☕", "BREAK")
        frac = 1.0 - remaining / total
        stats = focus.timer().today()
        body = (
            f"{icon}  {label}\n\n"
            f"      {_mmss(remaining)}\n\n"
            f"{_bar(frac)}  {int(frac * 100)}%"
        )
        if block.task and block.phase == "focus":
            body += f"\n\n📌 {block.task}"
        body += f"\n\n✅ Today: {stats['sessions']} sessions · {stats['minutes']} min"
        _panel(self._player, f"🍅 {label} · {_mmss(remaining)}", body)

    def finished(self, minutes: int, rest: int, long: bool) -> None:
        _remember_focus()
        _say(
            self._player,
            f"A {minutes}-minute focus block just finished. Briefly congratulate "
            f"the user and tell them to take a {rest}-minute "
            f"{'long ' if long else ''}break. Keep it to one short sentence.",
        )

    def rested(self) -> None:
        _say(
            self._player,
            "The break is over. Briefly and encouragingly tell the user it's "
            "time to start the next focus block. One short sentence.",
        )
        _log(self._player, "JARVIS: The next focus block started.")

    def over(self) -> None:
        _remember_focus()
        stats = focus.timer().today()
        _panel(
            self._player,
            "🍅 POMODORO",
            f"⏹ Stopped\n\n✅ Today: {stats['sessions']} sessions · {stats['minutes']} min",
        )


# ── entry point ───────────────────────────────────────────────────────────────


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters.get("action") or "start").strip().lower()
    timer = focus.timer()

    # -------- STATUS --------
    if action == "status":
        block = timer.now()
        if block is None:
            return "No pomodoro is running right now. Say 'start a pomodoro' to begin."
        remaining = _mmss(block.ends - time.time())
        label = "focus block" if block.phase == "focus" else "break"
        return f"You're in a {label} with {remaining} remaining."

    # -------- STATS --------
    if action == "stats":
        stats = timer.today()
        if not stats.get("sessions"):
            return "You haven't completed any focus sessions yet today."
        msg = (
            f"Today you've completed {stats['sessions']} focus "
            f"{'session' if stats['sessions'] == 1 else 'sessions'}, "
            f"{stats['minutes']} minutes in total."
        )
        tasks = stats.get("tasks") or {}
        if tasks:
            top = ", ".join(
                f"{k}: {v} min"
                for k, v in sorted(tasks.items(), key=lambda kv: -kv[1])[:3]
            )
            msg += f" Breakdown — {top}."
        return msg

    # -------- STOP --------
    if action == "stop":
        done = timer.stop()
        if done is None:
            return "No pomodoro session is currently running."
        return (
            f"Pomodoro stopped. You completed {done} focus "
            f"{'block' if done == 1 else 'blocks'} this run."
        )

    # -------- START --------
    def _clamp(val, default, lo, hi):
        try:
            return max(lo, min(hi, int(val)))
        except (TypeError, ValueError):
            return default

    work_min = _clamp(parameters.get("work_minutes"), 25, 1, 180)
    break_min = _clamp(parameters.get("break_minutes"), 5, 1, 60)
    task = (parameters.get("task") or "").strip()[:60]

    if not timer.start(work_min, task, rest=break_min, teller=_Aloud(player)):
        block = timer.now()
        phase = block.phase if block else "focus"
        return f"A pomodoro is already running — you're in a {phase} phase."
    _log(player, f"JARVIS: Focus block started — {work_min} min.")

    return (
        f"Starting a {work_min}-minute focus block"
        + (f" on {task}" if task else "")
        + f". I'll let you know when it's time for your {break_min}-minute break."
    )
