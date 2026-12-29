"""A chore that worked is saved as a skill and done again (core/chores)."""

import json
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

from core import chores, confirm, outcome, skills, tool_policy, trust, work_list
from core.system import lock, target
from core.tool_gateway import Tool
from core.tool_policy import ALLOW, DENY, evaluate
from core.work_list import DONE, UNVERIFIED, Step
from tests.test_tool_policy import gate, jarvis, settings  # noqa: F401
from tests.test_work_list import lists, path, restart, states, text, work  # noqa: F401

MARCH = [
    {"what": "Make the folder March", "tool": "pomodoro", "action": "make", "check": "it is there"},
    {"what": "Tell Ana", "tool": "my_tool", "check": "it was sent"},
    {"what": "Write the note", "tool": "pomodoro", "action": "write", "check": "it can be read"},
]


@pytest.fixture(autouse=True)
def own(tmp_path, monkeypatch, lists):  # noqa: F811
    """The person's skills; the shipped ones are not looked at."""
    folder = tmp_path / "skills"
    monkeypatch.setattr(skills, "own_dir", lambda: folder)
    monkeypatch.setattr(skills, "shipped_dir", lambda: tmp_path / "none")
    monkeypatch.setattr(skills, "_off", lambda: {})
    monkeypatch.setattr(trust, "_grants", {})
    monkeypatch.setattr(trust, "_requests_since_outside", 2)
    monkeypatch.setattr(lock, "watch", lambda _ended: True)
    monkeypatch.setattr(lock, "locked", lambda: False)
    monkeypatch.setattr(work_list, "FRONT_WAIT", 0.15)
    monkeypatch.setattr(work_list, "REPORT_WAIT", 0.3)
    return folder


def step(tool="pomodoro", action="", what="Do it", state=DONE, place=None, **args):
    return Step(what, tool, action, "it worked", state, args=args, ran_here=True, place=place)


def on_disk(folder):
    return "\n".join(f.read_text(encoding="utf-8") for f in folder.rglob("*") if f.is_file())


def wait_for(what):
    until = time.monotonic() + 5
    while not what() and time.monotonic() < until:
        time.sleep(0.005)
    assert what()


@pytest.fixture
def march(work, gate):  # noqa: F811
    """The list was done once, for March; `save` asks and presses."""

    def run():
        work.do("start", title="Report for March", steps=MARCH)
        work.step(1, path="C:/Reports/March", name="March")
        work.step(2, text="The report is there", confirmed=True)
        gate.press(True)
        # The answer is counted on a thread of its own.
        wait_for(lambda: states()[1] == DONE)
        work.step(3, text="hello")
        trust.begin_request()  # the person says "save that"
        work.ran.clear()
        work.jarvis.spoken.clear()

    def save(yes=True, **blanks):
        said = work.do("save", arguments=json.dumps(blanks or {"month": "March"}))
        if "CONFIRMATION_PENDING" not in said:
            return said
        shown = confirm._pending.detail
        gate.press(yes)
        if yes:
            wait_for(lambda: work.jarvis.spoken)
        return shown

    def again(**values):
        (one,) = skills.every()
        return work.do("do_again", id=one.id, arguments=json.dumps(values))

    run()
    return SimpleNamespace(run=run, save=save, again=again)


# ── saving ───────────────────────────────────────────────────────────────────


def test_what_is_shown_is_exactly_what_is_saved(march, work, own, gate):  # noqa: F811
    shown = march.save()
    (made,) = skills.every()
    assert made.own and made.name == "Report for (month)"
    assert shown.endswith("\n\n" + made.text)
    assert f"Name: {made.name}" in shown and f"When to use it: {made.about}" in shown
    assert 'Arguments: {"path": "C:/Reports/{{month}}", "name": "{{month}}"}' in made.text
    assert "1. Make the folder {{month}}" in made.text and "Blanks: month" in made.text
    assert "March" not in on_disk(own)
    # An answer that was given for that run is no answer for the next one.
    assert "confirmed" not in made.text
    (said,) = work.jarvis.spoken
    assert "status=done" in said and made.id in said


