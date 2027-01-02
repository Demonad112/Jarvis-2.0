"""What the windows show in the tests of their look, in three languages.

    python design/look_data.py

The texts are made by the core itself (settings, cards, lists, panels, the
setup) from made-up facts, so the tests see texts as long as the real ones. The
result is desktop/crates/app/src/assistant/tests/windows.json. Run it again when
texts of the core have changed a lot; nothing breaks when it is a little old.
Nothing of the person is read: it works in a new, empty profile.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
RESULT = ROOT / "desktop/crates/app/src/assistant/tests/windows.json"
NOW = datetime(2026, 12, 29, 8, 30)

# What a person would have written, so it is not in locales/ui.
TOLD = {
    "en": {
        "items": (
            "Send Mark the quote for the kitchen",
            "Call the insurance about the car",
            "Book the train to Vienna",
        ),
        "meeting": "Call with Ana about the kitchen",
        "all_day": "Holiday of the school",
        "about": "Colours of the doors, date of the delivery, what is still to be paid",
        "mail": "Offer for the kitchen, second version",
        "note": "the table of prices, sheet 3",
        "fact": "Prefers short answers and calls before noon.",
        "work": "Compare three offers for the kitchen",
        "steps": ("Read the three offers", "Put the prices into a table", "Write to Mark"),
        "answer": "It is 14 degrees in Vienna and dry until the evening. "
        "Your train leaves at 09:12 from platform 4.",
        "city": ("Vienna", "Austria"),
        "copied": "please have a look at the offer that I sent you on friday",
        "lesson": ("How a heat pump works", "The cold side takes heat in",
                   "Outside, a very cold liquid takes warmth from the air, even in winter, and becomes a gas.",
                   ("The liquid is colder than the air", "So warmth flows into it")),
    },
    "ru": {
        "items": (
            "Отправить Марку предложение по кухне",
            "Позвонить в страховую насчёт машины",
            "Купить билеты на поезд до Вены",
        ),
        "meeting": "Созвон с Анной насчёт кухни",
        "all_day": "Каникулы в школе",
        "about": "Цвет дверей, дата доставки, что ещё нужно оплатить",
        "mail": "Предложение по кухне, вторая версия",
        "note": "таблица с ценами, лист 3",
        "fact": "Предпочитает короткие ответы и звонки до полудня.",
        "work": "Сравнить три предложения по кухне",
        "steps": ("Прочитать три предложения", "Занести цены в таблицу", "Написать Марку"),
        "answer": "В Вене 14 градусов, до вечера без дождя. "
        "Ваш поезд отправляется в 09:12 с четвёртого пути.",
        "city": ("Вена", "Австрия"),
        "copied": "посмотрите пожалуйста предложение которое я отправил в пятницу",
        "lesson": ("Как работает тепловой насос", "Холодная сторона забирает тепло",
                   "Снаружи очень холодная жидкость забирает тепло у воздуха, даже зимой, и становится газом.",
                   ("Жидкость холоднее воздуха", "Поэтому тепло переходит в неё")),
    },
    "uz": {
        "items": (
            "Markka oshxona boʻyicha taklifni yuborish",
            "Mashina boʻyicha sugʻurtaga qoʻngʻiroq qilish",
            "Venaga poyezd chiptasini olish",
        ),
        "meeting": "Anna bilan oshxona haqida suhbat",
        "all_day": "Maktabda taʼtil",
        "about": "Eshiklarning rangi, yetkazib berish sanasi, yana nima toʻlanishi kerak",
        "mail": "Oshxona boʻyicha taklif, ikkinchi variant",
        "note": "narxlar jadvali, 3-varaq",
        "fact": "Qisqa javoblarni va tushgacha qoʻngʻiroqni afzal koʻradi.",
        "work": "Oshxona boʻyicha uchta taklifni solishtirish",
        "steps": ("Uchta taklifni oʻqish", "Narxlarni jadvalga kiritish", "Markka yozish"),
        "answer": "Venada 14 daraja, kechgacha yomgʻir yoʻq. "
        "Poyezdingiz 09:12 da toʻrtinchi yoʻldan joʻnaydi.",
        "city": ("Vena", "Avstriya"),
        "copied": "iltimos juma kuni yuborgan taklifimni koʻrib chiqing",
        "lesson": ("Issiqlik nasosi qanday ishlaydi", "Sovuq tomon issiqlikni oladi",
                   "Tashqarida juda sovuq suyuqlik havodan, hatto qishda ham, issiqlik oladi va gazga aylanadi.",
                   ("Suyuqlik havodan sovuqroq", "Shuning uchun issiqlik unga oʻtadi")),
    },
}


def weather() -> dict:
    """A forecast with rain and frost, as `weather_for` gives it."""
    days = [NOW.date() + timedelta(days=i) for i in range(7)]
    hours = [f"{day}T{hour:02d}:00" for day in days for hour in range(24)]
    warm = [round(6 + 6 * (1 - abs(i % 24 - 15) / 12) - i / 24, 1) for i in range(168)]
    return {
        "utc_offset_seconds": 3600,
        "current": {
            "time": f"{NOW:%Y-%m-%dT%H:%M}",
            "temperature_2m": 9.4,
            "apparent_temperature": 7.1,
            "relative_humidity_2m": 81,
            "wind_speed_10m": 14.0,
            "wind_direction_10m": 250,
            "pressure_msl": 1013.0,
            "weather_code": 2,
            "is_day": 1,
        },
        "hourly": {
            "time": hours,
            "temperature_2m": warm,
            "precipitation_probability": [(i * 7) % 90 for i in range(168)],
            "precipitation": [0.0] * 168,
        },
        "daily": {
            "time": [str(day) for day in days],
            "weather_code": [2, 61, 95, 3, 73, 45, 0],
            "temperature_2m_min": [3, 2, 1, 0, -4, -6, -3],
            "temperature_2m_max": [12, 11, 9, 6, 1, -1, 4],
            "precipitation_probability_max": [10, 80, 90, 20, 70, 5, 0],
            "precipitation_sum": [0.0, 4.2, 11.8, 0.1, 3.0, 0.0, 0.0],
            "sunrise": [f"{day}T07:44" for day in days],
            "sunset": [f"{day}T16:09" for day in days],
            "uv_index_max": [0.8] * 7,
        },
    }


class Computer:
    """In place of the samplers: the same numbers every time."""

    load = {
        "cpu": 34.0,
        "ram": 78.0,
        "gpu": 12.0,
        "disk": 93.0,
        "ghz": 3.4,
        "ram_used": 12.4,
        "ram_total": 15.9,
        "disk_free": 31.0,
        "uptime": 3 * 3600 + 720,
        "down": 12.4,
        "up": 1.1,
        "nproc": 312,
        "batt": 64.0,
        "plugged": False,
        "cores": [22.0, 48.0, 31.0, 95.0, 12.0, 71.0, 8.0, 40.0],
        "top": [
            {"pid": 10, "name": "chrome.exe", "cpu": 9.1, "mb": 2410.0},
            {"pid": 11, "name": "jarvis-core.exe", "cpu": 3.0, "mb": 412.0},
            {"pid": 12, "name": "MsMpEng.exe", "cpu": 1.2, "mb": 260.0},
            {"pid": 13, "name": "explorer.exe", "cpu": 0.4, "mb": 188.0},
            {"pid": 14, "name": "WINWORD.EXE", "cpu": None, "mb": 171.0},
        ],
    }
    battery = {
        "present": True,
        "percent": 64.0,
        "plugged": False,
        "secsleft": 8040,
        "health": 88.0,
    }

    def __init__(self, data: dict) -> None:
        import threading

        self.data, self.stop = data, threading.Event()

    def start(self) -> None:
        pass

    def snapshot(self) -> tuple:
        if self.data is Computer.battery:
            return dict(self.data), [90 - i * 26 / 59 for i in range(60)]
        wave = [30 + (i * 13) % 40 for i in range(60)]
        kinds = ("cpu", "ram", "gpu", "disk", "down", "up")
        return dict(self.data), {
            kind: [v * (0.1 if kind in ("down", "up") else 1) for v in wave]
            for kind in kinds
        }


def _day(told: dict):
    """A day with a meeting soon and something due, for core.day_brief."""
    from core import cards, open_items
    from core.day_brief import Day
    from core.day_sources import Event, Mail, Person

    at = lambda hour, minute=0: NOW.replace(hour=hour, minute=minute)  # noqa: E731
    meeting = Event(
        "e1",
        told["meeting"],
        at(8, 40),
        at(9, 30),
        people=(Person("Ana Kovacs", "ana@example.org"), Person("Mark", "m@example.org")),
        about=told["about"],
    )
    sources = SimpleNamespace(
        events=lambda start, end: [
            Event("e0", told["all_day"], at(0), at(0) + timedelta(days=1), all_day=True),
            meeting,
        ],
        last_mail=lambda _event: Mail(told["mail"], "Ana Kovacs", NOW - timedelta(days=1)),
        open_items=lambda _now: open_items.listing(),
        reminders=lambda _now: [(at(18, 30), told["items"][2])],
        stopped_at=lambda: {"note": told["note"], "at": (NOW - timedelta(days=1)).timestamp()},
    )
    clock = [NOW]
    board = cards.Board(lambda: clock[0].timestamp())
    board.listen(lambda: None)
    day = Day(
        board,
        show=lambda *_text: None,
        ask=lambda _text: None,
        open_list=lambda: None,
        finished=lambda _day: [told["work"]],
        now=lambda: clock[0],
        sources=sources,
    )
    return board, day, clock, meeting


def development(told: dict) -> dict:
    """The Development view and the demo board, filled by the parts of the core
    that do it."""
    from core import focus, instant_commands, outcome, stopped_at
    from core.i18n import t
    from jarvis_core import focus_card
    from jarvis_core.remote import m

    project = told["work"]

    def view(asks: bool) -> m.DevelopmentShown:
        info = m.DevelopmentInfo(
            project="" if asks else project,
            folder="C:\\Users\\Mark\\Documents\\Kitchen",
            asks=asks,
            projects=[project, told["city"][0]],
            push_to_talk=not asks,
            keys="Ctrl+Space",
        )
        return m.DevelopmentShown(now=[info])

    def start(**more) -> m.FocusShown:
        given = {
            "stopped": focus_card._stopped(project, NOW),
            "due": focus_card._due(NOW, None),
            "timer": [],
            "last": "",
            "minutes": focus.MINUTES,
            "shortcut": "Visual Studio Code",
        }
        return m.FocusShown(now=[m.FocusInfo(**given | more)])

    stopped_at.forget()
    empty = start(
        due=t("Nothing with a date is known."),
        shortcut="",
    )
    stopped_at.note(topic=told["about"], project=project, now=NOW - timedelta(days=1))
    began = NOW.timestamp() - 600
    block = focus.Block("focus", focus.MINUTES, project, began, began + 1500)
    ended = focus.Ended("missed", focus.MINUTES, 0, project, NOW.timestamp())

    def action(asked: str, command: str, result: str) -> m.ActionTold:
        fast = instant_commands.match(command) or instant_commands.FastMatch(
            "open_app", {}, "Opening {app}.", {"app": asked}
        )
        receipt = instant_commands.receipt_of(fast, result, t)
        return m.ActionTold(asked=asked, status=receipt.status, text=receipt.text)

    volume = ("volume 30", "volume 30")
    return {
        "development choose": view(True),
        "development on": view(False),
        "focus empty": empty,
        "focus start": start(last=focus_card._last(ended, NOW)),
        "focus running": start(timer=[focus_card._running(block, NOW.timestamp())]),
        "action opened": action(
            "Visual Studio Code", "", outcome.unverified("open_app", "-")
        ),
        "action done": action(*volume, outcome.done("computer_settings", volume=30)),
        "action unverified": action(
            *volume,
            outcome.unverified("computer_settings", "-", volume=12, asked=30),
        ),
        "action failed": action(
            *volume, outcome.failed("computer_settings", "no device")
        ),
        "action pending": action(*volume, "[CONFIRMATION_PENDING]"),
        "action blocked": action(*volume, "Action cancelled: Computer control is Off."),
    }


def windows(language: str) -> dict[str, dict]:
    """Name of the window: the message of the core that fills it."""
    from core import cards, day_brief, open_items, tool_policy, work_list
    from core.i18n import t
    from jarvis_core import remote, setup_view
    from jarvis_core.remote import m
    from jarvis_core.records import Records
    from jarvis_core.settings import Settings
    from memory.config_manager import save_ui_language
    from plugins import _live_panels_data as data

    save_ui_language(language)
    told, sent = TOLD[language], []
    ui = SimpleNamespace(
        _gateway=SimpleNamespace(emit=lambda one: sent.append(one) or True),
        auth_locked=False,
        task_engine=None,
    )
    found: dict[str, object] = {}

    for item in open_items.listing():
        open_items._write([])
    for number, text in enumerate(told["items"]):
        due = NOW - timedelta(hours=1) + timedelta(hours=number * 5)
        open_items.add(text, due=f"{due:%Y-%m-%dT%H:%M}", person="Mark" * (not number))

    # The cards, each made by the part of the core that owns it.
    board, day, clock, meeting = _day(told)
    made = {}
    day.plan()
    day._look(NOW)
    made["plan"] = day._plan_card(NOW)
    made["meeting"] = day._meeting_card(meeting, NOW)
    clock[0] = NOW.replace(hour=18, minute=5)
    day._show_evening(clock[0])
    made["evening"] = next(e.card for e in board._queue if e.card.kind == "evening")
    open_items.add_due_cards(board, NOW)
    made["due"] = next(e.card for e in board._queue if e.card.kind == "due")
    Card, Button = cards.Card, cards.Button
    made["fact"] = Card(
        "fact",
        t("Remember this?"),
        (told["fact"],),
        (Button(t("Remember")), Button(t("No"))),
    )
    steps = [work_list.Step(text, "web_search") for text in told["steps"]]
    work = work_list.WorkList(told["work"], steps)
    work.steps[0].state = work_list.DONE
    made["work"] = Card(
        "work",
        t("Unfinished work"),
        (work.title, work_list.progress(work)),
        (Button(t("Continue")), Button(t("Drop"))),
        t("JARVIS ended before all steps were done."),
    )
    for name, card in made.items():
        cards._board = SimpleNamespace(view=lambda card=card: (("c1", card), 2))
        found[f"card {name}"] = remote.RemoteUi._cards(ui)

    title, detail = tool_policy._computer_question(
        "file_controller",
        "delete",
        {"action": "delete", "path": "C:/Users/Mark/Documents/offer-old.docx"},
    )
    found["question delete"] = m.Question(
        id="q",
        nonce="n",
        title=title,
        detail=detail,
        danger="destructive",
        trust="",
    )
    hands = tool_policy._hands_decision(
        "computer_control", "type", {"text": told["copied"], "app": "Word"}
    )
    found["question hands"] = m.Question(
        id="q",
        nonce="n",
        title=hands.title,
        detail=hands.detail,
        danger="high",
        trust=t("the mouse and keyboard in {program}", program="Word"),
    )

    place = {"name": told["city"][0], "country": told["city"][1]}
    for panel in (
        data.weather_panel(place, weather()),
        data.system_panel(Computer(Computer.load)),
        data.battery_panel(Computer.battery),
    ):
        remote.RemoteUi.show_panel(ui, panel)
        found[f"panel {panel.key}"] = sent.pop()

    records = Records(ui)
    for page in ("items", "meter"):
        remote.RemoteUi._show_sheet(ui, records.sheet(page))
        found[f"list {page}"] = sent.pop()

    pages = [remote._page(page) for page in Settings(ui).pages()]
    found["settings"] = m.SettingsShown(language=language, pages=pages)
    found["setup"] = setup_view.offer(t, language, only_model=False)
    title, heading, text, points = told["lesson"]
    found["lesson"] = m.LessonShown(
        title=title,
        playing="playing",
        number=2,
        count=5,
        heading=heading,
        text=text,
        shapes=[],
        focus=[],
        pictures=[],
        searching=False,
        points=list(points),
        quiz=[],
    )
    found["text"] = m.Content(key="", title=told["work"], text=told["answer"])
    found |= development(told)
    result = {
        name: {"type": one.type, "payload": one.model_dump(mode="json")}
        for name, one in found.items()
    }
    result["words"] = {
        "answer": told["answer"],
        "heard": told["items"][0],
        "copied": told["copied"],
    }
    return result


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="jarvis-look-") as profile:
        os.environ["JARVIS_PROFILE_DIR"] = os.environ["JARVIS_DATA_DIR"] = profile
        sys.path.insert(0, str(ROOT))
        import psutil

        psutil.virtual_memory = lambda: SimpleNamespace(total=16 * 2**30)
        made = {language: windows(language) for language in TOLD}
    lines = {
        language: ",\n".join(
            f"  {json.dumps(name)}: {json.dumps(one, ensure_ascii=False)}"
            for name, one in found.items()
        )
        for language, found in made.items()
    }
    text = ",\n".join(f' "{one}": {{\n{all_}\n }}' for one, all_ in lines.items())
    text = f"{{\n{text}\n}}"
    # Paths of this computer say nothing about the look.
    text = text.replace(profile, "C:/JARVIS").replace(str(Path.home()), "C:/Users/Mark")
    RESULT.write_text(text + "\n", encoding="utf-8")
    print(f"{RESULT.relative_to(ROOT)}: {len(text) // 1024} KB")


if __name__ == "__main__":
    main()
