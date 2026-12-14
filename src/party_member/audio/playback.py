"""Reproducao interrompivel no dispositivo de saida escolhido."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import numpy as np

CHIME_RATE = 22050


def chime() -> np.ndarray:
    """Duas notas curtas: "ouvi, estou pensando"."""
    notes = []
    for frequency, seconds in ((660.0, 0.09), (880.0, 0.13)):
        t = np.arange(int(CHIME_RATE * seconds)) / CHIME_RATE
        fade = np.minimum(1.0, np.minimum(t, t[::-1]) / 0.012)  # sem estalo
        notes.append(0.3 * fade * np.sin(2 * np.pi * frequency * t))
    return np.concatenate(notes).astype(np.float32)


class Player:
    def __init__(self, device: str | None = None, stream_factory: Callable[..., Any] | None = None):
        self.device = device
        self._stream_factory = stream_factory

    def play(
        self, samples: np.ndarray, sample_rate: int, volume: float, stop: threading.Event
    ) -> bool:
        """Toca em blocos de 50 ms; retorna False se foi interrompido."""
        factory = self._stream_factory
        if factory is None:
            import sounddevice as sd

            factory = sd.OutputStream
        audio = np.clip(samples * volume, -1.0, 1.0).astype(np.float32).reshape(-1, 1)
        block = max(1, sample_rate // 20)
        stream = factory(device=self.device, samplerate=sample_rate, channels=1, dtype="float32")
        stream.start()
        try:
            for offset in range(0, len(audio), block):
                if stop.is_set():
                    stream.abort()
                    return False
                stream.write(audio[offset : offset + block])
            stream.stop()
            return True
        finally:
            stream.close()