def test_nothing_is_saved_without_the_yes(march, own, gate):  # noqa: F811
    march.save(yes=False)
    assert not own.exists()
    assert gate.shown[-1][0] == "Save these steps as a skill of yours?"


def test_only_the_window_may_say_yes(march, work, own):
    work.do("save", arguments='{"month": "March"}')
    asked = confirm._pending
    assert asked.risk == confirm.Risk.HIGH and asked.trust is None
    assert not confirm.approve(asked.id, confirm.RemoteApprover("telegram:1")).ok
    # What is waiting is a text of its own: another list changes nothing in it.
    work_list.lists().all()[0].steps[0].args["name"] = "something else"
    assert "something else" not in asked.args["text"]


def test_a_request_that_read_something_from_outside_saves_nothing(march, own):
    """A page cannot ask for it: the person has to, after having heard of it."""
    trust.note_outside()
    assert evaluate("work_list", {"action": "save"}).outcome == DENY
    assert "text from outside" in march.save()
    trust.begin_request()
    assert evaluate("work_list", {"action": "save"}).outcome == ALLOW


def test_only_a_run_that_went_to_its_end_is_saved(work, gate):  # noqa: F811
    assert "no finished work list" in work.do("save")
    work.says["write"] = [outcome.failed("x", "no"), outcome.failed("x", "no")]
    work.do("start", title="Trip", steps=[MARCH[0], MARCH[0], MARCH[2]])
    work.step(1)
    work.step(2)
    assert "no finished work list" in work.do("save")
    work.step(3)
    work.step(3)
    work.do("skip", step=3)
    gate.press(True)
    assert '"Trip" did not go to its end' in work.do("save")


def test_after_a_restart_the_arguments_are_not_known(march, work, monkeypatch, path):  # noqa: F811
    restart(monkeypatch, path)
    assert "has to be done once more" in work.do("save")


def test_a_blank_needs_the_value_that_was_used(march):
    assert "no step holds the value given for: month" in march.save(month="May")
    assert "two blanks have the same value" in march.save(a="March", b="March")
    assert "every blank needs a short name" in march.save(**{"a}} b": "March"})


# ── no secret is saved ───────────────────────────────────────────────────────

ORDINARY = "sunflower"  # no pattern can tell


@pytest.mark.parametrize(
    "one",
    [
        step(password=ORDINARY),
        step(userPassword=ORDINARY),
        step(login={"user": "addy", "pass": ORDINARY}),
        step(headers=[{"X-Auth-Token": ORDINARY}]),
        step(пароль=ORDINARY),
        step(pin=4821),
        step(url=f"https://addy:{ORDINARY}@example.com/"),
        step(url=f"https://example.com/?a=1&token={ORDINARY}"),
        step(note="the key is sk-abcdefghijklmnopqrstuvwx1234"),
        step(note="use Tr0ub4dor&3 there"),
        step(note="9f86d081884c7d659a2feaa0c55ad015"),
        step(note="Your verification code is 482913"),
        # Typed into a program: nobody can tell what it is.
        step("computer_control", "type", place="notepad.exe", text=ORDINARY),
        step("computer_control", "smart-type", place="notepad.exe", text=ORDINARY),
        step("computer_control", "press", place="notepad.exe", key="7"),
        step("computer_settings", "type_text", place="notepad.exe", value=ORDINARY),
        step("browser_control", "smart_type", description="the box", text=ORDINARY),
    ],
)
def test_no_password_or_secret_is_saved(one):
    said = f"Type {ORDINARY} there"
    others = [replace(one, args={**one.args}, what=said), step(b=1), step(c=2)]
    values = [str(v) for _, v in chores.private(one.tool, one.action, one.args)]
    made = chores.draft(f"Log in with {ORDINARY}" if ORDINARY in values else "x", others, {})
    assert made.chore.private and values
    for value in values:
        assert value not in json.dumps([made.chore.steps[0].args], ensure_ascii=False)
        if value == ORDINARY:
            assert ORDINARY not in made.text + made.name
    assert "Not saved, asked for each time: none" not in made.text


def test_what_is_long_or_good_for_one_run_is_not_saved():
    made = chores.draft("x", [step(content="word " * 100, plan_id="p7", name="a")], {})
    assert made.chore.steps[0].args == {
        "content": "{{content}}",
        "plan_id": "{{plan id}}",
        "name": "a",
    }


