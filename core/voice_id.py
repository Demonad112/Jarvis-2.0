"""Local ONNX speaker verification (Voice ID).

Voice ID is strictly an input/noise gate: it verifies that speech coming from
the microphone matches the enrolled owner's voiceprint so other people, TVs,
and residual speaker vocals do not trigger JARVIS. It NEVER lowers risk levels
in ``core/tool_policy.py`` or auto-approves confirmations.

Only the L2-normalized embedding centroid and metadata are persisted to
``<profile>/config/voiceprint.json``; raw enrollment audio is never saved.
"""

from __future__ import annotations

import json
import logging
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from core.runtime_paths import PATHS
from core.user_data import atomic_write_text

_LOGGER = logging.getLogger("jarvis.voice_id")

SAMPLE_RATE = 16_000
MIN_VERIFY_SECONDS = 0.7

MODEL_ID = "wespeaker-voxceleb-resnet34-lm"
MODEL_FILENAME = "voxceleb_resnet34_LM.onnx"
MODEL_URL = (
    "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/"
    "resolve/main/voxceleb_resnet34_LM.onnx"
)

SENSITIVITY_PRESETS: dict[str, float] = {
    "low": 0.60,
    "medium": 0.68,
    "strict": 0.75,
}
DEFAULT_SENSITIVITY = "medium"

ENROLLMENT_PHRASES: tuple[str, ...] = (
    "Hey Jarvis, check my schedule for tomorrow morning.",
    "Turn the volume down to forty percent and pause the music.",
    "What is the weather forecast for this afternoon?",
    "Open my notes and remind me to send the report at five.",
)


@dataclass(frozen=True)
class Voiceprint:
    """Persisted owner voiceprint centroid and metadata."""

    embedding: tuple[float, ...]
    model_id: str
    enrolled_at: str
    threshold: float


@dataclass(frozen=True)
class VerifyResult:
    """Result of a single speaker verification check."""

    accepted: bool
    score: float | None
    reason: str


def model_cache_path() -> Path:
    return PATHS.cache_dir / "voice_id" / MODEL_FILENAME


def voiceprint_path() -> Path:
    return PATHS.config_dir / "voiceprint.json"


def threshold_for(sensitivity: str) -> float:
    key = str(sensitivity or DEFAULT_SENSITIVITY).strip().lower()
    return SENSITIVITY_PRESETS.get(key, SENSITIVITY_PRESETS[DEFAULT_SENSITIVITY])


def _hz_to_mel(hz: np.ndarray) -> np.ndarray:
    return 2595.0 * np.log10(1.0 + hz / 700.0)


def _mel_to_hz(mel: np.ndarray) -> np.ndarray:
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def _mel_filterbank(
    sr: int = SAMPLE_RATE,
    n_fft: int = 512,
    n_mels: int = 80,
    fmin: float = 20.0,
    fmax: float = 7600.0,
) -> np.ndarray:
    freqs = np.linspace(0.0, sr / 2.0, n_fft // 2 + 1)
    mel_points = np.linspace(_hz_to_mel(np.array(fmin)), _hz_to_mel(np.array(fmax)), n_mels + 2)
    hz_points = _mel_to_hz(mel_points)
    fb = np.zeros((n_mels, freqs.size), dtype=np.float32)
    for m in range(n_mels):
        left, center, right = hz_points[m], hz_points[m + 1], hz_points[m + 2]
        up = (freqs - left) / max(1e-6, center - left)
        down = (right - freqs) / max(1e-6, right - center)
        fb[m] = np.maximum(0.0, np.minimum(up, down))
    return fb


_FBANK_CACHE: np.ndarray | None = None


def compute_fbank(
    pcm_16k: bytes | np.ndarray,
    sr: int = SAMPLE_RATE,
    n_mels: int = 80,
) -> np.ndarray:
    """Compute 80-dim log-Mel filterbank features ``(T, 80)`` in pure NumPy."""
    global _FBANK_CACHE
    if isinstance(pcm_16k, (bytes, bytearray, memoryview)):
        arr = np.frombuffer(pcm_16k, dtype=np.int16).astype(np.float32) / 32768.0
    else:
        raw = np.asarray(pcm_16k)
        if raw.ndim == 2:
            raw = raw.mean(axis=1)
        else:
            raw = raw.ravel()
        arr = (
            raw.astype(np.float32) / 32768.0
            if np.issubdtype(raw.dtype, np.integer)
            else raw.astype(np.float32)
        )

    frame_len = int(round(0.025 * sr))  # 400 samples (25 ms)
    frame_step = int(round(0.010 * sr))  # 160 samples (10 ms)
    n_fft = 512

    if arr.size < frame_len:
        arr = np.pad(arr, (0, frame_len - arr.size))

    # Pre-emphasis
    emphasized = np.empty_like(arr)
    emphasized[0] = arr[0]
    emphasized[1:] = arr[1:] - 0.97 * arr[:-1]

    num_frames = 1 + (emphasized.size - frame_len) // frame_step
    indices = (
        np.arange(frame_len)[None, :]
        + np.arange(num_frames)[:, None] * frame_step
    )
    frames = emphasized[indices] * np.hamming(frame_len).astype(np.float32)
    power = (np.abs(np.fft.rfft(frames, n=n_fft)) ** 2) / n_fft

    if _FBANK_CACHE is None or _FBANK_CACHE.shape[0] != n_mels:
        _FBANK_CACHE = _mel_filterbank(sr=sr, n_fft=n_fft, n_mels=n_mels)

    mel_spec = np.maximum(power @ _FBANK_CACHE.T, 1e-10)
    feats = np.log(mel_spec).astype(np.float32)
    feats -= feats.mean(axis=0, keepdims=True)
    return feats


def l2_normalize(vec: np.ndarray) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float32).ravel()
    norm = float(np.linalg.norm(arr))
    if norm <= 1e-12:
        raise ValueError("Cannot L2-normalize a zero-norm embedding.")
    return arr / norm


