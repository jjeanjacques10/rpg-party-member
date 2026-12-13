"""Gravacao curta sob demanda (narrar a cena): acumula o audio e devolve em 16 kHz."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from .vad import SAMPLE_RATE


class Recorder:
    """Recebe blocos do pipeline ja aberto ou abre o microfone so enquanto grava."""

    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        device: str | None = None,
        max_seconds: float = 120.0,
        stream_factory: Callable[..., Any] | None = None,
    ):
        self.sample_rate = sample_rate
        self.device = device
        self.max_samples = int(max_seconds * sample_rate)
        self._stream_factory = stream_factory
        self._stream: Any = None
        self._blocks: list[np.ndarray] = []
        self._size = 0

    def add(self, block: np.ndarray) -> None:
        if self._size < self.max_samples:
            self._blocks.append(block.copy())
            self._size += len(block)

    def open(self) -> None:
        factory = self._stream_factory
        if factory is None:
            import sounddevice as sd

            factory = sd.InputStream
        self._stream = factory(
            device=self.device,
            samplerate=self.sample_rate,
            channels=1,
            dtype="float32",
            callback=lambda indata, frames, time_info, status: self.add(indata[:, 0]),
        )
        self._stream.start()

    def close(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def audio(self) -> np.ndarray:
        if not self._blocks:
            return np.empty(0, dtype=np.float32)
        audio = np.concatenate(self._blocks)
        if self.sample_rate != SAMPLE_RATE:
            import soxr

            audio = soxr.resample(audio, self.sample_rate, SAMPLE_RATE)
        return audio.astype(np.float32)
