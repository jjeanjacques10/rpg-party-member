"""Ficha do personagem em arquivos YAML/Markdown, independente do sistema de RPG."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

_META_KEYS = {"voice", "wake_words", "rules", "dnd5e"}


@dataclass
class Character:
    slug: str
    name: str
    sheet: dict[str, Any]
    personality: str
    background: str
    rules: str
    voice: str
    wake_words: list[str]
    seed_memories: list[dict[str, Any]]
    portrait: Path | None
    dnd5e: dict[str, Any]  # proficiencias e ataques; vazio = sem dados da 5a edicao
    soul: str = ""  # quem ele e por dentro (soul.md): valores, voz e limites

    def sheet_text(self) -> str:
        return yaml.safe_dump(self.sheet, allow_unicode=True, sort_keys=False).strip()


def _read_yaml(path: Path) -> Any:
    if not path.exists():
        return None
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip() if path.exists() else ""


def list_characters(base: Path) -> list[str]:
    return sorted(p.parent.name for p in base.glob("*/character.yaml"))


def load_character(base: Path, slug: str) -> Character:
    if slug not in list_characters(base):
        raise FileNotFoundError(f"Personagem '{slug}' não encontrado em {base}")
    folder = base / slug
    data = _read_yaml(folder / "character.yaml") or {}
    if not data.get("name"):
        raise ValueError(f"{folder / 'character.yaml'} precisa ter o campo 'name'")

    sheet = {k: v for k, v in data.items() if k not in _META_KEYS}
    for extra in ("inventory", "abilities"):
        value = _read_yaml(folder / f"{extra}.yaml")
        if value is not None:
            sheet[extra] = value

    seeds: list[dict[str, Any]] = []
    for path in sorted((folder / "memories").glob("*.yaml")):
        seeds.extend(_read_yaml(path) or [])

    portrait = next((p for p in folder.glob("portrait.*") if p.is_file()), None)
    return Character(
        slug=slug,
        name=str(data["name"]),
        sheet=sheet,
        personality=_read_text(folder / "personality.md"),
        background=_read_text(folder / "background.md"),
        rules=str(data.get("rules", "")).strip(),
        voice=str(data.get("voice", "pm_alex")),
        wake_words=[str(w) for w in data.get("wake_words") or [data["name"]]],
        seed_memories=seeds,
        portrait=portrait,
        dnd5e=data.get("dnd5e") or {},
        soul=_read_text(folder / "soul.md"),
    )