def compute_centroid(embeddings: Sequence[np.ndarray]) -> np.ndarray:
    """Average L2-normalized embeddings and L2-normalize the resulting centroid."""
    if not embeddings:
        raise ValueError("At least one speaker embedding is required.")
    normed = [l2_normalize(e) for e in embeddings]
    mean = np.mean(np.stack(normed, axis=0), axis=0)
    return l2_normalize(mean)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    va = np.asarray(a, dtype=np.float32).ravel()
    vb = np.asarray(b, dtype=np.float32).ravel()
    if va.size == 0 or va.size != vb.size:
        return 0.0
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom <= 1e-12:
        return 0.0
    return float(np.clip(float(np.dot(va, vb)) / denom, -1.0, 1.0))


def download_model(dest: Path | None = None, *, timeout: float = 120.0) -> Path:
    """Download the ONNX speaker embedding model into the profile cache."""
    target = Path(dest) if dest is not None else model_cache_path()
    if target.is_file() and target.stat().st_size > 0:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".onnx.part")
    req = urllib.request.Request(
        MODEL_URL,
        headers={"User-Agent": "JARVIS-VoiceID/2.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open("wb") as out:
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            out.write(chunk)
    tmp.replace(target)
    return target


class OnnxSpeakerEncoder:
    """CPU-friendly ONNX speaker embedding extractor (lazy onnxruntime import)."""

    def __init__(self, model_path: Path | None = None) -> None:
        import onnxruntime

        path = Path(model_path) if model_path is not None else model_cache_path()
        if not path.is_file():
            raise FileNotFoundError(f"Voice ID model not found at {path}")
        options = onnxruntime.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.log_severity_level = 4
        self._session = onnxruntime.InferenceSession(
            str(path), providers=["CPUExecutionProvider"], sess_options=options
        )
        self._input_name = self._session.get_inputs()[0].name

    def encode(self, pcm_16k: bytes | np.ndarray) -> np.ndarray:
        feats = compute_fbank(pcm_16k, sr=SAMPLE_RATE)
        inp = feats[None, :, :]  # (1, T, 80)
        out = self._session.run(None, {self._input_name: inp})[0]
        return l2_normalize(np.asarray(out, dtype=np.float32).ravel())


def save_voiceprint(
    centroid: np.ndarray,
    *,
    threshold: float = SENSITIVITY_PRESETS[DEFAULT_SENSITIVITY],
    model_id: str = MODEL_ID,
    path: Path | None = None,
) -> Path:
    """Persist only the L2-normalized float vector and metadata (never raw audio)."""
    vec = l2_normalize(centroid)
    target = Path(path) if path is not None else voiceprint_path()
    payload = {
        "model_id": str(model_id),
        "enrolled_at": datetime.now(timezone.utc).isoformat(),
        "threshold": float(threshold),
        "embedding": [round(float(x), 6) for x in vec.tolist()],
    }
    atomic_write_text(target, json.dumps(payload, indent=2) + "\n")
    return target


def load_voiceprint(path: Path | None = None) -> Voiceprint | None:
    target = Path(path) if path is not None else voiceprint_path()
    if not target.is_file():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        emb = data.get("embedding")
        if not isinstance(emb, list) or not emb:
            return None
        return Voiceprint(
            embedding=tuple(float(x) for x in emb),
            model_id=str(data.get("model_id") or MODEL_ID),
            enrolled_at=str(data.get("enrolled_at") or ""),
            threshold=float(data.get("threshold", SENSITIVITY_PRESETS[DEFAULT_SENSITIVITY])),
        )
    except Exception:
        return None


def clear_voiceprint(path: Path | None = None) -> bool:
    target = Path(path) if path is not None else voiceprint_path()
    if target.is_file():
        target.unlink()
        return True
    return False


def is_enrolled(path: Path | None = None) -> bool:
    return load_voiceprint(path) is not None


def enroll_samples(
    samples: Sequence[bytes | np.ndarray],
    encoder: OnnxSpeakerEncoder,
    *,
    threshold: float = SENSITIVITY_PRESETS[DEFAULT_SENSITIVITY],
    model_id: str = MODEL_ID,
    path: Path | None = None,
) -> Voiceprint:
    """Extract embeddings from 16 kHz enrollment phrases and save their centroid."""
    embeddings = [encoder.encode(sample) for sample in samples]
    centroid = compute_centroid(embeddings)
    saved_path = save_voiceprint(
        centroid, threshold=threshold, model_id=model_id, path=path
    )
    vp = load_voiceprint(saved_path)
    assert vp is not None
    return vp


class VoiceVerifier:
    """Stateful speaker verifier with fail-open behavior when unenrolled."""

    def __init__(
        self,
        *,
        encoder: OnnxSpeakerEncoder | None = None,
        vp_path: Path | None = None,
        sensitivity: str = DEFAULT_SENSITIVITY,
        on_unenrolled_warning=None,
    ) -> None:
        self._encoder = encoder
        self._encoder_tried = encoder is not None
        self._vp_path = vp_path
        self._sensitivity = sensitivity
        self._on_unenrolled_warning = on_unenrolled_warning
        self._warned_unenrolled = False

    def set_sensitivity(self, sensitivity: str) -> None:
        self._sensitivity = str(sensitivity or DEFAULT_SENSITIVITY)

    def _get_encoder(self) -> OnnxSpeakerEncoder | None:
        if not self._encoder_tried:
            self._encoder_tried = True
            try:
                self._encoder = OnnxSpeakerEncoder()
            except Exception as exc:
                _LOGGER.debug(
                    "Voice ID encoder unavailable (%s); failing open.",
                    type(exc).__name__,
                )
                self._encoder = None
        return self._encoder

    def verify(self, pcm_16k: bytes | np.ndarray) -> VerifyResult:
        """Verify 16 kHz PCM audio against the enrolled owner voiceprint.

        Fails open (returns ``accepted=True``) if no voiceprint is enrolled or
        the ONNX encoder is unavailable so JARVIS never silently goes deaf.
        """
        vp = load_voiceprint(self._vp_path)
        if vp is None:
            if not self._warned_unenrolled:
                self._warned_unenrolled = True
                if callable(self._on_unenrolled_warning):
                    try:
                        self._on_unenrolled_warning()
                    except Exception:
                        pass
            return VerifyResult(accepted=True, score=None, reason="unenrolled")

        encoder = self._get_encoder()
        if encoder is None:
            return VerifyResult(accepted=True, score=None, reason="encoder_unavailable")

        try:
            emb = encoder.encode(pcm_16k)
            ref = np.asarray(vp.embedding, dtype=np.float32)
            score = cosine_similarity(emb, ref)
            thr = threshold_for(self._sensitivity)
            accepted = score >= thr
            _LOGGER.debug(
                "[VoiceID] similarity=%.3f threshold=%.2f accepted=%s",
                score,
                thr,
                accepted,
            )
            return VerifyResult(
                accepted=accepted,
                score=score,
                reason="match" if accepted else "mismatch",
            )
        except Exception as exc:
            _LOGGER.debug("[VoiceID] verify error (%s); failing open.", type(exc).__name__)
            return VerifyResult(accepted=True, score=None, reason="error")
