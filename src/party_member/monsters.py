"""Monstros em cena: reconhecidos pelo nome nas falas (sem LLM), com imagem do Wikimedia Commons.

Somente o nome do monstro sai do computador, para a busca da imagem. As imagens ficam em cache em
data/monsters/, com autor e licenca para serem creditados na tela.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .activation import plain

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "party-member/0.1 (local tabletop app)"
MAX_CANDIDATES = 6
# Fotos de cosplay, mascaras e lugares homonimos nao servem para mostrar o monstro.
_NOISE = re.compile(
    r"cosplay|comiccon|comic con|fan expo|larp|mask|costume|geograph|church|park|street|machine|station|logo|map"
)


@dataclass(frozen=True)
class Monster:
    name: str  # como aparece na tela
    aliases: tuple[str, ...]
    query: str  # busca em ingles
    keywords: tuple[str, ...]  # pelo menos um precisa estar no titulo da imagem


def _m(name: str, aliases: str, query: str, keywords: str = "") -> Monster:
    words = tuple(a.strip() for a in aliases.split(",") if a.strip())
    return Monster(name, words, query, tuple((keywords or query.split()[0]).split()))


CATALOG = (
    _m("Goblin", "goblin, gobelim, duende maligno", "goblin illustration"),
    _m("Hobgoblin", "hobgoblin", "hobgoblin illustration"),
    _m("Kobold", "kobold, cobold", "kobold illustration"),
    _m("Orc", "orc, orque", "orc fantasy", "orc"),
    _m("Ogro", "ogro", "ogre illustration", "ogre"),
    _m("Troll", "troll", "troll illustration"),
    _m("Dragão", "dragao, dragoes", "dragon illustration", "dragon"),
    _m("Wyvern", "wyvern, serpe", "wyvern"),
    _m("Esqueleto", "esqueleto", "skeleton warrior illustration", "skeleton"),
    _m("Zumbi", "zumbi, morto vivo, mortos vivos", "zombie illustration", "zombie undead"),
    _m("Carniçal", "carnical, ghoul", "ghoul illustration"),
    _m("Vampiro", "vampiro", "vampire illustration", "vampire"),
    _m("Fantasma", "fantasma, assombracao", "ghost illustration", "ghost"),
    _m("Espectro", "espectro", "wraith spectre illustration", "wraith spectre specter"),
    _m("Lich", "lich", "lich undead", "lich"),
    _m("Lobisomem", "lobisomem, lobisomens", "werewolf illustration", "werewolf"),
    _m("Lobo", "lobo, lobos", "wolf illustration", "wolf"),
    _m("Urso", "urso", "bear illustration", "bear"),
    _m("Aranha gigante", "aranha", "giant spider illustration", "spider"),
    _m("Serpente", "serpente, cobra gigante", "giant serpent illustration", "serpent snake"),
    _m("Morcego", "morcego", "bat illustration", "bat"),
    _m("Rato gigante", "rato gigante, ratazana", "giant rat illustration", "rat"),
    _m("Crocodilo", "crocodilo, jacare", "crocodile illustration", "crocodile"),
    _m("Tubarão", "tubarao, tubaroes", "shark illustration", "shark"),
    _m("Kraken", "kraken, lula gigante", "kraken illustration"),
    _m("Merrow", "merrow, meryl, homem sereia", "merman illustration", "merman triton"),
    _m("Sereia", "sereia", "mermaid illustration", "mermaid siren"),
    _m("Sahuagin", "sahuagin, homem peixe", "fish man monster illustration", "fish"),
    _m("Drow", "drow, drol, elfo negro, elfo sombrio", "drow dark elf", "drow"),
    _m("Cultista", "cultista", "hooded cultist ritual illustration", "cult hooded ritual occult"),
    _m("Bandido", "bandido, salteador", "bandit brigand illustration", "bandit brigand highwayman"),
    _m("Pirata", "pirata", "pirate illustration", "pirate"),
    _m("Minotauro", "minotauro", "minotaur illustration", "minotaur"),
    _m("Harpia", "harpia", "harpy illustration", "harpy"),
    _m("Medusa", "medusa, gorgona", "gorgon medusa illustration", "medusa gorgon"),
    _m("Basilisco", "basilisco", "basilisk illustration", "basilisk"),
    _m("Mantícora", "manticora", "manticore illustration", "manticore"),
    _m("Grifo", "grifo", "griffin illustration", "griffin gryphon"),
    _m("Quimera", "quimera", "chimera monster illustration", "chimera chimaera"),
    _m("Hidra", "hidra", "hydra monster illustration", "hydra"),
    _m("Gárgula", "gargula", "gargoyle", "gargoyle"),
    _m("Golem", "golem", "golem illustration"),
    _m("Elemental", "elemental do fogo, elemental da agua, elemental da terra, elemental do ar, elemental",
       "elemental spirit illustration", "elemental"),
    _m("Demônio", "demonio", "demon illustration", "demon devil"),
    _m("Diabo", "diabo, diabrete", "devil imp illustration", "devil imp"),
    _m("Gigante", "um gigante, o gigante, gigantes, gigante de gelo, gigante de fogo, gigante de pedra",
       "giant ogre illustration", "giant"),
    _m("Mímico", "mimico, bau com dentes", "mimic chest monster", "mimic"),
    _m("Gnoll", "gnoll", "gnoll"),
    _m("Bugbear", "bugbear", "bugbear"),
    _m("Yeti", "yeti, abominavel homem das neves", "yeti illustration"),
    _m("Fada", "fada", "fairy illustration", "fairy"),
)  # fmt: skip


def _forms(alias: str) -> str:
    """Padrao do nome com o plural mais comum do portugues."""
    plural = alias + "s"
    if alias.endswith("m"):
        plural = alias[:-1] + "ns"
    elif alias.endswith(("r", "z")):
        plural = alias + "es"
    return f"(?:{re.escape(plural)}|{re.escape(alias)})"


Fetch = Callable[[str, dict[str, str] | None], tuple[bytes, str]]


def http_fetch(url: str, params: dict[str, str] | None = None) -> tuple[bytes, str]:
    import httpx

    response = httpx.get(
        url, params=params, headers={"User-Agent": USER_AGENT}, timeout=15, follow_redirects=True
    )
    response.raise_for_status()
    return response.content, response.headers.get("content-type", "")


def _clean(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()[:80]


class MonsterLibrary:
    def __init__(self, data_dir: Path, fetch: Fetch = http_fetch):
        self.folder = data_dir / "monsters"
        self.path = data_dir / "monsters.json"
        self.fetch = fetch
        saved = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.aliases: dict[str, str] = saved.get("aliases", {})  # palavra ouvida -> nome correto
        self.images: dict[str, dict[str, Any]] = saved.get("images", {})
        self.people: list[str] = saved.get("people", [])  # NPCs confirmados pela mesa
        self.colors: dict[str, int] = saved.get("colors", {})  # nome -> cor na tela
        self.hidden: list[str] = saved.get("hidden", [])  # tirados do grupo

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "aliases": self.aliases, "images": self.images, "people": self.people,
            "colors": self.colors, "hidden": self.hidden,
        }  # fmt: skip
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def lookup(self, name: str) -> Monster:
        wanted = plain(name).strip()
        for monster in CATALOG:
            if wanted == plain(monster.name) or wanted in monster.aliases:
                return monster
        words = tuple(w for w in re.findall(r"\w+", wanted) if len(w) > 2) or (wanted,)
        return Monster(name.strip(), (wanted,), f"{wanted} monster illustration", words)

    def detect(self, text: str) -> list[tuple[str, Monster]]:
        """(palavra ouvida, monstro) para cada criatura citada."""
        spoken = plain(text).replace("-", " ")
        candidates = [(alias, self.lookup(name)) for alias, name in self.aliases.items()]
        candidates += [(alias, m) for m in CATALOG for alias in m.aliases]
        found: dict[str, tuple[str, Monster]] = {}
        for alias, monster in sorted(candidates, key=lambda c: -len(c[0])):
            match = re.search(rf"\b{_forms(alias)}\b", spoken)
            if match:
                found.setdefault(monster.name, (alias, monster))
                spoken = spoken[: match.start()] + " " + spoken[match.end() :]
        return list(found.values())

    def _search(self, monster: Monster) -> list[dict[str, str]]:
        params = {
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"{monster.query} filetype:bitmap|drawing", "gsrnamespace": "6",
            "gsrlimit": "20", "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": "480",
        }  # fmt: skip
        body, _ = self.fetch(API, params)
        pages = json.loads(body).get("query", {}).get("pages", {})
        results = []
        for page in sorted(pages.values(), key=lambda p: p.get("index", 0)):
            title = plain(page.get("title", "")).removeprefix("file:")
            info = (page.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata", {})
            license_name = meta.get("LicenseShortName", {}).get("value", "")
            if not info.get("thumburl") or _NOISE.search(title):
                continue
            if not any(word in title for word in monster.keywords):
                continue
            if not re.match(r"(cc0|cc by|public domain|pd)", license_name.lower()):
                continue  # so imagens de uso livre
            results.append(
                {
                    "url": info["thumburl"],
                    "page": info.get("descriptionurl", ""),
                    "license": license_name,
                    "author": _clean(meta.get("Artist", {}).get("value", ""))
                    or "autor não informado",
                }
            )
        return results[:MAX_CANDIDATES]

    def picture(self, name: str, step: int = 0) -> dict[str, str] | None:
        """Imagem escolhida para o monstro (baixada uma vez). `step` passa para a proxima."""
        return self.picture_of(self.lookup(name), step)

    def picture_of(self, monster: Monster, step: int = 0) -> dict[str, str] | None:
        key = re.sub(r"[^a-z0-9]+", "-", plain(monster.name)).strip("-") or "monstro"
        entry = self.images.get(key)
        if entry is None or not entry["candidates"]:
            entry = {"candidates": self._search(monster), "index": 0}
            if not entry["candidates"]:
                return None  # nao guarda o vazio: numa proxima vez pode haver imagem
            self.images[key] = entry
        candidates = entry["candidates"]
        entry["index"] = (entry["index"] + step) % len(candidates)
        chosen = candidates[entry["index"]]
        file = next(iter(self.folder.glob(f"{key}-{entry['index']}.*")), None)
        if file is None:
            body, content_type = self.fetch(chosen["url"], None)
            suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(
                content_type.split(";")[0]
            )
            if suffix is None:
                return None
            self.folder.mkdir(parents=True, exist_ok=True)
            file = self.folder / f"{key}-{entry['index']}{suffix}"
            file.write_bytes(body)
        self.save()
        return {"file": file.name, **{k: chosen[k] for k in ("page", "license", "author")}}
