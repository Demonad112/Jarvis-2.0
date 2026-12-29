"""The project in front, decided from a title that goes nowhere."""

import logging

import pytest

from actions import workspace_files
from core import projects, stopped_at
from jarvis_core.settings import Refused, Settings
from memory import config_manager as c


@pytest.fixture
def two(tmp_path):
    (tmp_path / "web").mkdir()
    (tmp_path / "books").mkdir()
    c.save_projects(
        f"Website | {tmp_path / 'web'} | shop.example | Ana\n"
        f"Books | {tmp_path / 'books'} | invoice, ledger |"
    )
    c.save_projects_enabled(True)
    stopped_at.forget()
    yield tmp_path
    c.save_projects_enabled(False)
    c.save_projects("")


class _Front:
    def __init__(self):
        self.application, self.text, self.reads = "editor.exe", "", 0

    def title(self):
        self.reads += 1
        return self.text

    def __call__(self):
        return self.application, -1, self.title


@pytest.fixture
def front(monkeypatch):
    one = _Front()
    monkeypatch.setattr(projects, "watch", projects.Watch(one))
    return one


def test_two_projects_and_an_unknown_window(two, front):
    front.text = "index.html - shop.example"
    assert projects.name() == "Website"
    assert projects.folder() == str((two / "web").resolve())
    front.text = "Invoice 4 - Editor"
    assert workspace_files._workspace() == (two / "books").resolve()
    front.text = "Something else"
    assert projects.name() == "Books"
    front.text = "Mail from Ana"
    assert projects.name() == "Website"


def test_off_leaves_the_picked_folder(two, front):
    front.text = "shop.example"
    c.save_workspace_path(str(two))
    c.save_projects_enabled(False)
    assert projects.current() is None and front.reads == 0
    assert projects.folder() == str(two.resolve())
    c.save_workspace_path("")


def test_blocked_and_private_programs_are_not_read(two, front):
    front.text = "shop.example"
    front.application = "KeePassXC.exe"
    assert projects.name() == ""
    front.application = "bank.exe"
    c.save_computer_safety_settings(
        {"application_rules_enabled": True, "applications": ["bank"]}
    )
    assert projects.name() == ""
    assert front.reads == 0
    c.save_computer_safety_settings({"application_rules_enabled": False})


def test_a_title_is_never_stored_logged_or_sent(two, front, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    front.text = "shop.example - SECRET-TITLE"
    stopped_at.note(topic="fix the front page", project=projects.name())
    sent = projects.for_request()
    assert "Website" in sent and "fix the front page" in sent
    front.title = lambda: (_ for _ in ()).throw(OSError("SECRET-TITLE"))
    projects.watch.check()
    seen = sent + capsys.readouterr().out + caplog.text
    for file in c.PATHS.config_dir.rglob("*"):
        if file.is_file():
            seen += file.read_text(encoding="utf-8", errors="ignore")
    assert "SECRET-TITLE" not in seen


def test_each_project_keeps_its_own_note(two):
    stopped_at.note(topic="fix the front page", project="Website")
    stopped_at.note(topic="sort the march figures", project="Books")
    assert stopped_at.stopped_at("Website")["topic"] == "fix the front page"
    assert stopped_at.stopped_at()["project"] == "Books"


def test_a_line_that_cannot_be_read_is_refused(tmp_path):
    with pytest.raises(Refused):
        Settings._projects("only a name")
    with pytest.raises(Refused):
        Settings._projects(f"A | {tmp_path / 'gone'} | a |")
