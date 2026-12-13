"""Vozes disponiveis para os personagens. As "com sotaque" sao de outros idiomas lendo portugues."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

# (id, nome, genero, nativa em portugues)
_KOKORO = (
    ("pf_dora", "Dora", "feminina", True),
    ("pm_alex", "Alex", "masculina", True),
    ("pm_santa", "Santa", "masculina", True),
    ("af_heart", "Heart", "feminina", False),
    ("af_bella", "Bella", "feminina", False),
    ("bf_emma", "Emma", "feminina", False),
    ("ef_dora", "Dora espanhola", "feminina", False),
    ("if_sara", "Sara", "feminina", False),
    ("ff_siwis", "Siwis", "feminina", False),
)
_PIPER = (
    ("pt_BR-faber-medium", "Faber", "masculina"),
    ("pt_BR-cadu-medium", "Cadu", "masculina"),
    ("pt_BR-jeff-medium", "Jeff", "masculina"),
    ("pt_BR-edresson-low", "Edresson", "masculina"),
)
DEFAULT_SAMPLE = "Pelas barbas do meu avô, eu vou na frente. Fiquem atrás de mim."


def is_piper(voice: str) -> bool:
    return voice.startswith("pt_")


def list_voices(models_dir: Path) -> list[dict]:
    voices = [{"id": i, "name": n, "gender": g, "native": native} for i, n, g, native in _KOKORO]
    if importlib.util.find_spec("piper"):  # extra opcional
        voices += [
            {"id": i, "name": n, "gender": g, "native": True}
            for i, n, g in _PIPER
            if (models_dir / "piper" / f"{i}.onnx").exists()
        ]
    return voices


def save_character_voice(folder: Path, voice: str) -> None:
    """Troca so a linha `voice:` da ficha, preservando comentarios e o resto do arquivo."""
    path = folder / "character.yaml"
    text = path.read_text(encoding="utf-8")
    line = f"voice: {voice}"
    updated, found = re.subn(r"(?m)^voice:.*$", line, text, count=1)
    path.write_text(updated if found else f"{text.rstrip()}\n{line}\n", encoding="utf-8")
