from __future__ import annotations

from pathlib import Path

from .base import TTSProvider, speakable, split_sentences
from .engines import KokoroTTS, PiperTTS
from .voices import is_piper

__all__ = ["TTSProvider", "create_tts", "speakable", "split_sentences"]


class RoutedTTS(TTSProvider):
    """Escolhe o motor pela voz: cada personagem pode usar Kokoro ou Piper."""

    def __init__(self, models_dir: Path, preferred: str = "kokoro"):
        self.kokoro, self.piper = KokoroTTS(models_dir), PiperTTS(models_dir)
        self.preferred = self.piper if preferred == "piper" else self.kokoro

    def load(self) -> None:
        self.preferred.load()

    def synthesize(self, text, voice, speed):
        engine = self.piper if is_piper(voice) else self.kokoro
        return engine.synthesize(text, voice, speed)


def create_tts(engine: str, models_dir: Path) -> TTSProvider | None:
    if engine in ("kokoro", "piper"):
        return RoutedTTS(models_dir, engine)
    return None
