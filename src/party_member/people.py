"""NPCs citados nas falas, sem LLM: cargo com nome ("prefeito Aldo"), cargo sozinho e nomes ja conhecidos."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .activation import plain
from .monsters import Monster

# cargo -> (rotulo, busca de imagem em ingles, palavra esperada no titulo)
ROLES: dict[str, tuple[str, str, str]] = {
    "prefeito": ("Prefeito", "burgomaster portrait", "burgomaster mayor burgermeister"),
    "rei": ("Rei", "medieval king illustration", "king"),
    "rainha": ("Rainha", "medieval queen illustration", "queen"),
    "principe": ("Príncipe", "medieval prince illustration", "prince"),
    "princesa": ("Princesa", "medieval princess illustration", "princess"),
    "mago": ("Mago", "wizard illustration", "wizard sorcerer magician"),
    "bruxa": ("Bruxa", "witch illustration", "witch"),
    "ferreiro": ("Ferreiro", "blacksmith painting", "blacksmith smith forge"),
    "mercador": ("Mercador", "merchant portrait painting", "merchant"),
    "guarda": ("Guarda", "soldier sentry painting", "soldier sentry guard"),
    "capitao": ("Capitão", "captain portrait painting", "captain"),
    "sacerdote": ("Sacerdote", "medieval priest illustration", "priest monk"),
    "sacerdotisa": ("Sacerdotisa", "priestess illustration", "priestess"),
    "estalajadeiro": ("Estalajadeiro", "innkeeper painting", "innkeeper inn tavern"),
    "taverneiro": ("Taverneiro", "innkeeper painting", "innkeeper inn tavern"),
    "cacador": ("Caçador", "hunter painting", "hunter"),
    "curandeiro": ("Curandeiro", "healer herbalist illustration", "healer herbalist"),
    "barao": ("Barão", "baron portrait painting", "baron"),
    "lorde": ("Lorde", "medieval lord illustration", "lord noble"),
    "lady": ("Lady", "medieval lady illustration", "lady"),
    "cavaleiro": ("Cavaleiro", "medieval knight illustration", "knight"),
    "pescador": ("Pescador", "fisherman painting", "fisherman fisher"),
    "minerador": ("Minerador", "medieval miner illustration", "miner"),
    "prisioneiro": ("Prisioneiro", "prisoner illustration", "prisoner captive"),
}
# Palavras com maiuscula que aparecem depois do cargo mas nao sao nomes.
_NOT_NAMES = set(
    "o a os as um uma de da do e que ele ela eu voces voce mas entao aqui ali agora disse fala diz".split()
)


@dataclass(frozen=True)
class Npc:
    name: str
    role: str  # chave de ROLES, ou vazio
    heard: str


def role_of(name: str) -> str:
    first = plain(name).split()[:1]
    return first[0] if first and first[0] in ROLES else ""


def picture_query(role: str) -> Monster:
    """Busca de imagem pelo cargo; a mesma ilustracao serve a todos daquele cargo."""
    _, query, words = ROLES[role]
    return Monster(f"npc-{role}", (role,), query, tuple(words.split()))


def detect(text: str, known: list[str], party: list[str]) -> list[Npc]:
    spoken = plain(text)
    excluded = {plain(n) for n in party if n}
    found: dict[str, Npc] = {}

    for name in known:  # nomes confirmados antes ou anotados na sessao
        key = plain(name)
        if key and key not in excluded and re.search(rf"\b{re.escape(key)}\b", spoken):
            found[key] = Npc(name, role_of(name), name)

    roles = "|".join(ROLES)
    words = re.findall(r"\w+", text)
    lowered = [plain(w) for w in words]
    for i, word in enumerate(lowered):
        if not re.fullmatch(roles, word):
            continue
        label = ROLES[word][0]
        following = words[i + 1] if i + 1 < len(words) else ""
        named = following[:1].isupper() and lowered[i + 1] not in _NOT_NAMES if following else False
        if named and lowered[i + 1] not in excluded:
            name = f"{label} {following}"
            found[plain(name)] = Npc(name, word, f"{words[i]} {following}")
        elif i and lowered[i - 1] in ("o", "a", "um", "uma", "do", "da", "ao", "pro"):
            found.setdefault(word, Npc(label, word, words[i]))

    # "prefeito" sozinho some quando ja ha um "Prefeito Aldo"
    named_roles = {n.role for n in found.values() if " " in n.name}
    return [n for n in found.values() if " " in n.name or n.role not in named_roles]
