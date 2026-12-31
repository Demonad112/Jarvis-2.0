"""The core's side of noticing a freeze: the sign of life, the reopened chat and
the tool whose outcome is unknown. The window's side is tested in link.rs."""

import asyncio
import json
import os
import time

import pytest

from core import running
from core.ipc import messages as m
from jarvis_core.remote import RemoteUi, Resume, read_resume


def _ui(chat_file, resume=None):
    return RemoteUi(
        chat_file,
        lambda: True,
        endpoint=f"jarvis-{os.urandom(8).hex()}",
        secret="s" * 64,
        resume=resume,
    )


def test_a_blocked_loop_sends_no_sign_of_life(tmp_path):
    ui = _ui(tmp_path / "chats.json")
    beats, stuck = [], []
    # Not monotonic(): on Windows before Python 3.13 it only moves every 15.6 ms.
    ui._gateway.emit = lambda event: beats.append(time.perf_counter())

    async def main():
        task = asyncio.create_task(ui.keep_alive(0.02))
        await asyncio.sleep(0.1)
        stuck.append(time.perf_counter())
        time.sleep(0.3)  # the loop is stuck
        stuck.append(time.perf_counter())
        await asyncio.sleep(0.1)
        task.cancel()

    try:
        asyncio.run(main())
    finally:
        ui.close()
    began, ended = stuck
    assert beats[0] < began and beats[-1] > ended  # alive before and after
    assert not [beat for beat in beats if began < beat < ended]


def test_a_restart_reopens_the_chat_and_keeps_what_was_closed(tmp_path):
    first = _ui(tmp_path / "chats.json")
    chat = first.active_chat_id
    first.write_chat_log("You: hello")
    first.close()
    running.started("send_message")
    running._running.clear()  # that process is gone
    again = _ui(tmp_path / "chats.json", Resume(chat, muted=True, locked=True))
    try:
        assert again.active_chat_id == chat
        assert (again.muted, again.auth_locked) == (True, True)
        lines = again.snapshot().lines
        assert lines[0].text == "hello" and "send_message" in lines[1].text
        assert running.left_over() == []
    finally:
        again.close()


def test_only_the_name_of_a_running_tool_is_kept():
    running.started("send_message")
    assert json.loads(running._file().read_text("utf-8")) == ["send_message"]
    running.finished("send_message")
    assert not running._file().exists()


@pytest.mark.parametrize("line", ['{"endpoint": "a", "secret": "s"}', '{"resume": 1}'])
def test_an_ordinary_start_resumes_nothing(line):
    assert read_resume(line) is None


def test_the_sign_of_life_is_an_event_of_a_newer_minor():
    assert m.Alive in m.EVENTS and m.MINOR >= 16
