"""Regras da 5a edicao (SRD 5.1, CC BY 4.0) para o que um personagem jogador faz em cena.

Tudo aqui e deterministico: o modelo escolhe a acao; o codigo decide se ela e permitida, o que e
gasto, se ha vantagem ou desvantagem e o que acontece com os pontos de vida. Fora do escopo: magias,
concentracao, exaustao, cobertura, alcance e iniciativa dos outros.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from .activation import plain
from .dice import ABILITIES, SKILLS, leading_int

# condicao -> efeitos nas rolagens do proprio personagem
CONDITIONS: dict[str, dict[str, Any]] = {
    "envenenado": {"ataque": "desvantagem", "teste": "desvantagem"},
    "amedrontado": {"ataque": "desvantagem", "teste": "desvantagem"},
    "caído": {"ataque": "desvantagem"},
    "cego": {"ataque": "desvantagem"},
    "impedido": {"ataque": "desvantagem", "salvaguarda destreza": "desvantagem"},
    "invisível": {"ataque": "vantagem"},
    "agarrado": {},
    "incapacitado": {"sem_acoes": True},
    "atordoado": {"sem_acoes": True, "falha": ("força", "destreza")},
    "paralisado": {"sem_acoes": True, "falha": ("força", "destreza")},
    "inconsciente": {"sem_acoes": True, "falha": ("força", "destreza")},
}
RESOURCES = {
    "retomar_folego": {"nome": "Retomar Fôlego", "custo": "bonus", "descanso": "curto"},
    "surto_de_acao": {"nome": "Surto de Ação", "custo": "", "descanso": "curto"},
    "pocao_de_cura": {"nome": "Poção de Cura", "custo": "acao", "descanso": ""},
}


class RuleError(ValueError):
    """A regra nao permite; a mensagem pode ser dita pelo personagem."""


@dataclass(frozen=True)
class Profile:
    level: int
    max_hp: int
    proficiency: int
    attacks_per_action: int
    resources: tuple[str, ...]
    resistances: tuple[str, ...]
    hit_die: int
    constitution: int  # modificador
    potions: int
    extras: dict[str, dict[str, Any]] = field(default_factory=dict)  # recursos da ficha


def sheet_resources(abilities: list) -> dict[str, dict[str, Any]]:
    """ "Nome (3 por descanso longo): como ação, ... recupera 1d8 + 2 PV"."""
    found: dict[str, dict[str, Any]] = {}
    for line in map(str, abilities):
        match = re.match(
            r"\s*([^(:]+?)\s*\((\d+) (?:vez(?:es)? )?por descanso (curto|longo)\)", line
        )
        if not match:
            continue
        name, text = match[1], plain(line)
        heal = re.search(r"recupera (\d+d\d+(?:\s*\+\s*\d+)?)", text)
        cost = re.search(r"como (acao bonus|acao)", text)
        found[re.sub(r"\W+", "_", plain(name)).strip("_")[:40]] = {
            "nome": name,
            "usos": int(match[2]),
            "descanso": match[3],
            "custo": {"acao bonus": "bonus", "acao": "acao"}.get(cost[1], "") if cost else "",
            "cura": heal[1].replace(" ", "") if heal else "",
            "aliado": bool(re.search(r"\b(criatura|aliado|alguem)\b", text)),
        }
    return found


def info(who: Profile, key: str) -> dict[str, Any]:
    return RESOURCES.get(key) or who.extras[key]


def uses(who: Profile, key: str) -> int:
    if key == "pocao_de_cura":
        return who.potions
    return who.extras[key]["usos"] if key in who.extras else 1


def proficiency_for(level: int) -> int:
    return 2 + (max(1, level) - 1) // 4


def profile(sheet: dict, dnd: dict) -> Profile:
    attributes = {plain(str(k)): v for k, v in (sheet.get("attributes") or {}).items()}
    combat = {plain(str(k)): v for k, v in (sheet.get("combat") or {}).items()}
    abilities = plain(" ".join(map(str, sheet.get("abilities") or [])))
    inventory = [plain(str(item)) for item in sheet.get("inventory") or []]
    keys = {plain(str(k)): v for k, v in sheet.items()}
    level = leading_int(keys.get("level") or keys.get("nivel"), 1)
    hit_points = next(
        (v for k, v in combat.items() if k in ("pv", "hp") or re.match(r"pontos.de.vida", k)), None
    )
    detected = []
    if "segundo folego" in abilities or "retomar folego" in abilities:
        detected.append("retomar_folego")
    if "surto de acao" in abilities:
        detected.append("surto_de_acao")
    potions = 0
    for item in inventory:
        if "pocao de cura" in item:
            count = re.search(r"\((\d+)\)", item)
            potions += int(count.group(1)) if count else 1
    if potions:
        detected.append("pocao_de_cura")
    resistances = dnd.get("resistencias")
    if resistances is None:
        resistances = ["veneno"] if "resistencia ana" in abilities else []
    extras = sheet_resources(sheet.get("abilities") or [])
    return Profile(
        extras=extras,
        level=level,
        max_hp=leading_int(hit_points, 1),
        proficiency=leading_int(dnd.get("bonus_proficiencia"), proficiency_for(level)),
        attacks_per_action=leading_int(
            dnd.get("ataques_por_acao"), 2 if "ataque extra" in abilities else 1
        ),
        resources=tuple(dict.fromkeys([*(dnd.get("recursos") or detected), *extras])),
        resistances=tuple(plain(r) for r in resistances),
        hit_die=leading_int(dnd.get("dado_de_vida"), 8),
        constitution=(leading_int(attributes.get("constituicao"), 10) - 10) // 2,
        potions=potions,
    )


@dataclass
class State:
    hp: int = 0
    temp_hp: int = 0
    conditions: list[str] = field(default_factory=list)
    death_successes: int = 0
    death_failures: int = 0
    stable: bool = False
    dead: bool = False
    used: dict[str, int] = field(default_factory=dict)  # recurso -> vezes usado
    hit_dice_used: int = 0
    in_combat: bool = False
    action: int = 1
    bonus: bool = True
    reaction: bool = True
    attacks_left: int = 0
    granted: int = 0  # ataques a mais autorizados pelo mestre neste turno
    house_actions: int = 0  # regra da mesa: acoes por turno (vale ate restaurar a ficha)

    @classmethod
    def new(cls, who: Profile) -> State:
        return cls(hp=who.max_hp)

    @classmethod
    def load(cls, data: dict, who: Profile) -> State:
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        state = cls(**known) if known else cls.new(who)
        state.hp = min(state.hp, who.max_hp)
        return state

    def dump(self) -> dict:
        return asdict(self)


def can_act(state: State) -> str:
    """Motivo pelo qual nao pode agir, ou vazio."""
    if state.dead:
        return "estou morto"
    if state.hp <= 0:
        return "estou inconsciente"
    for name in state.conditions:
        if CONDITIONS.get(name, {}).get("sem_acoes"):
            return f"estou {name}"
    return ""


def start_turn(state: State, who: Profile) -> None:
    state.in_combat, state.bonus, state.reaction = True, True, True
    state.action = max(1, state.house_actions)
    state.attacks_left = state.granted = 0


def end_combat(state: State) -> None:
    state.granted = state.attacks_left = 0
    state.in_combat, state.bonus, state.reaction = False, True, True
    state.action = max(1, state.house_actions)


def attacks_available(state: State, who: Profile) -> int:
    return state.attacks_left + state.action * who.attacks_per_action + state.granted


def spend_attack(state: State, who: Profile) -> None:
    """Uma Acao de Atacar vale `attacks_per_action` ataques; fora de combate nao ha limite.
    O que o mestre autorizou passa por cima das regras (menos da morte)."""
    reason = can_act(state)
    if not reason and not state.in_combat:
        return
    if not reason and (state.attacks_left or state.action):
        if state.attacks_left == 0:
            state.action -= 1
            state.attacks_left = who.attacks_per_action
        state.attacks_left -= 1
        return
    if state.granted and not state.dead:
        state.granted -= 1
        return
    if reason:
        raise RuleError(f"Não posso atacar: {reason}.")
    raise RuleError("Já usei meus ataques neste turno; só se o mestre deixar.")


def use_resource(state: State, who: Profile, key: str) -> str:
    """Consome o recurso e devolve a rolagem de cura, se houver (ex.: "1d10+5")."""
    if key not in who.resources or (key not in RESOURCES and key not in who.extras):
        raise RuleError("Não tenho esse recurso.")
    data = info(who, key)
    if reason := can_act(state):
        raise RuleError(f"Não posso usar {data['nome']}: {reason}.")
    if state.used.get(key, 0) >= uses(who, key):
        again = "" if key == "pocao_de_cura" else " Preciso de um descanso."
        raise RuleError(f"Não tenho mais {data['nome']}.{again}")
    if state.in_combat and data["custo"] == "bonus":
        if not state.bonus:
            raise RuleError("Já usei minha ação bônus neste turno.")
        state.bonus = False
    if state.in_combat and data["custo"] == "acao":
        if state.action:
            state.action -= 1
        elif state.granted:  # o mestre deixou
            state.granted -= 1
        else:
            raise RuleError("Já usei minha ação neste turno; só se o mestre deixar.")
    state.used[key] = state.used.get(key, 0) + 1
    if key == "surto_de_acao":
        state.action += 1
        return ""
    if key in who.extras:
        return who.extras[key]["cura"]
    return f"1d10+{who.level}" if key == "retomar_folego" else "2d4+2"


def damage(state: State, who: Profile, amount: int, kind: str = "", critical: bool = False) -> str:
    if state.dead or amount <= 0:
        return ""
    if kind and plain(kind) in who.resistances:
        amount //= 2
    absorbed = min(state.temp_hp, amount)
    state.temp_hp -= absorbed
    amount -= absorbed
    if state.hp <= 0:  # dano caido conta como falha contra a morte
        if amount:
            state.stable = False
            state.death_failures += 2 if critical else 1
            if amount >= who.max_hp:
                state.death_failures = 3
            state.dead = state.death_failures >= 3
        return "Morri." if state.dead else "Sofri dano caído: falha contra a morte."
    overflow = amount - state.hp
    state.hp = max(0, state.hp - amount)
    if state.hp > 0:
        return f"Tomei {amount + absorbed} de dano. Estou com {state.hp} de vida."
    if overflow >= who.max_hp:
        state.dead = True
        return "Dano maciço. Morri."
    state.conditions = sorted({*state.conditions, "inconsciente", "caído"})
    state.death_successes = state.death_failures = 0
    state.stable = False
    return "Caí inconsciente."


def heal(state: State, who: Profile, amount: int) -> str:
    if state.dead or amount <= 0:
        return ""
    woke = state.hp <= 0
    state.hp = min(who.max_hp, state.hp + amount)
    if woke:  # continua caido ate se levantar, mas acorda
        state.conditions = [c for c in state.conditions if c != "inconsciente"]
        state.death_successes = state.death_failures = 0
        state.stable = False
    return f"Recuperei vida. Estou com {state.hp}."


def death_save(state: State, who: Profile, die: int) -> str:
    if state.hp > 0 or state.dead or state.stable:
        raise RuleError("Não preciso fazer salvaguarda contra a morte.")
    if die == 20:
        heal(state, who, 1)
        return "Vinte natural: volto com 1 ponto de vida."
    if die >= 10:
        state.death_successes += 1
    else:
        state.death_failures += 2 if die == 1 else 1
    if state.death_failures >= 3:
        state.dead = True
        return "Três falhas. Morri."
    if state.death_successes >= 3:
        state.stable = True
        return "Três sucessos: estou estável."
    return f"Sucessos {state.death_successes}, falhas {state.death_failures}."


def set_condition(state: State, name: str, active: bool) -> None:
    if name not in CONDITIONS:
        raise RuleError(f"Condição desconhecida: {name}.")
    current = set(state.conditions)
    current.add(name) if active else current.discard(name)
    state.conditions = sorted(current)


def rest(state: State, who: Profile, kind: str) -> str:
    if state.dead:
        raise RuleError("Um personagem morto não descansa.")
    end_combat(state)
    for key in list(state.used):
        recharge = (RESOURCES.get(key) or who.extras.get(key, {})).get("descanso")
        if recharge == "curto" or (kind == "longo" and recharge):
            del state.used[key]
    if kind == "curto":
        return "Descanso curto feito."
    if state.hp <= 0:
        raise RuleError("Preciso de ao menos 1 ponto de vida para um descanso longo.")
    state.hp, state.temp_hp = who.max_hp, 0
    state.hit_dice_used = max(0, state.hit_dice_used - max(1, who.level // 2))
    state.death_successes = state.death_failures = 0
    state.conditions = [c for c in state.conditions if c not in ("inconsciente", "caído")]
    return "Descanso longo feito."


def spend_hit_die(state: State, who: Profile) -> str:
    if state.hit_dice_used >= who.level:
        raise RuleError("Não tenho mais dados de vida.")
    if state.hp <= 0 or state.dead:
        raise RuleError("Não posso gastar dado de vida agora.")
    state.hit_dice_used += 1
    bonus = who.constitution
    return f"1d{who.hit_die}{bonus:+d}" if bonus else f"1d{who.hit_die}"


def roll_mode(state: State, group: str, ability: str, asked: str) -> tuple[str, list[str], bool]:
    """(vantagem/desvantagem/"", motivos, falha automatica). Vantagem e desvantagem se anulam."""
    kind = {"ataque": "ataque", "pericia": "teste", "teste": "teste"}.get(group, "")
    if group == "outro" and ability == "destreza":  # iniciativa e um teste de Destreza
        kind = "teste"
    if group == "salvaguarda":
        kind = f"salvaguarda {ability}"
    modes = set(filter(None, asked.split("+")))
    reasons: list[str] = []
    for name in state.conditions:
        effect = CONDITIONS.get(name, {})
        if group == "salvaguarda" and ability in effect.get("falha", ()):
            return "", [name], True
        if kind and (mode := effect.get(kind)):
            modes.add(mode)
            reasons.append(name)
    if len(modes) != 1:
        return "", [] if not modes else reasons, False
    return modes.pop(), reasons, False


def summary(state: State, who: Profile) -> str:
    """Estado atual, para o modelo saber o que pode fazer."""
    lines = [
        f"Pontos de vida: {state.hp} de {who.max_hp}"
        + (f" (+{state.temp_hp} temporários)" if state.temp_hp else "")
    ]
    if state.dead:
        lines.append("Você está MORTO.")
    elif state.hp <= 0:
        lines.append("Você está inconsciente a 0 de vida: não fala nem age.")
    if state.conditions:
        lines.append("Condições: " + ", ".join(state.conditions))
    for key in who.resources:
        if key not in RESOURCES and key not in who.extras:
            continue
        total = uses(who, key)
        left = total - state.used.get(key, 0)
        status = f"{left} de {total}" if total > 1 else "disponível"
        lines.append(f"{info(who, key)['nome']}: {status if left > 0 else 'esgotado'}")
    if state.granted:
        lines.append(
            f"O mestre autorizou {state.granted} ataque a mais agora: faça, sem pedir confirmação."
        )
    if state.in_combat:
        attacks = attacks_available(state, who)
        lines.append(
            f"Em combate, neste turno: ações {state.action}, ação bônus {'sim' if state.bonus else 'não'}, "
            f"reação {'sim' if state.reaction else 'não'}, ataques restantes {attacks}"
        )
    return "\n".join(lines)


# --- eventos ditos na mesa (deterministico, sem LLM; a pessoa confirma na tela) -------------------
_NUMBERS = {
    word: value
    for value, word in enumerate(
        "zero um dois tres quatro cinco seis sete oito nove dez onze doze treze catorze quinze "
        "dezesseis dezessete dezoito dezenove vinte".split()
    )
} | {"uma": 1, "duas": 2, "quatorze": 14, "trinta": 30, "quarenta": 40}
_AMOUNT = r"(\d{1,3}|" + "|".join(sorted(_NUMBERS, key=len, reverse=True)) + r")"
_CONDITION_WORDS = {plain(name): name for name in CONDITIONS} | {
    "envenenada": "envenenado", "amedrontada": "amedrontado", "caida": "caído", "cega": "cego",
    "paralisada": "paralisado", "atordoada": "atordoado",
}  # fmt: skip


def parse_event(text: str, names: list[str]) -> dict[str, Any] | None:
    """Dano, cura, condicao ou descanso dirigidos ao personagem pelo nome."""
    spoken = plain(text)
    if match := re.search(r"\bdescanso (curto|longo)\b", spoken):
        return {"action": "rest", "name": match[1]}
    name = "|".join(re.escape(plain(n)) for n in names)
    if not re.search(rf"\b({name})\b", spoken):
        return None
    if match := re.search(
        rf"\b(toma|sofre|leva|recebe|tomou|sofreu|levou)\b\D{{0,20}}?\b{_AMOUNT}\b(?: pontos?)?(?: de)? dano(?: de (\w+))?",
        spoken,
    ):
        value = _NUMBERS.get(match[2], 0) or leading_int(match[2], 0)
        return {"action": "damage", "value": value, "name": match[3] or ""} if value else None
    if match := re.search(
        rf"\b(recupera|recuperou|cura|curou|ganha)\b\D{{0,20}}?\b{_AMOUNT}\b(?: pontos?)? (?:de )?(?:vida)",
        spoken,
    ):
        value = _NUMBERS.get(match[2], 0) or leading_int(match[2], 0)
        return {"action": "heal", "value": value} if value else None
    words = "|".join(_CONDITION_WORDS)
    if match := re.search(
        rf"\b(nao esta mais|deixa de estar|ja nao esta|esta|ficou|fica) ({words})\b", spoken
    ):
        ended = match[1] in ("nao esta mais", "deixa de estar", "ja nao esta")
        return {
            "action": "condition",
            "name": _CONDITION_WORDS[match[2]],
            "value": 0 if ended else 1,
        }
    return None


# --- o que o mestre autoriza, mesmo contra as regras ----------------------------------------------
_EXTRA = (
    r"\bpode (?:atacar|dar|fazer|tentar|tacar|jogar|mandar|agir|rolar) "
    r"(?:mais (?:um|uma)\b|de novo\b|outra vez\b|novamente\b)",
    r"\bpode mais (?:um|uma)\b",
    r"\bmais um ataque\b|\bmais uma acao\b(?! bonus)",
    r"\b(?:tem|ganha|ganhou|vale|com) (?:direito a )?(?:mais )?(?:um |uma )?"
    r"(?:ataque|acao) (?:extra|adicional|a mais)\b",
)
_ALLOW = (  # so faz diferenca se o personagem estiver travado
    r"\bpode atacar\b",
    r"\b(?:ta|esta|foi) (?:autorizad|liberad|permitid)[oa]\b",
    r"\b(?:o mestre|eu|a gente) (?:autorizou|autorizo|deixou|deixo|liberou|libero|permitiu|permito)\b",
)
_PER_TURN = (
    r"\b(?:tem|ganha|vai ter) (duas|dois|2|tres|3) (?:acoes|ataques) (?:no|por) (?:seu )?turno\b"
)


def parse_permission(text: str, names: list[str], others: list[str]) -> dict[str, Any] | None:
    """Autorizacao dita na mesa. Se citar so outra pessoa do grupo, nao e com o personagem."""
    spoken = plain(text)

    def mentions(who: list[str]) -> bool:
        return any(re.search(rf"\b{re.escape(plain(n))}\b", spoken) for n in who if n)

    if not mentions(names) and mentions(others):
        return None
    found: dict[str, Any] = {}
    for sentence in re.findall(r"[^.!?;]+[.!?;]?", text):
        clause = " ".join(re.findall(r"\w+", plain(sentence)))
        refused = re.search(r"\bnao (?:pode|vai|tem|ta|esta|autoriz|deix|liber|permit)", clause)
        if sentence.endswith("?") or refused or re.match(r"(se|sera que)\b", clause):
            continue
        if match := re.search(_PER_TURN, clause):
            found["per_turn"] = 3 if match[1] in ("tres", "3") else 2
        if re.search(r"\b(?:mais uma acao bonus|acao bonus (?:extra|a mais|de novo))\b", clause):
            found["bonus"] = True
        if any(re.search(p, clause) for p in _EXTRA):
            found["attack"] = "extra"
        elif any(re.search(p, clause) for p in _ALLOW):
            found.setdefault("attack", "allow")
    return found or None


def grant(state: State, who: Profile, permission: dict[str, Any]) -> str:
    """Aplica a autorizacao. Devolve o que mudou (vazio se nada precisava mudar)."""
    changes = []
    if (number := permission.get("per_turn")) and number != state.house_actions:
        used = max(1, state.house_actions) - state.action  # o que ja foi gasto neste turno
        state.house_actions = number
        state.action = max(0, number - max(0, used))
        changes.append(f"{number} ações por turno")
    if state.in_combat:
        blocked = bool(can_act(state)) or not (state.attacks_left or state.action)
        wanted = permission.get("attack") == "extra" and "per_turn" not in permission
        wanted = wanted or (blocked and (permission.get("attack") or permission.get("per_turn")))
        if wanted and not state.granted:  # repetir a frase nao acumula
            state.granted = 1
            changes.append("mais um ataque")
        if permission.get("bonus") and not state.bonus:
            state.bonus = True
            changes.append("mais uma ação bônus")
    return "O mestre liberou: " + " e ".join(changes) + "." if changes else ""


def announces_turn(text: str, names: list[str] | None = None) -> bool:
    """O mestre passando o turno ("e a sua vez", "vez do Thorin", "e voce agora")."""
    who = "|".join(re.escape(plain(n)) for n in names or [] if n)
    cue = r"sua vez|seu turno|vez d[oea]|turno d[oea]|agora e o|e voce agora|agora e voce"
    if who:
        cue += rf"|agora e a (?:{who})"
    for sentence in re.findall(
        r"[^.!?;]+[.!?;]?", text
    ):  # "depois e ele" nao anula a frase ao lado
        spoken = plain(sentence)
        if re.search(r"\b(depois|proxima|quando|foi|era|se|antes)\b", spoken):
            continue
        if re.search(rf"\b(?:{cue})\b", spoken):
            return True
    return False


def parse_check(text: str, names: list[str], others: list[str]) -> dict[str, Any] | None:
    """Teste ou salvaguarda que o mestre pede: vira um botao para o personagem rolar."""
    spoken = plain(text)

    def mentions(who: list[str]) -> bool:
        return any(re.search(rf"\b{re.escape(plain(n))}\b", spoken) for n in who if n)

    named = mentions(names)
    if not named and mentions(others):
        return None
    keys = {plain(a): a for a in ABILITIES} | {plain(k): k for k in SKILLS}
    words = "|".join(sorted(keys, key=len, reverse=True))
    found = None
    for sentence in re.findall(r"[^.!?;]+[.!?;]?", spoken):
        match = re.search(
            rf"\b(teste|salvaguarda|resistencia)\b(?: de resistencia)? (?:de |da )?({words})\b",
            sentence,
        )
        if not match or re.search(r"\b(eu|vou|fiz|fez|passei|passou|falhei|falhou)\b", sentence):
            continue
        asked = re.search(
            r"\b(voce|voces|todos|todo mundo|galera|rola|role|rolem|faca|facam)\b", sentence
        )
        if named or asked:
            found = match
    if found is None:
        return None
    ability = keys[found[2]]
    # "teste de Constituição" na mesa e, na pratica, sempre uma salvaguarda (sopro, veneno)
    resisting = (
        ability == "constituição"
        or found[1] != "teste"
        or re.search(r"\b(para nao|pra nao|contra|evitar|resistir|dano|veneno)\b", spoken)
    )
    if ability in ABILITIES:
        label = f"{'Salvaguarda' if resisting else 'Teste'} de {ability.capitalize()}"
    else:
        label = ability.capitalize()
    difficulty = re.search(r"\b(?:nivel|cd|dificuldade|tirar) (\d{1,2})\b", spoken)
    return {"action": "roll", "name": label, "value": int(difficulty[1]) if difficulty else 0}


def describe_event(event: dict[str, Any]) -> str:
    action, value, name = event["action"], event.get("value", 0), event.get("name", "")
    if action == "roll":
        return f"Rolar {name}" + (f" (CD {value})" if value else "")
    if action == "damage":
        return f"Sofrer {value} de dano" + (f" de {name}" if name else "")
    if action == "heal":
        return f"Recuperar {value} de vida"
    if action == "condition":
        return f"{'Ficar' if value else 'Deixar de estar'} {name}"
    return f"Descanso {name}"
