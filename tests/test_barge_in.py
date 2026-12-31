"""Tests for opt-in voice barge-in gate (core/barge_in.py)."""

import numpy as np

from core.barge_in import BargeInConfig, BargeInGate


class _StubEcho:
    def __init__(self, responses):
        self._responses = list(responses)
        self.outputs = 0
        self.resets = 0

    def note_output(self, pcm, sr=24_000):
        self.outputs += 1

    def reset(self):
        self.resets += 1

    def is_user_speech(self, pcm, sr=16_000):
        return self._responses.pop(0) if self._responses else False


def test_disabled_gate_never_interrupts():
    gate = BargeInGate(config=BargeInConfig(enabled=False, headphones=True))
    loud = np.full(1024, 0.5, dtype=np.float32)
    assert not gate.should_interrupt(loud)
    assert not gate.should_interrupt(loud)


def test_headphone_mode_triggers_after_configured_sustain():
    gate = BargeInGate(
        config=BargeInConfig(
            enabled=True, headphones=True, headphone_rms=0.05, headphone_blocks=2
        )
    )
    quiet = np.full(1024, 0.005, dtype=np.float32)
    loud = np.full(1024, 0.2, dtype=np.float32)
    assert not gate.should_interrupt(quiet)
    assert not gate.should_interrupt(loud)  # block 1
    assert gate.should_interrupt(loud)  # block 2 -> interrupt
    gate.reset()
    assert not gate.should_interrupt(loud)  # reset clears sustain counter


def test_speaker_mode_delegates_to_echo_guard():
    stub = _StubEcho([False, False, True])
    gate = BargeInGate(echo=stub, config=BargeInConfig(enabled=True, headphones=False))
    pcm = np.full(1024, 0.1, dtype=np.float32)
    gate.note_output(pcm)
    assert stub.outputs == 1
    assert not gate.should_interrupt(pcm)
    assert not gate.should_interrupt(pcm)
    assert gate.should_interrupt(pcm)
    gate.reset()
    assert stub.resets == 1
