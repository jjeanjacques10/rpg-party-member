"""Pipeline: microfone -> fila -> VAD (thread) -> fila -> Whisper (thread) -> callback.

A callback do PortAudio apenas enfileira; nada lento (LLM, banco, TTS) roda no caminho do audio.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from .vad import SAMPLE_RATE, Segmenter

log = logging.getLogger(__name__)


def split_by_speaker(
    words: list[tuple[float, float, str]], turns: list[tuple[float, float, Any]]
) -> list[tuple[str, Any]]:
    """Da a cada palavra o turno que mais a cobre (ou o mais proximo) e junta as vizinhas."""

    def closeness(turn: tuple[float, float, Any], start: float, end: float) -> tuple[float, float]:
        overlap = min(end, turn[1]) - max(start, turn[0])
        return (max(overlap, 0.0), -abs((turn[0] + turn[1]) / 2 - (start + end) / 2))

    lines: list[tuple[str, Any]] = []
    for start, end, word in words:
        who = max(turns, key=lambda turn: closeness(turn, start, end))[2]
        if lines and lines[-1][1][0] == who[0]:  # mesma pessoa: continua a frase
            lines[-1] = (f"{lines[-1][0]} {word}", lines[-1][1])
        else:
            lines.append((word, who))
    return lines


def _put_drop_oldest(target: queue.Queue, item: Any) -> None:
    while True:
        try:
            target.put_nowait(item)
            return
        except queue.Full:
            try:
                target.get_nowait()
                log.warning("Processamento atrasado: descartando audio antigo")
            except queue.Empty:
                pass


class AudioPipeline:
    def __init__(
        self,
        segmenter: Segmenter,
        transcriber: Any,
        on_text: Callable[[str, Any], None],  # (texto, quem falou)
        on_status: Callable[[str], None] = lambda status: None,
        device: str | None = None,
        sample_rate: int = SAMPLE_RATE,
        denoise: bool = False,
        stream_factory: Callable[..., Any] | None = None,
        identify: Callable[[np.ndarray], Any] | None = None,
        preview: Any = None,  # transcritor rapido para o rascunho ao vivo
        on_partial: Callable[[str], None] = lambda text: None,
        preview_interval_s: float = 1.0,
    ):
        self.segmenter = segmenter
        self.transcriber = transcriber
        self.on_text = on_text
        self.identify = identify
        self.preview = preview
        self.on_partial = on_partial
        self.preview_interval_s = preview_interval_s
        self._partial = ""
        self._previewed_at = 0.0
        self.on_status = on_status
        self.device = device
        self.sample_rate = sample_rate
        self.denoise = denoise
        self.muted = False
        self.tap: Callable[[np.ndarray], None] | None = None  # copia do audio (narrar cena)
        self._stream_factory = stream_factory
        self._stream: Any = None
        self._frames: queue.Queue = queue.Queue(maxsize=1500)
        self._segments: queue.Queue = queue.Queue(maxsize=20)
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._resampler: Any = None

    @property
    def in_speech(self) -> bool:
        return self.segmenter.in_speech

    def feed(self, block: np.ndarray) -> None:
        """Entrada de audio mono float32 na taxa configurada (chamada pelo PortAudio)."""
        tap = self.tap
        if tap is not None:
            tap(block)
        _put_drop_oldest(self._frames, block.copy())

    def _callback(self, indata, frames, time_info, status) -> None:
        if status:
            log.debug("PortAudio: %s", status)
        self.feed(indata[:, 0])

    def start(self) -> None:
        if self.sample_rate != SAMPLE_RATE:
            import soxr

            self._resampler = soxr.ResampleStream(self.sample_rate, SAMPLE_RATE, 1, dtype="float32")
        factory = self._stream_factory
        if factory is None:
            import sounddevice as sd

            factory = sd.InputStream
        self._stop.clear()
        self._stream = factory(
            device=self.device,
            samplerate=self.sample_rate,
            channels=1,
            dtype="float32",
            blocksize=self.sample_rate // 20,  # 50 ms
            callback=self._callback,
        )
        self._threads = [
            threading.Thread(target=self._segment_loop, name="vad", daemon=True),
            threading.Thread(target=self._transcribe_loop, name="stt", daemon=True),
        ]
        for thread in self._threads:
            thread.start()
        self._stream.start()

    def stop(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=5)
        self._threads = []

    def _segment_loop(self) -> None:
        while not self._stop.is_set():
            try:
                block = self._frames.get(timeout=0.1)
            except queue.Empty:
                continue
            if self.muted:  # evita que o personagem escute a propria voz
                self.segmenter.reset()
                continue
            try:
                if self._resampler is not None:
                    block = self._resampler.resample_chunk(block)
                for segment in self.segmenter.feed(block):
                    _put_drop_oldest(self._segments, segment)
            except Exception:
                log.exception("Erro no VAD")

    def _lines(self, segment: np.ndarray) -> list[tuple[str, Any]]:
        """Texto do trecho, separado por falante quando mais de uma pessoa falou nele."""
        turns: list[tuple[float, float, Any]] = []
        if self.identify:
            try:  # reconhecer a voz nunca pode impedir a transcricao
                turns = self.identify(segment) or []
            except Exception:
                log.exception("Falha ao reconhecer a voz")
        if len(turns) > 1:  # uma unica transcricao, repartida pelo horario de cada palavra
            result = self.transcriber.transcribe(segment, words=True)
            if result.words:
                return split_by_speaker(result.words, turns)
        else:
            result = self.transcriber.transcribe(segment)
        who = turns[0][2] if len(turns) == 1 else None
        return [(result.text, who)] if result.text else []

    def _show_partial(self, text: str) -> None:
        if text != self._partial:
            self._partial = text
            self.on_partial(text)

    def _preview_step(self) -> None:
        """Transcreve o que ja foi dito da fala em andamento; nunca e gravado nem ativa nada."""
        if not self.preview or self.muted or not self.segmenter.in_speech:
            self._show_partial("")
            return
        if time.monotonic() - self._previewed_at < self.preview_interval_s:
            return
        audio = self.segmenter.current()
        if len(audio) < SAMPLE_RATE * 0.8:
            return
        self._previewed_at = time.monotonic()
        try:
            text = self.preview.transcribe(audio, beam_size=1).text
        except Exception:
            log.exception("Erro no rascunho ao vivo")
            return
        if text and self.segmenter.in_speech and not self.muted:
            self._show_partial(text)

    def _transcribe_loop(self) -> None:
        try:
            self.on_status("loading")
            self.transcriber.load()
            self.on_status("idle")
        except Exception:
            log.exception("Falha ao carregar o modelo de transcricao")
            self.on_status("error")
            return
        if self.preview:
            try:
                self.preview.load()
            except Exception:
                log.exception("Rascunho ao vivo desligado: modelo rapido indisponivel")
                self.preview = None
        while not self._stop.is_set():
            try:
                segment = self._segments.get(timeout=0.1)
            except queue.Empty:  # o texto final tem prioridade sobre o rascunho
                self._preview_step()
                continue
            self.on_status("transcribing")
            try:
                if self.denoise:
                    import noisereduce  # pyright: ignore[reportMissingImports]  # extra `denoise`

                    segment = noisereduce.reduce_noise(y=segment, sr=SAMPLE_RATE).astype(np.float32)
                for text, who in self._lines(segment):
                    self.on_text(text, who)
                self.on_status("idle")
            except Exception:
                log.exception("Erro na transcricao")
                self.on_status("error")
            self._show_partial("")
