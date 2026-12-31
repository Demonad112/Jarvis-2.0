"""Only speech leaves the microphone.

A small detector (the Silero model that ships with faster-whisper) judges the
microphone blocks on this computer. Silence and keyboard noise are dropped. A
moment from before the first word is kept, the sound goes on for a while after
the last one, and then `END` asks the model's side to finish the turn.

Without the detector, or after any failure, every block is passed on.
"""

from __future__ import annotations

import importlib.util
from collections import deque
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000
_WINDOW = 512  # samples the model judges at once
_CONTEXT = 64  # samples of the window before, which the model also wants

PRE_ROLL_SECONDS = 0.6
HANG_SECONDS = 1.5
OPEN_AT = 0.5  # speech has begun
STAY_AT = 0.35  # it is still going on
GAP_SECONDS = 0.5  # the microphone was held back (muted, JARVIS speaking)

END = None  # in the output: the sound has ended
VOICE_ID_VERIFY_SECONDS = 0.7  # voiced onset buffer for speaker verification


class SileroDetector:
    """The model run one window at a time, carrying its memory along."""

    def __init__(self, path: Path) -> None:
        import onnxruntime

        options = onnxruntime.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.log_severity_level = 4
        self._session = onnxruntime.InferenceSession(
            str(path), providers=["CPUExecutionProvider"], sess_options=options
        )
        self.reset()

    def reset(self) -> None:
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._context = np.zeros(_CONTEXT, dtype=np.float32)

    def __call__(self, window: np.ndarray) -> float:
        frame = np.concatenate([self._context, window])[None, :]
        out, self._h, self._c = self._session.run(
            None, {"input": frame, "h": self._h, "c": self._c}
        )
        self._context = window[-_CONTEXT:].copy()
        return float(np.ravel(out)[0])


def load_detector() -> SileroDetector | None:
    """None when this computer cannot run it. Whisper itself is not imported."""
    try:
        spec = importlib.util.find_spec("faster_whisper")
        assets = Path(spec.origin).parent / "assets"
        return SileroDetector(sorted(assets.glob("silero_vad*.onnx"))[-1])
    except Exception as exc:
        print(f"[SpeechGate] Not available, sending all sound: {type(exc).__name__}")
        return None


class SpeechGate:
    """Takes 16 kHz int16 mono blocks, gives back the ones worth sending."""

    def __init__(
        self,
        detector,
        *,
        hang_seconds: float = HANG_SECONDS,
        voice_verifier=None,
        verify_seconds: float = VOICE_ID_VERIFY_SECONDS,
    ) -> None:
        self._detector = detector
        self._hang = int(hang_seconds * SAMPLE_RATE)
        self._voice_verifier = voice_verifier
        self._verify_target = max(1, int(round(verify_seconds * SAMPLE_RATE)))
        self.failed = False
        self._last_at: float | None = None
        self._pre: deque[bytes] = deque()
        self._pre_samples = 0
        self._rest = np.zeros(0, dtype=np.float32)
        self._open = False
        self._quiet = 0
        self._verifying = False
        self._verify_buf: list[bytes] = []
        self._verify_samples = 0

    def set_voice_verifier(self, verifier) -> None:
        """Attach or clear an optional speaker verifier callable."""
        self._voice_verifier = verifier

    def push(self, data: bytes, at: float) -> list[bytes | None]:
        """What to send now: blocks in order, `END` where the sound ends."""
        if self.failed or self._detector is None:
            return [data]
        held = list(self._pre)
        try:
            out: list[bytes | None] = []
            if self._last_at is not None and at - self._last_at > GAP_SECONDS:
                if self._open:
                    out.append(END)
                self._reset()
                held = []
            self._last_at = at
            out.extend(self._judge(data))
            return out
        except Exception as exc:
            self.failed = True
            self._pre.clear()
            print(f"[SpeechGate] Failed, sending all sound: {type(exc).__name__}")
            return [*held, data]

    def _reset(self) -> None:
        self._detector.reset()
        self._pre.clear()
        self._pre_samples = 0
        self._rest = self._rest[:0]
        self._open = False
        self._quiet = 0
        self._verifying = False
        self._verify_buf.clear()
        self._verify_samples = 0

    def _judge(self, data: bytes) -> list[bytes | None]:
        samples = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
        joined = np.concatenate([self._rest, samples])
        whole = len(joined) // _WINDOW * _WINDOW
        self._rest = joined[whole:]
        voice = max(
            (
                self._detector(joined[start : start + _WINDOW])
                for start in range(0, whole, _WINDOW)
            ),
            default=0.0,
        )
        if self._verifying:
            self._verify_buf.append(data)
            self._verify_samples += len(samples)
            self._quiet = 0 if voice >= STAY_AT else self._quiet + len(samples)
            ended_early = self._quiet >= self._hang
            if self._verify_samples >= self._verify_target or ended_early:
                pcm = b"".join(self._verify_buf)
                accepted = self._check_voice(pcm)
                buffered = list(self._verify_buf)
                self._verify_buf.clear()
                self._verify_samples = 0
                self._verifying = False
                if not accepted:
                    self._reset()
                    return []
                if ended_early:
                    self._open = False
                    return [*buffered, END]
                self._open = True
                return buffered
            return []
        if self._open:
            self._quiet = 0 if voice >= STAY_AT else self._quiet + len(samples)
            if self._quiet < self._hang:
                return [data]
            self._open = False
            return [data, END]
        if voice >= OPEN_AT:
            self._quiet = 0
            out = [*self._pre, data]
            self._pre.clear()
            self._pre_samples = 0
            if self._voice_verifier is not None:
                self._verify_buf = out
                self._verify_samples = sum(len(b) // 2 for b in out)
                if self._verify_samples >= self._verify_target:
                    accepted = self._check_voice(b"".join(self._verify_buf))
                    buffered = list(self._verify_buf)
                    self._verify_buf.clear()
                    self._verify_samples = 0
                    if not accepted:
                        self._reset()
                        return []
                    self._open = True
                    return buffered
                self._verifying = True
                return []
            self._open = True
            return out
        self._pre.append(data)
        self._pre_samples += len(data) // 2
        while self._pre_samples - len(self._pre[0]) // 2 >= PRE_ROLL_SECONDS * SAMPLE_RATE:
            self._pre_samples -= len(self._pre.popleft()) // 2
        return []

    def _check_voice(self, pcm: bytes) -> bool:
        verifier = self._voice_verifier
        if verifier is None:
            return True
        try:
            res = verifier(pcm)
            return bool(getattr(res, "accepted", res))
        except Exception:
            return True