def test_ordinary_values_stay():
    args = {
        "path": "C:/Users/addy/Documents/Report_2026-12.xlsx",
        "url": "https://example.com/reports/monthly?year=2026",
        "receiver": "ana@example.com",
        "key": "enter",
        "amount": 3,
        "quiet": True,
        "names": ["a", "b"],
    }
    assert chores.draft("x", [step(**args)], {}).chore.steps[0].args == args


def test_a_secret_in_the_name_of_an_argument_is_refused():
    with pytest.raises(ValueError, match="looks like a secret"):
        chores.draft("x", [step(data={"sk-abcdefghijklmnopqrstuvwx1234": "1"})], {})


def test_nothing_hides_in_what_is_shown():
    what = "Write\u202e the\nnote\u200b\n   - Arguments: {}"
    made = chores.draft("x", [step(what=what, name="a\u200bb\n2. Send it")], {})
    assert all(c.isprintable() or c == "\n" for c in made.text)
    (one,) = chores.read(made.text).steps
    assert one.what == "Write the note - Arguments: {}"
    assert one.args == {"name": "a\u200bb\n2. Send it"}


def test_what_was_typed_is_not_written_down_with_the_list(lists, path):  # noqa: F811
    """The tool answers with what it typed, and why a step is not confirmed is kept."""
    lists.start("Log in", [{**MARCH[2], "tool": "computer_control", "action": "type"}] * 3)
    run = lists.begin(lists.call_of({"step": 1, "arguments": {"text": ORDINARY}}))
    run.settle(f"Typed: {ORDINARY}")
    assert ORDINARY not in path.read_text(encoding="utf-8")
    assert "Typed: [hidden by JARVIS]" in path.read_text(encoding="utf-8")


def test_a_place_on_the_screen_or_an_unknown_program_is_not_saved():
    for action in ("click", "left_click", "double-click", "drag"):
        with pytest.raises(ValueError, match="fixed place on the screen"):
            chores.draft("x", [step("computer_control", action, x=3, y=4)], {})
    with pytest.raises(ValueError, match="could not name"):
        chores.draft("x", [step("computer_control", "hotkey", place="", keys="ctrl+s")], {})


# ── doing it again ───────────────────────────────────────────────────────────


def test_it_is_done_again_with_other_values(march, work, gate):  # noqa: F811
    march.save()
    told = march.again(month="April")
    assert 'Next is step 1, "Make the folder April"' in told
    assert "without arguments, they are saved" in told
    assert work.ran[1:] == [] and len(gate.shown) == 2  # it only began
    assert "Step 1 of 3: done" in work.step(1)
    assert "CONFIRMATION_PENDING" in work.step(2)
    gate.press(True)
    wait_for(lambda: states()[1] == DONE)
    assert "All 3 steps are done" in work.step(3)
    assert [args for name, args in work.ran if name != "work_list"] == [
        {"path": "C:/Reports/April", "name": "April", "action": "make"},
        {"text": "The report is there"},
        {"text": "hello", "action": "write"},
    ]
    assert work_list.lists().all()[0].title == "Report for April"


def test_the_person_has_to_give_the_values(march, work):
    march.save()
    assert "Ask the user for: month" in march.again()
    assert "there is no blank year" in march.again(month="April", year="2027")
    assert "a value has to be a text" in march.again(month={"a": 1})
    assert "no saved chore with this id. There are: report-for-month" in work.do(
        "do_again", id="other"
    )
    assert len(work_list.lists().all()) == 1 and work.ran == []


def test_the_model_cannot_change_a_saved_step(march, work):
    march.save()
    march.again(month="April")
    assert "there is no blank path" in work.step(1, path="C:/Windows")
    assert "there is no blank action" in work.step(1, action="delete")
    assert "there is no blank confirmed" in work.step(1, confirmed=True)
    assert work.ran == [] and states() == ["waiting"] * 3
    # Saying the same once more is no change.
    assert "Step 1 of 3: done" in work.step(1, name="April", action="make")


