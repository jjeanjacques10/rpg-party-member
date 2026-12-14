"""Segmentacao de fala com o VADIterator oficial do Silero VAD (ONNX)."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from typing import Any

import numpy as np

SAMPLE_RATE = 16000
WINDOW = 512  # tamanho de janela exigido pelo Silero em 16 kHz
CUT_SEARCH_WINDOWS = 3 * SAMPLE_RATE // WINDOW  # ultimos 3 s


def load_vad_iterator(threshold: float, min_silence_ms: int) -> Any:
    from silero_vad import VADIterator, load_silero_vad

    return VADIterator(
        load_silero_vad(onnx=True),
        threshold=threshold,
        sampling_rate=SAMPLE_RATE,
        min_silence_duration_ms=min_silence_ms,
    )


class Segmenter:
    """Recebe audio 16 kHz em blocos arbitrarios e entrega trechos de fala completos."""

    def __init__(
        self,
        vad: Callable[[np.ndarray], dict | None] | Any,
        max_segment_s: float = 25.0,
        pre_roll_s: float = 0.4,
        min_segment_s: float = 0.3,
    ):
        self.vad = vad
        self.max_samples = int(max_segment_s * SAMPLE_RATE)
        self.min_samples = int(min_segment_s * SAMPLE_RATE)
        # Buffer circular: guarda o instante anterior a deteccao para nao cortar a 1a silaba.
        self.pre_roll: deque[np.ndarray] = deque(
            maxlen=max(1, int(pre_roll_s * SAMPLE_RATE / WINDOW))
        )
        self._pending = np.empty(0, dtype=np.float32)
        self._speech: list[np.ndarray] = []
        self.in_speech = False

    def reset(self) -> None:
        self.pre_roll.clear()
        self._pending = np.empty(0, dtype=np.float32)
        self._speech = []
        self.in_speech = False
        if hasattr(self.vad, "reset_states"):
            self.vad.reset_states()

    def current(self) -> np.ndarray:
        """Copia da fala ainda em andamento (para o rascunho ao vivo)."""
        parts = list(self._speech)
        return np.concatenate(parts) if parts else np.empty(0, dtype=np.float32)

    def _quietest_cut(self) -> int:
        """Onde cortar uma fala longa: depois da janela de menor volume no fim do trecho."""
        start = max(1, len(self._speech) - CUT_SEARCH_WINDOWS, len(self._speech) // 2)
        tail = range(len(self._speech) - 1, start - 1, -1)  # empate: o corte mais tarde
        return min(tail, key=lambda i: float(np.mean(np.square(self._speech[i])))) + 1

    def feed(self, samples: np.ndarray) -> list[np.ndarray]:
        self._pending = np.concatenate([self._pending, samples.astype(np.float32)])
        finished: list[np.ndarray] = []
        while len(self._pending) >= WINDOW:
            window, self._pending = self._pending[:WINDOW], self._pending[WINDOW:]
            event = self.vad(window)
            if self.in_speech:
                self._speech.append(window)
            elif event and "start" in event:
                self.in_speech = True
                self._speech = [*self.pre_roll, window]
            self.pre_roll.append(window)

            if not self.in_speech:
                continue
            ended = bool(event and "end" in event)
            too_long = sum(len(w) for w in self._speech) >= self.max_samples
            if ended or too_long:
                # Num corte por tamanho a fala continua: corta na parte mais baixa dos ultimos
                # segundos (nao no meio de uma palavra) e o resto abre o proximo trecho.
                cut = len(self._speech) if ended else self._quietest_cut()
                segment = np.concatenate(self._speech[:cut])
                if len(segment) >= self.min_samples:
                    finished.append(segment)
                self._speech = self._speech[cut:]
                self.pre_roll.clear()
                self.in_speech = not ended
        return finished
