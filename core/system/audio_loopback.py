"""System-audio loopback capture for same-PC speaker rejection.

On Windows, opens the default WASAPI render endpoint in loopback mode via
``pyaudiowpatch`` (imported lazily), downmixes to 16 kHz mono int16, and
maintains a thread-safe ring buffer of the most recent ~600 ms of system
playback.  ``core/echo.py`` compares incoming microphone frames against this
reference so Spotify, YouTube, and other desktop audio never trigger JARVIS.

On macOS/Linux — or whenever WASAPI loopback or ``pyaudiowpatch`` is
unavailable — degrades cleanly to a disabled no-op and logs once.
"""

from __future__ import annotations

import logging
import platform
import threading
import time

import numpy as np

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"
_LOGGER = logging.getLogger("jarvis.audio_loopback")

SAMPLE_RATE = 16_000
BUFFER_SECONDS = 0.6
_BUFFER_SAMPLES = int(SAMPLE_RATE * BUFFER_SECONDS)

_INITIAL_BACKOFF_S = 0.5
_MAX_BACKOFF_S = 5.0


def is_supported() -> bool:
    """True on platforms that support native system-audio loopback capture."""
    return _OS == "Windows"


def downmix_and_resample(
    pcm: np.ndarray,
    channels: int,
    src_rate: int,
    dst_rate: int = SAMPLE_RATE,
) -> np.ndarray:
    """Convert interleaved int16/float32 PCM to ``dst_rate`` mono int16."""
    arr = np.asarray(pcm)
    if arr.size == 0:
        return np.zeros(0, dtype=np.int16)

    if arr.ndim == 2:
        mono = arr.astype(np.float32).mean(axis=1)
    elif channels > 1:
        usable = (arr.size // channels) * channels
        if usable == 0:
            return np.zeros(0, dtype=np.int16)
        mono = arr[:usable].reshape(-1, channels).astype(np.float32).mean(axis=1)
    else:
        mono = arr.astype(np.float32)

    if arr.dtype != np.int16 and np.issubdtype(arr.dtype, np.floating):
        mono = np.clip(mono, -1.0, 1.0) * 32767.0

    if src_rate != dst_rate and mono.size > 1:
        dst_len = max(1, int(round(mono.size * (dst_rate / float(src_rate)))))
        src_x = np.linspace(0.0, 1.0, num=mono.size, endpoint=False)
        dst_x = np.linspace(0.0, 1.0, num=dst_len, endpoint=False)
        mono = np.interp(dst_x, src_x, mono)

    return np.clip(np.rint(mono), -32768, 32767).astype(np.int16)


class SystemLoopbackCapture:
    """Thread-safe ring buffer fed by Windows WASAPI loopback playback."""

    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        buffer_seconds: float = BUFFER_SECONDS,
    ) -> None:
        self._sample_rate = int(sample_rate)
        self._capacity = max(1024, int(round(self._sample_rate * buffer_seconds)))
        self._buf = np.zeros(self._capacity, dtype=np.int16)
        self._write_pos = 0
        self._filled = 0
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._running = False
        self._warned_once = False

    @property
    def running(self) -> bool:
        return self._running

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    def _warn_once(self, message: str) -> None:
        if not self._warned_once:
            self._warned_once = True
            _LOGGER.info(message)
            print(f"[Loopback] {message}")

    def write_reference(
        self,
        pcm: np.ndarray,
        src_rate: int = SAMPLE_RATE,
        channels: int = 1,
    ) -> None:
        """Append playback audio into the circular reference buffer."""
        mono = downmix_and_resample(pcm, channels, src_rate, self._sample_rate)
        n = int(mono.size)
        if n == 0:
            return
        with self._lock:
            if n >= self._capacity:
                self._buf[:] = mono[-self._capacity :]
                self._write_pos = 0
                self._filled = self._capacity
                return
            end = self._write_pos + n
            if end <= self._capacity:
                self._buf[self._write_pos : end] = mono
            else:
                first = self._capacity - self._write_pos
                self._buf[self._write_pos :] = mono[:first]
                self._buf[: n - first] = mono[first:]
            self._write_pos = end % self._capacity
            self._filled = min(self._capacity, self._filled + n)

    def read_reference(self, num_samples: int) -> np.ndarray:
        """Return up to ``num_samples`` of the most recent 16 kHz mono reference."""
        want = max(0, int(num_samples))
        if want == 0:
            return np.zeros(0, dtype=np.int16)
        with self._lock:
            avail = min(want, self._filled)
            if avail == 0:
                return np.zeros(0, dtype=np.int16)
            start = (self._write_pos - avail) % self._capacity
            if start + avail <= self._capacity:
                return self._buf[start : start + avail].copy()
            first = self._capacity - start
            out = np.empty(avail, dtype=np.int16)
            out[:first] = self._buf[start:]
            out[first:] = self._buf[: avail - first]
            return out

    def clear(self) -> None:
        with self._lock:
            self._buf.fill(0)
            self._write_pos = 0
            self._filled = 0

    def start(self) -> bool:
        """Start background WASAPI loopback capture on Windows.

        Returns True if the capture thread started, False when running as a
        no-op (non-Windows or missing backend).
        """
        if self._running:
            return True
        if _OS != "Windows":
            self._warn_once("System audio loopback is only supported on Windows; running as no-op.")
            return False
        try:
            import pyaudiowpatch  # noqa: F401 - probe lazily before spawning thread
        except Exception as exc:
            self._warn_once(
                f"pyaudiowpatch unavailable ({type(exc).__name__}); system audio rejection disabled."
            )
            return False

        self._stop_event.clear()
        self._running = True
        self._thread = threading.Thread(
            target=self._capture_loop,
            name="jarvis-wasapi-loopback",
            daemon=True,
        )
        self._thread.start()
        return True

    def stop(self) -> None:
        """Stop background capture and release the audio stream."""
        self._stop_event.set()
        self._running = False
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        self.clear()

    def _capture_loop(self) -> None:
        """Read default Windows WASAPI render endpoint with device-switch recovery."""
        backoff = _INITIAL_BACKOFF_S
        while not self._stop_event.is_set():
            pa = None
            stream = None
            try:
                import pyaudiowpatch as pyaudio

                pa = pyaudio.PyAudio()
                loopback = pa.get_default_wasapi_loopback()
                channels = max(1, int(loopback.get("maxInputChannels", 2)))
                src_rate = max(8000, int(round(float(loopback.get("defaultSampleRate", 48000)))))
                chunk = max(256, int(src_rate * 0.04))  # ~40 ms frames

                stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=channels,
                    rate=src_rate,
                    frames_per_buffer=chunk,
                    input=True,
                    input_device_index=int(loopback["index"]),
                )
                backoff = _INITIAL_BACKOFF_S

                while not self._stop_event.is_set():
                    raw = stream.read(chunk, exception_on_overflow=False)
                    if not raw:
                        continue
                    pcm = np.frombuffer(raw, dtype=np.int16)
                    self.write_reference(pcm, src_rate=src_rate, channels=channels)
            except Exception as exc:
                if not self._stop_event.is_set():
                    self._warn_once(
                        f"WASAPI loopback stream interrupted ({type(exc).__name__}: {exc}); retrying."
                    )
                    self.clear()
                    self._stop_event.wait(backoff)
                    backoff = min(_MAX_BACKOFF_S, backoff * 2.0)
            finally:
                if stream is not None:
                    try:
                        stream.stop_stream()
                        stream.close()
                    except Exception:
                        pass
                if pa is not None:
                    try:
                        pa.terminate()
                    except Exception:
                        pass
        self._running = False