def test_a_value_brings_no_blank_and_no_argument_of_its_own(march, work):
    march.save()
    assert "cannot hold a blank" in march.again(month="{{month}}")
    evil = 'x", "path": "C:/Windows'
    march.again(month=evil)
    work.step(1)
    assert work.ran == [
        ("pomodoro", {"path": f"C:/Reports/{evil}", "name": evil, "action": "make"})
    ]


def test_a_secret_is_asked_for_each_time_and_not_written_down(lists, path, work):  # noqa: F811
    made = chores.draft("Log in", [step(password=ORDINARY), step(b=1), step(c=1)], {})
    skills.create(made.name, "about", made.text)
    told = work.do("do_again", id="log-in", arguments="{}")
    assert "arguments that give only: password. Ask the user" in told
    assert "step 1 needs, as arguments: password" in work.step(1)
    work.step(1, password="moonlight")
    assert work.ran == [("pomodoro", {"password": "moonlight"})]
    work.do("do_again", id="log-in", arguments='{"password": "moonlight"}')
    assert "moonlight" not in path.read_text(encoding="utf-8")
    assert not any("moonlight" in line for line in work.lines)


# ── risky steps ──────────────────────────────────────────────────────────────


def test_risky_steps_ask_every_time_whatever_was_allowed(march, work, gate):  # noqa: F811
    march.save()
    trust.grant(trust.Scope("plugin:my_tool", "the plugin my_tool"))
    trust.grant(trust.Scope("hands:notepad.exe", "Notepad"))
    # The same call outside the chore runs without a question.
    before = len(gate.shown)
    trust.begin_request()
    trust.begin_request()
    work.jarvis.call("my_tool", text="hi")
    assert work.ran.pop() == ("my_tool", {"text": "hi"}) and len(gate.shown) == before
    for number in range(1, 4):
        trust.begin_request()
        trust.begin_request()
        march.again(month="April")
        work.step(1)
        assert "CONFIRMATION_PENDING" in work.step(2)
        assert len(gate.shown) == before + number
        # And nothing is offered for longer.
        assert confirm._pending.trust is None
        assert work.ran[-1][0] == "pomodoro"
        gate.press(True)
        wait_for(lambda: states()[1] == DONE)
        assert work.ran[-1][0] == "my_tool"
        work.step(3)
    assert set(trust._grants) == {"plugin:my_tool", "hands:notepad.exe"}


def test_every_key_press_asks_and_says_so(settings, gate, monkeypatch):  # noqa: F811
    monkeypatch.setattr(target, "program", lambda: "notepad.exe")
    asked = evaluate("computer_control", {"action": "hotkey", "keys": "ctrl+s"})
    assert trust.offered(asked.trust, "desktop")

    def ask():
        confirm.request("k", asked.title, asked.detail, lambda: "x", risk=asked.risk, trust=asked.trust)
        pending, confirm._pending = confirm._pending, None
        return pending

    assert "until your next request" in ask().detail
    with trust.every_time():
        pending = ask()
    assert "This allows only this one step." in pending.detail
    assert pending.trust is None and not pending.covers_request and pending.every_time


def test_a_no_ends_nothing_and_does_nothing(march, work, gate):  # noqa: F811
    march.save()
    march.again(month="April")
    work.step(1)
    work.step(2)
    gate.press(False)
    assert states() == ["done", "waiting", "waiting"]
    assert [name for name, _ in work.ran] == ["pomodoro"]


# ── a step that no longer fits ───────────────────────────────────────────────


@pytest.fixture
def save_file(work, monkeypatch, settings):  # noqa: F811
    """A chore that presses keys in Notepad, saved while Notepad was in front."""
    settings.access["access_level"] = "full"  # no question that could stop it
    front = SimpleNamespace(name="notepad.exe")
    monkeypatch.setattr(target, "program", lambda: front.name)
    work.jarvis.live._plugin_registry.names |= {"computer_control"}
    work.jarvis.live._action_registry.names -= {"computer_control"}
    keys = {"what": "Save it", "tool": "computer_control", "action": "hotkey", "check": "x"}
    work.do("start", title="Save the file", steps=[MARCH[0], keys, MARCH[2]])
    work.says["hotkey"] = ["Pressed ctrl+s"]  # this tool cannot confirm it
    for number, args in ((1, {}), (2, {"keys": "ctrl+s"}), (3, {})):
        work.step(number, **args)
    made = chores.draft("Save the file", work_list.lists().to_save().steps, {})
    skills.create(made.name, "about", made.text)
    work.ran.clear()
    return SimpleNamespace(front=front, text=made.text)


