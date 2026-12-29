"""Only speech leaves the microphone (core/speech_gate.py)."""

from __future__ import annotations

import asyncio
import io
import shutil
import subprocess
import threading
import wave
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

from core import speech_gate as g

BLOCK = 1024
RATE = g.SAMPLE_RATE


class Loud:
    """A stand-in detector: any loud window is speech."""

    def reset(self):
        pass

    def __call__(self, window):
        return 1.0 if np.abs(window).max() > 0.1 else 0.0


def block(value: int) -> bytes:
    return np.full(BLOCK, value, dtype=np.int16).tobytes()


def feed(gate, blocks, start=0):
    out = []
    for i, data in enumerate(blocks, start):
        out += gate.push(data, i * BLOCK / RATE)
    return out


def test_keeps_the_moment_before_hangs_over_and_ends():
    quiet = [block(i) for i in range(30)]
    voice, tail = block(20000), [block(1) for _ in range(40)]
    out = feed(g.SpeechGate(Loud()), [*quiet, voice, *tail])
    first = out.index(voice)
    assert first * BLOCK >= g.PRE_ROLL_SECONDS * RATE and out[:first] == quiet[-first:]
    assert out[-1] is g.END and out.count(g.END) == 1
    after = out[first + 1 : -1]
    assert g.HANG_SECONDS <= len(after) * BLOCK / RATE < g.HANG_SECONDS + 0.1


def test_a_held_back_microphone_is_forgotten():
    gate = g.SpeechGate(Loud())
    feed(gate, [block(3), block(20000)])
    # Muted or JARVIS speaking, then sound again: the old turn is ended.
    assert feed(gate, [block(4)], start=100) == [g.END]
    assert gate.push(block(20000), 101 * BLOCK / RATE) == [block(4), block(20000)]


def test_without_a_detector_or_after_a_failure_all_is_sent():
    assert g.SpeechGate(None).push(block(0), 0.0) == [block(0)]

    class Broken(Loud):
        calls = 0

        def __call__(self, window):
            self.calls += 1
            if self.calls > 4:
                raise RuntimeError("boom")
            return 0.0

    gate = g.SpeechGate(Broken())
    blocks = [block(i) for i in range(6)]
    assert feed(gate, blocks) == blocks


@pytest.fixture(scope="module")
def detector():
    pytest.importorskip("onnxruntime")
    found = g.load_detector()
    if found is None:
        pytest.skip("the detector model is not installed")
    found.reset()
    return found


def test_streaming_gives_what_the_whole_recording_gives(detector):
    vad = pytest.importorskip("faster_whisper.vad")
    audio = np.random.default_rng(3).normal(0, 0.1, 512 * 40).astype(np.float32)
    detector.reset()
    streamed = [detector(audio[i : i + 512]) for i in range(0, len(audio), 512)]
    whole = np.ravel(vad.get_vad_model()(audio.copy()))
    # faster-whisper blanks the end of the last window in its batch run.
    np.testing.assert_allclose(streamed[:-1], whole[:-1], atol=1e-4)


def _say(voice: str, text: str) -> np.ndarray:
    raw = subprocess.run(
        ["espeak-ng", "-v", voice, "--stdout", text],
        capture_output=True,
        check=True,
        timeout=20,
    ).stdout
    with wave.open(io.BytesIO(raw)) as header:
        rate = header.getframerate()
    samples = np.frombuffer(raw[44:], dtype=np.int16).astype(np.float32)
    times = np.arange(0, len(samples), rate / RATE)
    return np.interp(times, np.arange(len(samples)), samples)


SENTENCES = {
    "en": "Open the calendar.|What is the weather today?|Stop.|Hi.|Four o'clock.|"
    "Read my new mail.|How are you?|Yes.|No, thanks.|Set a timer.|Find that file.|"
    "Close the window.|Show my tasks.|Turn it off.|Save this note.|Who called?|"
    "Search the web.|Take a screenshot.|Thank you.|Start the music.",
    "ru": "Открой календарь.|Какая сегодня погода?|Стоп.|Да.|Привет.|Прочитай почту.|"
    "Как дела?|Нет, спасибо.|Поставь таймер.|Найди этот файл.|Закрой окно.|"
    "Покажи задачи.|Выключи это.|Сохрани заметку.|Кто звонил?|Поищи в интернете.|"
    "Сделай снимок.|Спасибо.|Включи музыку.|Хорошо.",
    "uz": "Taqvimni oching.|Bugun ob-havo qanday?|To‘xta.|Ha.|Salom.|Xatni o‘qing.|"
    "Qalaysiz?|Yo‘q, rahmat.|Taymer qo‘ying.|Faylni toping.|Oynani yoping.|"
    "Vazifalarni ko‘rsating.|Uni o‘chiring.|Eslatmani saqlang.|Kim qo‘ng‘iroq qildi?|"
    "Internetdan qidiring.|Rasmga oling.|Rahmat.|Musiqani yoqing.|Yaxshi.",
}


