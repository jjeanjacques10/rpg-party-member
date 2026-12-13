from __future__ import annotations

import re
from abc import ABC, abstractmethod

import numpy as np


class TTSProvider(ABC):
    @abstractmethod
    def synthesize(self, text: str, voice: str, speed: float) -> tuple[np.ndarray, int]:
        """Retorna (amostras float32 mono, taxa de amostragem)."""

    def load(self) -> None:  # noqa: B027 - opcional
        """Pre-carrega o modelo para reduzir a latencia da primeira fala."""


def speakable(text: str) -> str:
    """Remove o que nao deve ser lido em voz alta (rubricas, markdown, emojis)."""
    text = re.sub(r"\*[^*\n]{0,200}\*|\([^)\n]{0,200}\)|\[[^\]\n]{0,200}\]", " ", text)
    text = re.sub(r"[*_#`>~\"“”]", "", text)
    text = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def split_sentences(text: str) -> list[str]:
    """Frases separadas permitem comecar a tocar antes de sintetizar tudo."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?…])\s+", text) if p.strip()]
    merged: list[str] = []
    for part in parts:
        if merged and len(merged[-1]) < 20:
            merged[-1] = f"{merged[-1]} {part}"
        else:
            merged.append(part)
    return merged