def test_a_changed_window_stops_it(save_file, work):
    assert "Program: notepad.exe" in save_file.text
    work.do("do_again", id="save-the-file")
    save_file.front.name = "excel.exe"
    work.step(1)
    told = work.step(2)
    assert "excel.exe is in front, and it was done in notepad.exe" in told
    assert "The saved chore has ended here" in told
    assert [args["action"] for _, args in work.ran] == ["make"]
    assert states() == ["done", "failed", "waiting"]
    # It is over, also when Notepad comes back.
    save_file.front.name = "notepad.exe"
    assert "no work list is running" in work.step(2) + work.step(3)
    assert len(work.ran) == 1


def test_an_unknown_window_stops_it_too(save_file, work):
    work.do("do_again", id="save-the-file")
    save_file.front.name = ""
    work.step(1)
    assert "JARVIS cannot name is in front" in work.step(2)
    assert len(work.ran) == 1


def test_what_the_tool_could_never_confirm_does_not_stop_it(save_file, work):
    assert "Confirmed by the tool: no" in save_file.text
    work.says["hotkey"] = ["Pressed ctrl+s"]
    work.do("do_again", id="save-the-file")
    work.step(1)
    assert "NOT confirmed" in work.step(2)
    assert "only 2 of 3 steps are done" in work.step(3)


def test_the_question_names_what_was_not_confirmed(save_file, work):
    work.do("save")
    assert "only if they worked: 2" in confirm._pending.detail


@pytest.mark.parametrize(
    "answer", [outcome.failed("x", "the folder is gone"), outcome.unverified("x", "?"), "ran"]
)
def test_a_step_that_goes_another_way_stops_it(march, work, answer):
    march.save()
    march.again(month="April")
    work.says["make"] = [answer]
    assert "The saved chore has ended here" in work.step(1)
    assert "no work list is running" in work.step(1) + work.step(2)
    assert len(work.ran) == 1 and work_list.lists().all()[0].state == "stopped"


@pytest.mark.parametrize(
    "schema,says",
    [
        (None, "there is no tool"),
        ({"properties": {"name": {}, "action": {}}}, "no longer takes 'path'"),
        ({"required": ["action", "where"]}, "now also needs 'where'"),
    ],
)
def test_a_tool_that_changed_stops_it_before_the_first_step(march, work, schema, says):
    march.save()
    work_list.lists().find_tool = lambda name: (
        Tool(name, print, schema=schema) if schema or name != "pomodoro" else None
    )
    told = march.again(month="April")
    assert says in told
    assert len(work_list.lists().all()) == 1 and work.ran == []


def test_a_value_of_the_wrong_kind_stops_it(work, lists):  # noqa: F811
    made = chores.draft("Wait", [step(minutes=25), step(b=1), step(c=1)], {"time": "25"})
    skills.create(made.name, "about", made.text)
    lists.find_tool = lambda name: Tool(
        name, print, schema={"properties": {k: {"type": "INTEGER"} for k in ("minutes", "b", "c")}}
    )
    work.do("do_again", id="wait", arguments='{"time": 30}')
    call = lists.call_of({"step": 1})
    assert call.args == {"minutes": "30"}  # the gateway makes a number of it
    work.do("do_again", id="wait", arguments='{"time": "soon"}')
    assert "'minutes' has to be integer" in work.step(1)
    assert work.ran == []


def test_the_step_after_an_opened_program_waits_for_it(save_file, work, lists):  # noqa: F811
    """open_app answers at once; the keys must not go to what is in front now."""
    reports = []

    def begins():
        reports.append(work_list.reporter())
        return outcome.started("open_app")

    work.says["make"] = [begins, begins]
    work.do("do_again", id="save-the-file")
    save_file.front.name = "explorer.exe"
    work.step(1)
    call = lists.call_of({"step": 2})

    def appears(_seconds, real=time.sleep):
        reports[0](outcome.done("open_app"))
        save_file.front.name = "notepad.exe"
        real(0.001)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(work_list.time, "sleep", appears)
        lists.ready(call)
    assert "Step 2 of 3: done" in work.step(2)
    # One that never reports stops it.
    work.do("do_again", id="save-the-file")
    work.step(1)
    assert "has not reported that it is done" in work.step(2)


