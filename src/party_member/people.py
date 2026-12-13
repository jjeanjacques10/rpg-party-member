"""NPCs citados nas falas, sem LLM: cargo com nome ("prefeito Aldo"), cargo sozinho e nomes ja conhecidos."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .activation import plain
from .monsters import Monster, _forms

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


# --- quem saiu ou voltou -------------------------------------------------------
_LEAVE = (
    r"(?:se )?(?:vai embora|vao embora|foi embora|foram embora|foge|fogem|fugiu|fugiram|desaparece|"
    r"desaparecem|desapareceu|desapareceram|some|somem|sumiu|sumiram|morre|morrem|morreu|morreram|"
    r"cai mort[oa]|caiu mort[oa]|(?:e|foi|foram|sao) (?:mort|derrotad)[oa]s?|despede|despediu|afasta|"
    r"afastou|retira|retirou|bate em retirada|deixa o grupo|deixou o grupo|vai na frente|"
    r"fica para tras|ficou para tras|"
    r"(?:sai|saiu|saem|sairam)(?=$| de cena| do grupo| embora| correndo| fugindo| pela porta))"
)
_ARRIVE = (
    r"(?:volta|voltou|voltam|voltaram|retorna|retornou|retornam|chega|chegou|chegam|chegaram|"
    r"aparece|apareceu|aparecem|apareceram|reaparece|reapareceu|surge|surgiu|surgem|entra|entrou|"
    r"entram|(?:sai|saem|saiu)(?= de tras| das sombras| da escuridao))"
)
_KILLED = r"(?:matei|matou|matamos|mataram|derrotei|derrotou|derrotamos|derrotaram|abateu)"
# Entre o nome e o verbo cabem ate duas palavras, mas nunca outro sujeito nem uma negacao.
_GAP = r"(?: (?!(?:nao|nunca|quase|quer|pode|tenta|tentou|quando|o|a|os|as|um|uma|e)\b)\w+){0,2}?"
_OBJECT_BEFORE = r"(?<!\bdo )(?<!\bda )(?<!\bde )(?<!\bdos )(?<!\bdas )(?<!\bno )(?<!\bna )"
_TITLES = {"irma", "irmao", "senhor", "senhora", "dona", "mestre"}


def aliases_for(name: str) -> list[str]:
    """Como a mesa costuma chamar: nome inteiro e cada parte dele ("prefeito", "aldo")."""
    full = plain(name)
    parts = [w for w in full.split() if len(w) > 2 and w not in _TITLES]
    return [full, *parts] if len(full.split()) > 1 else [full]


def presence(text: str, subjects: dict[str, list[str]]) -> dict[str, bool]:
    """Para quem a fala indica mudanca: False = saiu de cena, True = voltou."""
    changes: dict[str, bool] = {}
    for sentence in re.findall(r"[^.!?;]+[.!?;]?", text):
        if sentence.endswith("?"):
            continue
        for clause in re.split(r"\bmas\b", plain(sentence)):
            clause = " ".join(re.findall(r"\w+", clause))
            if re.match(r"(se|caso|sera que|e se)\b", clause):
                continue
            for key, aliases in subjects.items():
                longest = sorted({a for a in aliases if a}, key=len, reverse=True)
                if not longest:
                    continue
                who = rf"\b(?:{'|'.join(_forms(a) for a in longest)})\b"
                left = rf"{_OBJECT_BEFORE}{who}{_GAP} {_LEAVE}\b"
                killed = rf"(?<!quase )(?<!nao )\b{_KILLED} (?:o |a |os |as )?{who}"
                back = (
                    rf"{_OBJECT_BEFORE}{who}{_GAP} {_ARRIVE}\b|\b{_ARRIVE} (?:o |a |os |as )?{who}"
                )
                if re.search(left, clause) or re.search(killed, clause):
                    changes[key] = False
                elif re.search(back, clause):
                    changes[key] = True
    return changes
