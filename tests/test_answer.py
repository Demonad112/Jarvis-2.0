"""Heard or read, and the words as they come: core.answer."""

from core import answer


def test_typed_is_silent_and_what_was_said_is_heard():
    way = answer.Way(lambda: True)
    with answer.sending(False):
        way.sent()
    assert way.aloud() is False
    way.turn_over(more_to_come=True)  # a tool is still at work
    assert way.aloud() is False
    way.turn_over()
    assert way.aloud() is True  # nothing was sent: the microphone


def test_speaking_midway_counts_for_the_next_answer_only():
    way = answer.Way(lambda: True)
    with answer.sending(False):
        way.sent()
    assert way.aloud() is False
    way.heard()
    assert way.aloud() is False
    way.turn_over()
    assert way.aloud() is True


def test_a_lesson_or_reminder_is_spoken_after_a_typed_message():
    way = answer.Way(lambda: False)
    with answer.sending(False):
        way.sent()
    assert way.aloud() is False
    way.turn_over()
    way.sent()  # what JARVIS sends on its own
    assert way.aloud() is True


def test_partial_text_is_in_order_throttled_and_ends():
    now, shown, timers = [0.0], [], []
    writing = answer.Writing(
        lambda *piece: shown.append(piece),
        clock=lambda: now[0],
        later=lambda wait, call: timers.append(call),
    )
    writing.write("Hel", "c")
    writing.write("Hello", "c")
    assert shown == [("Hel", "c", 1, False)] and len(timers) == 1
    now[0] = 0.2
    timers.pop()()
    writing.end()
    writing.end()
    writing.write("Next", "c")
    assert shown[1:] == [
        ("Hello", "c", 1, False),
        ("", "c", 1, True),
        ("Next", "c", 2, False),
    ]
