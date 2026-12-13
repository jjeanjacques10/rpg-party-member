"""Kokoro ONNX (padrao) e Piper (alternativa opcional, GPL-3.0)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .base import TTSProvider

KOKORO_MODEL = "kokoro-v1.0.onnx"
KOKORO_VOICES = "voices-v1.0.bin"


class KokoroTTS(TTSProvider):
    def __init__(self, models_dir: Path):
        self.folder = models_dir / "kokoro"
        self._kokoro = None

    def load(self) -> None:
        if self._kokoro is not None:
            return
        from kokoro_onnx import Kokoro

        model, voices = self.folder / KOKORO_MODEL, self.folder / KOKORO_VOICES
        if not model.exists() or not voices.exists():
            raise RuntimeError("Modelos do Kokoro ausentes: rode scripts/download_models.py")
        self._kokoro = Kokoro(str(model), str(voices))

    def synthesize(self, text: str, voice: str, speed: float) -> tuple[np.ndarray, int]:
        self.load()
        assert self._kokoro is not None
        samples, rate = self._kokoro.create(text, voice=voice, speed=speed, lang="pt-br")
        return samples.astype(np.float32), rate


class PiperTTS(TTSProvider):
    """`voice` e o nome de um arquivo em models/piper, ex.: pt_BR-faber-medium."""

    def __init__(self, models_dir: Path):
        self.folder = models_dir / "piper"
        self._voices: dict = {}

    def synthesize(self, text: str, voice: str, speed: float) -> tuple[np.ndarray, int]:
        try:
            from piper import PiperVoice, SynthesisConfig  # pyright: ignore[reportMissingImports]
        except ImportError as error:
            raise RuntimeError("Piper não instalado: uv sync --extra piper") from error
        if not voice.startswith("pt_"):
            voice = "pt_BR-faber-medium"
        if voice not in self._voices:
            path = self.folder / f"{voice}.onnx"
            if not path.exists():
                raise RuntimeError(f"Voz do Piper ausente: {path}")
            self._voices[voice] = PiperVoice.load(path)
        chunks = list(
            self._voices[voice].synthesize(text, syn_config=SynthesisConfig(length_scale=1 / speed))
        )
        samples = np.concatenate([c.audio_float_array for c in chunks]).astype(np.float32)
        return samples, chunks[0].sample_rate