@pytest.mark.skipif(not shutil.which("espeak-ng"), reason="needs espeak-ng")
def test_no_first_word_is_lost_in_sixty_sentences(detector):
    noise = np.random.default_rng(1)
    lost = []
    for voice, sentences in SENTENCES.items():
        for number, text in enumerate(sentences.split("|")):
            # Every third one is said quietly.
            speech = _say(voice, text) * (0.05 if number % 3 == 0 else 1.0)
            lead = RATE
            signal = np.concatenate([np.zeros(lead), speech, np.zeros(RATE // 5)])
            signal += noise.normal(0, 20, len(signal))
            pcm = np.clip(signal, -32768, 32767).astype(np.int16)
            blocks = [
                pcm[i : i + BLOCK].tobytes() for i in range(0, len(pcm), BLOCK)
            ]
            detector.reset()
            out = feed(g.SpeechGate(detector), blocks)
            onset = lead + int(np.argmax(np.abs(speech) > 0.02 * np.abs(speech).max()))
            sent = [data for data in out if data is not g.END]
            if not sent or next(
                i for i, data in enumerate(blocks) if data is sent[0]
            ) * BLOCK > onset:
                lost.append(text)
    assert lost == []


def _typing(seconds: int) -> np.ndarray:
    noise = np.random.default_rng(2)
    sound = noise.normal(0, 30, seconds * RATE)
    at = 0
    while True:
        at += int(noise.uniform(0.08, 0.4) * RATE)
        length = int(noise.uniform(0.003, 0.02) * RATE)
        if at + length > len(sound):
            return np.clip(sound, -32768, 32767).astype(np.int16)
        click = noise.normal(0, noise.uniform(1000, 12000), length)
        sound[at : at + length] += click * np.exp(-np.linspace(0, 6, length))


def test_typing_and_silence_stay_here(detector):
    """Two minutes stand for the hour: under 2 s of them is under 1 min an hour."""
    pcm = _typing(120)
    pcm[: len(pcm) // 3] = 0
    detector.reset()
    out = feed(
        g.SpeechGate(detector),
        [pcm[i : i + BLOCK].tobytes() for i in range(0, len(pcm), BLOCK)],
    )
    assert sum(1 for data in out if data is not g.END) * BLOCK / RATE < 2


@pytest.mark.parametrize("ptt", [False, True])
def test_the_microphone_path_sends_only_speech(monkeypatch, ptt):
    main = pytest.importorskip("main")
    heard = {}

    class Stream:
        def __init__(self, callback, **_):
            heard["callback"] = callback

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(main, "sd", SimpleNamespace(InputStream=Stream))
    monkeypatch.setattr(main.audio_devices, "resolve", lambda *_: None)
    monkeypatch.setattr(main.speech_gate, "load_detector", Loud)
    core = MagicMock()
    core.ui.auth_locked = core.ui.muted = core._phone_active = False
    core._inputlock.is_held.return_value = False
    core._wake_enabled = core._is_speaking = False
    core._ptt_enabled = core._ptt_held = ptt
    core._tail_active.return_value = False
    core._echo._hist = []
    core._live.pipeline = None
    core._speaking_lock = threading.Lock()

    async def run():
        core.out_queue = asyncio.Queue()
        task = asyncio.create_task(main.JarvisLive._listen_audio(core))
        while "callback" not in heard:
            await asyncio.sleep(0.01)
        for level in [0] * 20 + [20000] + [0] * 40:
            data = np.full((BLOCK, 1), level, dtype=np.int16)
            heard["callback"](data, BLOCK, None, None)
        await asyncio.sleep(0.05)
        task.cancel()
        return [core.out_queue.get_nowait() for _ in range(core.out_queue.qsize())]

    sent = asyncio.run(run())
    ends = [message for message in sent if message.get("audio_stream_end")]
    if ptt:  # held: everything goes, as before
        assert len(sent) == 61 and not ends
    else:
        assert len(sent) < 45 and sent[-1] in ends and len(ends) == 1
