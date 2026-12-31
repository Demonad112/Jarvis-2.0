from __future__ import annotations

import numpy as np

from core.echo import EchoGuard, correlates_with_reference
from core.system import audio_ducking, audio_loopback


def _make_speech_like_signal(num_samples: int, sr: int = 16_000, seed: int = 7) -> np.ndarray:
    """Broadband harmonic + modulated signal resembling speech/music vocals."""
    rng = np.random.default_rng(seed)
    t = np.arange(num_samples, dtype=np.float32) / sr
    sig = (
        0.35 * np.sin(2 * np.pi * 310 * t)
        + 0.25 * np.sin(2 * np.pi * 780 * t)
        + 0.20 * np.sin(2 * np.pi * 1650 * t)
        + 0.20 * rng.standard_normal(num_samples).astype(np.float32)
    )
    sig = sig / max(1e-6, float(np.max(np.abs(sig)))) * 0.5
    return np.clip(np.rint(sig * 32767.0), -32768, 32767).astype(np.int16)


def test_ring_buffer_write_read_and_wraparound():
    cap = audio_loopback.SystemLoopbackCapture(sample_rate=16_000, buffer_seconds=0.1)
    assert cap.read_reference(256).size == 0

    chunk1 = np.arange(1000, dtype=np.int16)
    cap.write_reference(chunk1, src_rate=16_000, channels=1)
    got1 = cap.read_reference(500)
    assert np.array_equal(got1, np.arange(500, 1000, dtype=np.int16))

    # Write past capacity to exercise wrap-around.
    chunk2 = np.arange(1000, 2200, dtype=np.int16)
    cap.write_reference(chunk2, src_rate=16_000, channels=1)
    got2 = cap.read_reference(600)
    assert np.array_equal(got2, np.arange(1600, 2200, dtype=np.int16))


def test_downmix_and_resample_stereo_48k_to_mono_16k():
    # 480 stereo frames at 48 kHz -> 160 mono frames at 16 kHz.
    left = np.full(480, 10000, dtype=np.int16)
    right = np.full(480, 20000, dtype=np.int16)
    interleaved = np.empty(960, dtype=np.int16)
    interleaved[0::2] = left
    interleaved[1::2] = right

    mono = audio_loopback.downmix_and_resample(interleaved, channels=2, src_rate=48_000)
    assert mono.dtype == np.int16
    assert mono.size == 160
    assert abs(int(mono.mean()) - 15000) < 5


def test_non_windows_loopback_degrades_to_noop(monkeypatch):
    monkeypatch.setattr(audio_loopback, "_OS", "Linux")
    assert audio_loopback.is_supported() is False

    cap = audio_loopback.SystemLoopbackCapture()
    assert cap.start() is False
    assert cap.running is False
    assert cap.read_reference(1024).size == 0
    cap.stop()


def test_echo_guard_rejects_delayed_system_audio():
    sr = 16_000
    # 400 ms of Spotify/YouTube playback in loopback buffer.
    ref = _make_speech_like_signal(int(sr * 0.40), sr=sr, seed=11)
    delay = int(sr * 0.045)  # 45 ms acoustic delay
    frame_len = 1024
    # Mic picks up an attenuated, delayed copy of the speaker audio + slight room noise.
    rng = np.random.default_rng(99)
    room_noise = (rng.standard_normal(frame_len) * 120.0).astype(np.float32)
    mic_src = ref[-(frame_len + delay) : -delay].astype(np.float32) * 0.45 + room_noise
    mic = np.clip(np.rint(mic_src), -32768, 32767).astype(np.int16)

    guard = EchoGuard()
    corr, residual = correlates_with_reference(mic, ref, sr)
    assert corr > 0.75
    assert residual < 0.25
    assert guard.is_system_audio(mic, ref, sr) is True
    assert guard.last_system_correlation > 0.75


def test_echo_guard_passes_near_field_user_speech_over_music():
    sr = 16_000
    ref = _make_speech_like_signal(int(sr * 0.40), sr=sr, seed=21)
    delay = int(sr * 0.04)
    frame_len = 1024

    # Independent near-field user voice with distinct spectral bands (higher energy).
    t = np.arange(frame_len, dtype=np.float32) / sr
    user_voice = (
        0.55 * np.sin(2 * np.pi * 520 * t)
        + 0.45 * np.sin(2 * np.pi * 2400 * t)
        + 0.35 * np.sin(2 * np.pi * 4300 * t)
    )
    user_pcm = np.clip(np.rint(user_voice * 18000.0), -32768, 32767).astype(np.float32)
    speaker_leak = ref[-(frame_len + delay) : -delay].astype(np.float32) * 0.15
    mic = np.clip(np.rint(user_pcm + speaker_leak), -32768, 32767).astype(np.int16)

    guard = EchoGuard()
    assert guard.is_system_audio(mic, ref, sr) is False


def test_echo_guard_passes_speech_when_system_audio_is_silent():
    sr = 16_000
    silent_ref = np.zeros(int(sr * 0.40), dtype=np.int16)
    mic = _make_speech_like_signal(1024, sr=sr, seed=5)
    guard = EchoGuard()
    assert guard.is_system_audio(mic, silent_ref, sr) is False


def test_media_ducker_noop_on_non_windows(monkeypatch):
    monkeypatch.setattr(audio_ducking, "_OS", "Darwin")
    ducker = audio_ducking.MediaDucker()
    assert ducker.duck() is False
    assert ducker.ducked is False
    assert ducker.restore() is False


def test_media_ducker_ducks_and_restores_sessions(monkeypatch):
    class _FakeVol:
        def __init__(self, level: float) -> None:
            self.level = level

        def GetMasterVolume(self) -> float:
            return self.level

        def SetMasterVolume(self, value: float, _ctx) -> None:
            self.level = float(value)

    spotify_vol = _FakeVol(0.85)
    quiet_vol = _FakeVol(0.10)

    monkeypatch.setattr(audio_ducking, "_OS", "Windows")
    ducker = audio_ducking.MediaDucker(duck_level=0.20)
    monkeypatch.setattr(
        ducker,
        "_iter_other_sessions",
        lambda: [(1001, spotify_vol), (1002, quiet_vol)],
    )

    assert ducker.duck() is True
    assert abs(spotify_vol.level - 0.20) < 1e-6
    assert abs(quiet_vol.level - 0.10) < 1e-6  # already quieter than duck target

    # Second duck while already ducked must be idempotent and keep original saved volume.
    assert ducker.duck() is True
    assert ducker.restore() is True
    assert abs(spotify_vol.level - 0.85) < 1e-6
    assert ducker.ducked is False
