"""Opt-in voice barge-in gate built on top of core/echo.py.

Lets the user interrupt JARVIS mid-sentence without false self-triggers:
- On headphones (`headphones=True`), playback does not bleed into the mic, so a
  short sustained voice burst (default 2 blocks / ~128 ms) triggers barge-in.
- On speakers (`headphones=False`), blocks are filtered through `EchoGuard` so
  JARVIS's own output is subtracted before counting sustained user speech.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.echo import EchoGuard


@dataclass(frozen=True)
class BargeInConfig:
    enabled: bool = False
    headphones: bool = False
    headphone_rms: float = 0.045
    headphone_blocks: int = 2  # ~128 ms at 64 ms/block


class BargeInGate:
    """Stateful per-turn voice interruption detector."""

    def __init__(
        self,
        echo: EchoGuard | None = None,
        config: BargeInConfig | None = None,
    ) -> None:
        self._echo = echo or EchoGuard()
        self._config = config or BargeInConfig()
        self._hp_run = 0

    @property
    def config(self) -> BargeInConfig:
        return self._config

    def configure(self, config: BargeInConfig) -> None:
        self._config = config
        self._hp_run = 0

    def reset(self) -> None:
        self._hp_run = 0
        if hasattr(self._echo, "reset"):
            self._echo.reset()
        elif hasattr(self._echo, "_run"):
            self._echo._run = 0

    def note_output(self, pcm, sr: int = 24_000) -> None:
        """Feed playback audio into the underlying echo guard."""
        self._echo.note_output(pcm, sr)

    def should_interrupt(self, mic_pcm, sr: int = 16_000) -> bool:
        """Return True when sustained user speech should cut off playback."""
        if not self._config.enabled:
            return False
        samples = np.asarray(mic_pcm, dtype=np.float32)
        if samples.size == 0:
            return False
        if self._config.headphones:
            rms = float(np.sqrt(np.mean(samples * samples)))
            if rms >= self._config.headphone_rms:
                self._hp_run += 1
            else:
                self._hp_run = 0
            return self._hp_run >= max(1, self._config.headphone_blocks)
        return bool(self._echo.is_user_speech(samples, sr))