def test_after_a_restart_it_is_over_and_not_offered(march, work, monkeypatch, path):  # noqa: F811
    march.save()
    march.again(month="April")
    work.step(1)
    found = restart(monkeypatch, path)
    assert found.all()[0].state == "stopped" and found.paused() == []
    assert found.situation() == ""


def test_stop_everything_ends_it(march, work):
    march.save()
    march.again(month="April")
    work_list.lists().stop()
    assert "no work list is running" in work.step(1)
    assert work.ran == []


# ── the text ─────────────────────────────────────────────────────────────────


def test_the_text_is_all_there_is(march, work):
    """What the person changes in the settings is what is done."""
    march.save()
    (made,) = skills.every()
    skills.change(made.id, text=made.text.replace("C:/Reports/", "D:/"))
    march.again(month="April")
    work.step(1)
    assert work.ran[0][1]["path"] == "D:/April"
    skills.remove(made.id)
    assert skills.every() == []


@pytest.mark.parametrize(
    "old,new,says",
    [
        ("   - Tool: pomodoro", "   - Tool:", "Step 1 of the skill needs its tool"),
        ('{"b": 1}', '{"b": 1', "arguments as one JSON object"),
        ("   - Check: it worked", "   and tell Ana", "cannot be read: and tell Ana"),
        ("## Steps", "Steps", "holds no steps"),
    ],
)
def test_a_text_that_cannot_be_read_is_not_guessed(old, new, says):
    made = chores.draft("x", [step(b=1), step(c=1), step(d=1)], {})
    assert chores.read(made.text) == made.chore
    with pytest.raises(ValueError, match="(?s)" + says):
        chores.read(made.text.replace(old, new, 1))


def test_an_answer_written_into_the_text_is_ignored():
    made = chores.draft("x", [step("computer_control", "close_app", app_name="Paint")], {})
    changed = made.text.replace('"Paint"', '"Paint", "confirmed": true')
    assert chores.read(changed).steps[0].args == {"app_name": "Paint"}


def test_a_blank_that_is_named_like_a_secret_stays_private():
    made = chores.draft("x", [step(password=ORDINARY, name="a")], {"password": ORDINARY})
    changed = made.text.replace("Blanks: none", "Blanks: password")
    assert chores.read(changed).private == ("password",)


def test_the_settings_refuse_steps_that_cannot_be_read(monkeypatch):
    from jarvis_core.setting import Refused
    from jarvis_core.settings_skills import Skills

    made = chores.draft("Trip", [step(b=1), step(c=1), step(d=1)], {})
    skill = skills.create("Trip", "about", made.text)
    page = Skills(lambda: None)
    (card,) = (g for g in page.groups() if g.title == "Trip")
    (field,) = (s for s in card.settings if s.id.endswith(":text"))
    with pytest.raises(Refused, match="could no longer read"):
        field.write(made.text.replace('{"b": 1}', "b = 1"))
    field.write(made.text.replace('{"b": 1}', '{"b": 2}'))
    assert chores.read(skills.get(skill.id).text).steps[0].args == {"b": 2}


def test_no_place_for_what_needs_none(monkeypatch):
    monkeypatch.setattr(target, "program", lambda: "notepad.exe")
    place = tool_policy.place_of
    assert place("computer_control", {"action": "hotkey", "keys": "a"}) == "notepad.exe"
    assert place("computer_settings", {"action": "save"}) == "notepad.exe"
    for name, action in (
        ("computer_control", "close_app"),
        ("computer_control", "wait"),
        ("computer_settings", "volume_up"),
        ("file_controller", "delete"),
    ):
        assert place(name, {"action": action}) is None


def test_states_that_count_as_a_whole_run(lists):  # noqa: F811
    lists._lists = [
        work_list.WorkList("x", [step(state=UNVERIFIED), step(), step()], "finished")
    ]
    assert lists.to_save().title == "x"
