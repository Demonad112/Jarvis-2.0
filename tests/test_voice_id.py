from __future__ import annotations

import numpy as np

from core import speech_gate, voice_id


class _FakeEncoder:
    def __init__(self, mapping: dict[int, np.ndarray]) -> None:
        self._mapping = mapping

    def encode(self, pcm_16k) -> np.ndarray:
        arr = (
            np.frombuffer(pcm_16k, dtype=np.int16)
            if isinstance(pcm_16k, (bytes, bytearray))
            else np.asarray(pcm_16k, dtype=np.int16)
        )
        key = int(arr[0]) if arr.size else 0
        return voice_id.l2_normalize(self._mapping[key])


def test_centroid_math_and_cosine_similarity():
    e1 = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    e2 = np.array([0.9, 0.1, 0.0], dtype=np.float32)
    c = voice_id.compute_centroid([e1, e2])
    assert abs(float(np.linalg.norm(c)) - 1.0) < 1e-5
    assert voice_id.cosine_similarity(c, e1) > 0.99
    assert voice_id.cosine_similarity(c, np.array([0.0, 0.0, 1.0], dtype=np.float32)) == 0.0


def test_enroll_and_verify_thresholds(tmp_path):
    vp_file = tmp_path / "voiceprint.json"
    owner_vec = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
    other_vec = np.array([0.0, 1.0, 0.0, 0.0], dtype=np.float32)
    enc = _FakeEncoder({1: owner_vec, 2: other_vec})

    s_owner = np.full(1600, 1, dtype=np.int16)
    s_other = np.full(1600, 2, dtype=np.int16)

    vp = voice_id.enroll_samples([s_owner, s_owner], enc, path=vp_file)
    assert vp_file.is_file()
    assert vp.model_id == voice_id.MODEL_ID
    assert "audio" not in vp_file.read_text(encoding="utf-8").lower()

    verifier = voice_id.VoiceVerifier(encoder=enc, vp_path=vp_file, sensitivity="medium")
    res_ok = verifier.verify(s_owner)
    assert res_ok.accepted is True
    assert res_ok.score is not None and res_ok.score > 0.99

    res_no = verifier.verify(s_other)
    assert res_no.accepted is False
    assert res_no.score is not None and res_no.score < 0.1

    assert voice_id.clear_voiceprint(vp_file) is True
    assert voice_id.is_enrolled(vp_file) is False


def test_verifier_fails_open_when_unenrolled(tmp_path):
    vp_file = tmp_path / "missing_voiceprint.json"
    warned = []
    verifier = voice_id.VoiceVerifier(
        vp_path=vp_file,
        on_unenrolled_warning=lambda: warned.append(True),
    )
    pcm = np.zeros(1600, dtype=np.int16)
    r1 = verifier.verify(pcm)
    r2 = verifier.verify(pcm)
    assert r1.accepted is True and r1.reason == "unenrolled"
    assert r2.accepted is True and r2.reason == "unenrolled"
    assert len(warned) == 1  # warn only once


def test_compute_fbank_shape():
    pcm = (np.sin(np.linspace(0, 40, 11_200)) * 10000).astype(np.int16)
    feats = voice_id.compute_fbank(pcm)
    assert feats.ndim == 2
    assert feats.shape[1] == 80
    assert feats.shape[0] > 50


def test_speech_gate_onset_buffer_accepts_and_rejects():
    class _AlwaysVoice:
        def reset(self) -> None:
            pass

        def __call__(self, window: np.ndarray) -> float:
            return 0.9

    block = (np.ones(1024, dtype=np.int16) * 500).tobytes()  # 64 ms

    # Rejecting verifier: buffers ~0.7 s then silently drops everything.
    seen_rejected = []
    gate_reject = speech_gate.SpeechGate(
        _AlwaysVoice(),
        voice_verifier=lambda pcm: (seen_rejected.append(len(pcm)), False)[1],
        verify_seconds=0.2,
    )
    out_all = []
    t = 0.0
    for _ in range(4):
        out_all.extend(gate_reject.push(block, t))
        t += 0.064
    assert len(seen_rejected) == 1
    assert out_all == []

    # Accepting verifier: flushes buffered onset blocks once verified.
    seen_accepted = []
    gate_accept = speech_gate.SpeechGate(
        _AlwaysVoice(),
        voice_verifier=lambda pcm: (seen_accepted.append(len(pcm)), True)[1],
        verify_seconds=0.2,
    )
    out_ok = []
    t = 0.0
    for _ in range(4):
        out_ok.extend(gate_accept.push(block, t))
        t += 0.064
    assert len(seen_accepted) == 1
    assert len(out_ok) == 4
