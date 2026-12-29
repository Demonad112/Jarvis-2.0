"""Tidying a folder: the list first, one yes, one undo, also after a restart."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from actions import _tidy, file_controller
from core import confirm, tool_policy, undo


@pytest.fixture
def folder(tmp_path, monkeypatch):
    home = tmp_path / "home"
    root = home / "Downloads"
    root.mkdir(parents=True)
    monkeypatch.setattr(file_controller, "_SAFE_ROOTS", [home])
    monkeypatch.setattr(_tidy, "journal_dir", lambda: tmp_path / "journals")
    monkeypatch.setattr(_tidy, "_plans", {})
    monkeypatch.setattr(_tidy, "saved_rules", lambda: "")
    monkeypatch.setattr(
        tool_policy,
        "_settings",
        lambda: ({"mode": "control", "access_level": "full"}, {}),
    )
    undo.clear()
    yield root
    undo.clear()


def _fill(root: Path, count: int = 100) -> dict[str, str]:
    for n in range(count):
        suffix = (".jpg", ".pdf", ".mp3", ".zip", ".xyz")[n % 5]
        (root / f"file {n:03}{suffix}").write_bytes(f"content {n}".encode() * (n + 1))
    return _contents(root)


def _contents(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file()
    }


def _restart() -> None:
    """What a new start has: the profile, nothing in memory."""
    _tidy._plans.clear()
    undo.clear()


def _run(root: Path, **options) -> str:
    return _tidy.apply(_tidy.make_plan(root, **options).id)


def test_100_files_move_and_come_back_identical_after_a_restart(folder):
    before = _fill(folder)
    plan = _tidy.make_plan(folder)
    assert len(plan.moves) == 100 and _contents(folder) == before

    result = _tidy.apply(plan.id)

    assert result.startswith("status=done") and "moved=100" in result
    assert not [p for p in folder.iterdir() if p.is_file()]
    assert sorted(_contents(folder).values()) == sorted(before.values())

    _restart()
    assert undo.history() == [f"tidied Downloads (100 files)"]
    assert undo.undo_last().startswith("Undone:")
    assert _contents(folder) == before
    assert not [p for p in folder.iterdir() if p.is_dir()]  # the folders it made
    assert not list(_tidy.journal_dir().iterdir())
    _restart()
    assert not undo.can_undo()


def test_one_entry_in_the_undo_list_and_without_a_restart(folder):
    before = _fill(folder, 7)
    _run(folder)
    assert len(undo.history()) == 1
    undo.request_undo()
    assert _contents(folder) == before


def test_a_run_cut_off_halfway_is_one_undo(folder, monkeypatch):
    before = _fill(folder, 20)
    real, done = _tidy._rename, []

    def crash(source, target):
        if len(done) == 9:
            raise KeyboardInterrupt  # the program ends between journal and move
        done.append(source)
        real(source, target)

    monkeypatch.setattr(_tidy, "_rename", crash)
    with pytest.raises(KeyboardInterrupt):
        _run(folder)
    monkeypatch.setattr(_tidy, "_rename", real)

    _restart()
    assert len(undo.history()) == 1
    assert undo.undo_last().startswith("Undone:")
    assert _contents(folder) == before


def test_a_name_clash_gets_a_number_and_nothing_is_replaced(folder):
    (folder / "Documents").mkdir()
    (folder / "Documents" / "a.pdf").write_text("old")
    (folder / "a.pdf").write_text("new")
    plan = _tidy.make_plan(folder)
    assert [m.target for m in plan.moves] == ["Documents/a (2).pdf"]
    (folder / "Documents" / "a (2).pdf").write_text("appeared since")

    _tidy.apply(plan.id)

    assert (folder / "Documents" / "a.pdf").read_text() == "old"
    assert (folder / "Documents" / "a (2).pdf").read_text() == "appeared since"
    assert (folder / "Documents" / "a (3).pdf").read_text() == "new"
    undo.undo_last()
    assert (folder / "a.pdf").read_text() == "new"


def test_what_is_left_alone(folder):
    for name in (".hidden", "x.crdownload", "y.part", "z.tmp", "s.lnk", "~$w.docx"):
        (folder / name).write_text("x")
    (folder / "sub").mkdir()
    (folder / "sub" / "inside.pdf").write_text("x")
    outside = folder.parent.parent / "outside.pdf"
    outside.write_text("x")
    (folder / "link.pdf").symlink_to(outside)

    assert _tidy.make_plan(folder).moves == ()
    deeper = _tidy.make_plan(folder, subfolders=True)
    assert [m.source for m in deeper.moves] == ["sub/inside.pdf"]


def test_a_protected_place_is_refused(folder):
    reply = file_controller.tidy_preview(str(folder.parent.parent))
    assert reply.startswith("status=failed") and "Access denied" in reply


def test_own_rules(folder):
    for name in ("Invoice March.pdf", "photo.jpg", "notes.txt"):
        (folder / name).write_text(name)
    plan = _tidy.make_plan(folder, rules="Finance=*invoice*", only_rules=True)
    assert [m.target for m in plan.moves] == ["Finance/Invoice March.pdf"]
    with pytest.raises(ValueError):
        _tidy.make_plan(folder, rules="../out=.pdf")


def test_rules_are_kept_when_asked(folder, monkeypatch):
    kept = []
    monkeypatch.setattr(_tidy, "save_rules", kept.append)
    (folder / "a.inv").write_text("x")
    plan = _tidy.make_plan(folder, rules="Finance=.inv")
    assert "Finance=.inv" in tool_policy.evaluate(
        "file_controller",
        {"action": "tidy_apply", "plan_id": plan.id, "remember_rules": True},
    ).detail
    file_controller.tidy_apply(plan.id, remember_rules=True)
    assert kept == ["Finance=.inv"]


@pytest.mark.parametrize("change", ["added", "removed", "edited"])
def test_a_changed_folder_is_refused(folder, change):
    _fill(folder, 5)
    plan = _tidy.make_plan(folder)
    if change == "added":
        (folder / "new.pdf").write_text("x")
    elif change == "removed":
        (folder / "file 000.jpg").unlink()
    else:
        (folder / "file 000.jpg").write_text("something else")
    after = _contents(folder)
    call = {"action": "tidy_apply", "plan_id": plan.id}

    decision = tool_policy.evaluate("file_controller", call)
    reply = _tidy.apply(plan.id)

    assert decision.outcome == tool_policy.DENY and "changed" in decision.message
    assert reply.startswith("status=failed") and "changed" in reply
    assert _contents(folder) == after and not undo.can_undo()


def test_the_question_names_every_file_even_with_full_access(folder, monkeypatch):
    _fill(folder, 300)
    preview = file_controller.tidy_preview(str(folder))
    plan = next(iter(_tidy._plans.values()))
    assert f"plan_id={plan.id}" in preview and "file 299.xyz" in preview

    decision = tool_policy.evaluate(
        "file_controller", {"action": "tidy_apply", "plan_id": plan.id}
    )

    assert decision.outcome == tool_policy.ASK
    assert decision.risk > confirm.REMOTE_LIMIT and decision.trust is None
    assert "300" in decision.title
    assert all(_tidy.line(move) in decision.detail for move in plan.moves)
    assert confirm.clip(decision.detail, 99_000) == decision.detail


def test_a_plan_is_never_longer_than_its_list(folder, monkeypatch):
    monkeypatch.setattr(_tidy, "MAX_FILES", 3)
    _fill(folder, 5)
    plan = _tidy.make_plan(folder)
    assert len(plan.moves) == 3 and plan.left_out == 2
    assert "2" in _tidy.question(plan.id)[1].splitlines()[1]


def test_a_file_in_use_is_skipped_and_named(folder, monkeypatch):
    before = _fill(folder, 5)
    real = _tidy._rename

    def busy(source, target):
        if source.name == "file 002.mp3":
            raise PermissionError("in use")
        real(source, target)

    monkeypatch.setattr(_tidy, "_rename", busy)
    result = _run(folder)

    assert "moved=4" in result and "file 002.mp3 (in use" in result
    assert (folder / "file 002.mp3").exists()
    monkeypatch.setattr(_tidy, "_rename", real)
    undo.undo_last()
    assert _contents(folder) == before


def test_undo_does_not_replace_a_file_that_appeared(folder):
    _fill(folder, 3)
    _run(folder)
    (folder / "file 000.jpg").write_text("newer")

    said = undo.undo_last()

    assert said.startswith("Could not undo") and "file 000.jpg" in said
    assert (folder / "file 000.jpg").read_text() == "newer"
    assert (folder / "Images" / "file 000.jpg").exists()
    assert (folder / "file 001.pdf").exists()
    (folder / "file 000.jpg").unlink()
    assert undo.undo_last().startswith("Undone:")  # the rest, once it can
    assert (folder / "file 000.jpg").read_bytes() == b"content 0"


def test_a_damaged_journal_does_not_stop_anything(folder):
    _fill(folder, 3)
    _run(folder)
    journals = _tidy.journal_dir()
    (journals / "0.jsonl").write_bytes(b"\xff\x00 not json")
    good = next(p for p in journals.iterdir() if p.name != "0.jsonl")
    with open(good, "a", encoding="utf-8") as stream:
        stream.write('{"move": ["../../x", "y"]}\n{"move": ["half')

    _restart()

    assert undo.history() == ["tidied Downloads (3 files)"]
    assert undo.undo_last().startswith("Undone:")


def test_stop_everything_ends_the_run(folder, monkeypatch):
    from core import stop

    before = _fill(folder, 6)
    real = _tidy._rename

    def stopping(source, target):
        real(source, target)
        stop.everything()

    monkeypatch.setattr(_tidy, "_rename", stopping)
    assert "moved=1" in _run(folder)
    monkeypatch.setattr(_tidy, "_rename", real)
    undo.undo_last()
    assert _contents(folder) == before


def test_organize_desktop_uses_the_same_undo(folder, monkeypatch):
    before = _fill(folder, 6)
    monkeypatch.setattr(file_controller, "_get_desktop", lambda: folder)
    assert "moved=6" in file_controller.organize_desktop()
    _restart()
    undo.undo_last()
    assert _contents(folder) == before
