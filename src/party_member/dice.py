"""Dados do personagem pelas regras da 5a edicao (SRD 5.1): o app rola, o modelo so pede.

Os numeros vem da ficha; o LLM nunca inventa resultado, e quem decide se deu certo e o mestre.
Rolagem feita com a biblioteca `d20`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import d20
from rapidfuzz import fuzz, process

from .activation import plain

ABILITIES = ("força", "destreza", "constituição", "inteligência", "sabedoria", "carisma")
SKILLS = {
    "acrobacia": "destreza", "adestrar animais": "sabedoria", "arcanismo": "inteligência",
    "atletismo": "força", "atuação": "carisma", "enganação": "carisma",
    "furtividade": "destreza", "história": "inteligência", "intimidação": "carisma",
    "intuição": "sabedoria", "investigação": "inteligência", "medicina": "sabedoria",
    "natureza": "inteligência", "percepção": "sabedoria", "persuasão": "carisma",
    "prestidigitação": "destreza", "religião": "inteligência", "sobrevivência": "sabedoria",
}  # fmt: skip
MAX_ROLLS = 4
_MARKER = re.compile(r"\[{1,2}\s*rolar\s*:?\s*([^\]]*?)\s*\]{1,2}", re.IGNORECASE)


@dataclass(frozen=True)
class Option:
    label: str
    group: str  # pericia | salvaguarda | teste | ataque | dano | outro
    modifier: int
    damage: str = ""  # dados de dano, ex.: 1d8
    weapon: str = ""
    parts: tuple[tuple[str, int], ...] = ()  # de onde vem o modificador: (nome, valor)
    ability: str = ""  # atributo usado (para os efeitos de condicoes)


@dataclass(frozen=True)
class Outcome:
    label: str
    group: str
    total: int
    detail: str
    natural: str = ""  # "20" ou "1" no d20
    dice: tuple[tuple[int, int, bool], ...] = ()  # (lados, valor, valeu)
    parts: tuple[tuple[str, int], ...] = ()

    def spoken(self) -> str:
        """Resultado e de onde ele saiu; nunca o que acontece na cena."""
        opening = {"20": "Vinte natural! ", "1": "Um natural... "}.get(self.natural, "")
        if self.group == "ataque" and self.natural:  # no ataque, 20 sempre acerta e 1 sempre erra
            opening = {"20": "Vinte natural, acerto crítico! ", "1": "Um natural, errei. "}[
                self.natural
            ]
        suffix = " para acertar" if self.group == "ataque" else ""
        text = f"{opening}{self.label}: {self.total}{suffix}."
        kept = [(sides, value) for sides, value, used in self.dice if used]
        if not kept:
            return text
        if len(kept) < len(self.dice):  # vantagem ou desvantagem
            values = _join([str(value) for _, value, _ in self.dice])
            rolled = f"Rolei dois d{kept[0][0]}, {values}, e fiquei com o {kept[0][1]}"
        else:
            values = _join([str(value) for _, value in kept])
            many = f"{len(kept)}d{kept[0][0]}" if len(kept) > 1 else f"d{kept[0][0]}"
            rolled = f"Tirei {values} no {many}"
        for name, value in self.parts:
            if value:
                rolled += f", {'mais' if value > 0 else 'menos'} {abs(value)} de {name}"
        return f"{text} {rolled}."


def _join(items: list[str]) -> str:
    return " e ".join([", ".join(items[:-1]), items[-1]] if len(items) > 2 else items)


def modifier(score: int) -> int:
    return (score - 10) // 2


def leading_int(value, default: int) -> int:
    """Fichas escrevem "10 (+0)", "45 (6d8 + 12)" ou "+3": vale o primeiro numero."""
    match = re.match(r"\s*([+-]?\d+)", str(value))
    return int(match[1]) if match else default


def _names(values) -> set[str]:
    return {plain(str(v)) for v in values or []}


def build_options(sheet: dict, dnd: dict) -> dict[str, Option]:
    """Tudo o que o personagem pode rolar. Vazio se a ficha nao tiver o bloco `dnd5e`."""
    if not dnd:
        return {}
    attributes = {plain(str(k)): v for k, v in (sheet.get("attributes") or {}).items()}
    mods = {}
    for ability in ABILITIES:
        score = leading_int(attributes.get(plain(ability)), 10)
        mods[ability] = modifier(score)
    bonus = int(dnd.get("bonus_proficiencia", 2))
    saves, skills, expert = (
        _names(dnd.get(k)) for k in ("salvaguardas", "pericias", "especializacao")
    )

    def make(label: str, group: str, ability: str, prof: int = 0, extra: int = 0, **more):
        parts = tuple(
            (name, value)
            for name, value in (
                (ability.capitalize(), mods[ability]),
                ("especialização" if prof > bonus else "proficiência", prof),
                ("bônus da arma", extra),
            )
            if value
        )
        return Option(
            label, group, mods[ability] + prof + extra, parts=parts, ability=ability, **more
        )

    options = [make("Iniciativa", "outro", "destreza")]
    for skill, ability in SKILLS.items():
        times = 2 if plain(skill) in expert else int(plain(skill) in skills)
        options.append(make(skill.capitalize(), "pericia", ability, bonus * times))
    for ability in ABILITIES:
        options.append(make(f"Teste de {ability.capitalize()}", "teste", ability))
        save = bonus * int(plain(ability) in saves)
        options.append(make(f"Salvaguarda de {ability.capitalize()}", "salvaguarda", ability, save))
    for attack in dnd.get("ataques") or []:
        name = str(attack.get("nome", "")).strip()
        ability = next(
            (a for a in ABILITIES if plain(a) == plain(str(attack.get("atributo", "força")))),
            "força",
        )
        extra = int(attack.get("bonus", 0))
        if name:
            options.append(make(f"Ataque com {name}", "ataque", ability, bonus, extra, weapon=name))
            hit = re.search(r"\d+d\d+", str(attack.get("dano", "")))  # sem "perfurante" etc.
            if hit:
                options.append(
                    make(
                        f"Dano de {name}",
                        "dano",
                        ability,
                        0,
                        extra,
                        damage=hit[0],
                        weapon=name,
                    )
                )
    options.append(Option("Salvaguarda contra a morte", "outro", 0))
    return {plain(o.label): o for o in options}


def find(name: str, options: dict[str, Option]) -> Option | None:
    wanted = re.sub(r"^(teste de |pericia de |rolar )", "", plain(name).strip())
    for key in (wanted, plain(name).strip(), f"teste de {wanted}"):
        if key in options:
            return options[key]
    match = process.extractOne(wanted, list(options), scorer=fuzz.WRatio, score_cutoff=88)
    return options[match[0]] if match else None


def tidy(speech: str) -> str:
    """Conserta a pontuacao que sobra quando um marcador e tirado do meio da frase."""
    speech = re.sub(r"[ \t]{2,}", " ", speech)
    speech = re.sub(r"\s+([,.!?;:])", r"\1", speech)
    speech = re.sub(r"[,;:]+(?=[.!?])", "", speech)
    return speech.strip(" ,;:")


_ASKING = re.compile(
    r"\b(teste|salvaguarda|resistencia|rola|role|rolar|rolem|roda|rode|rodar|joga o|jogue|faca|faz um)\b"
)
_ATTACK_ORDER = re.compile(r"\b(ataca|ataque|atacar|atira|atire|atirar|dispara|dispare)\b")
_DECLARED = re.compile(
    r"\b(?:vou|quero|vou tentar) (?:\w+ )?(?:atacar|atirar|disparar|golpear)\b|"
    r"\b(?:ataco|atiro|disparo)\b|\bvou de (?:besta|rapieira|faca|machad\w+|arco|espada)\b"
)
# "vou atacar, mas antes..." ou "se ele vier" ainda nao e a acao
_HOLDING = re.compile(
    r"\b(nao|se|antes|assim que|depois|quando|espera|peraí|perai|confirmar|talvez)\b"
)


def declared(speech: str) -> bool:
    """O personagem disse que vai atacar agora."""
    return any(
        _DECLARED.search(clause) and not _HOLDING.search(clause)
        for clause in re.split(r"[.!?;]+", plain(speech))
    )


def declared_use(speech: str, names: list[str]) -> str:
    """Nome do recurso que o personagem disse que vai usar agora, se houver."""
    for clause in re.split(r"[.!?;]+", plain(speech)):
        if _HOLDING.search(clause) or not re.search(r"\b(vou|quero|uso|usar|usando)\b", clause):
            continue
        for name in names:
            if plain(name) in clause:
                return name
        if re.search(r"\b(vou|quero) (?:te |lhe )?(curar|cura)\b", clause) and len(names) == 1:
            return names[0]
    return ""


def weapon_attack(options: dict[str, Option], *texts: str) -> Option | None:
    """Ataque com a arma citada no texto; sem citar, a primeira da ficha."""
    attacks = [o for o in options.values() if o.group == "ataque"]
    for text in map(plain, texts):
        for option in attacks:
            if plain(option.weapon).split()[0] in text:
                return option
    return attacks[0] if attacks else None


def _found(option: Option | None, mode: str) -> tuple[Option, str] | None:
    return (option, mode) if option else None


def requested(text: str, options: dict[str, Option]) -> tuple[Option, str] | None:
    """Rolagem pedida com todas as letras pela mesa: o app rola mesmo que o modelo esqueca."""
    spoken = plain(text)
    if not options or not _ASKING.search(spoken):
        return None
    mode = "+".join(
        sorted(
            {"desvantagem" if d else "vantagem" for d in re.findall(r"\b(des)?vantagem\b", spoken)}
        )
    )
    if _ATTACK_ORDER.search(spoken) and re.search(r"\b(rola|role|roda|rode|jog\w+)\b", spoken):
        return _found(weapon_attack(options, spoken), mode)
    if re.search(r"\biniciativa\b", spoken):
        return _found(options.get("iniciativa"), mode)
    if re.search(r"\bcontra a morte\b", spoken):
        return _found(options.get("salvaguarda contra a morte"), mode)
    if re.search(r"\bdano\b", spoken):  # so quando ha uma unica arma nao ha duvida
        damages = [o for o in options.values() if o.group == "dano"]
        named = [o for o in damages if plain(o.weapon) in spoken]
        chosen = named or (damages if len(damages) == 1 else [])
        return (chosen[0], "") if chosen else None
    save = re.search(r"\b(salvaguarda|teste de resistencia)\b", spoken)
    for ability in ABILITIES:
        if save and re.search(rf"\b{plain(ability)}\b", spoken):
            return _found(options.get(f"salvaguarda de {plain(ability)}"), mode)
    for skill in SKILLS:
        if re.search(rf"\b{plain(skill)}\b", spoken):
            return _found(options.get(plain(skill)), mode)
    for ability in ABILITIES:
        if re.search(rf"\bteste de {plain(ability)}\b", spoken):
            return _found(options.get(f"teste de {plain(ability)}"), mode)
    return None


def extract(text: str, options: dict[str, Option]) -> tuple[str, list[tuple[Option, str]]]:
    """Separa a fala dos marcadores `[[rolar: nome, vantagem]]`."""
    requests: list[tuple[Option, str]] = []
    for body in _MARKER.findall(text):
        name, _, rest = body.partition(",")
        flags = plain(f"{name} {rest}")
        # os dois ao mesmo tempo se anulam: quem decide e rules.roll_mode
        found = re.findall(r"\b(des)?vantagem\b", flags)
        mode = "+".join(sorted({"desvantagem" if d else "vantagem" for d in found}))
        option = find(re.sub(r"\s*(com )?(des)?vantagem\s*", " ", name).strip(), options)
        if option and len(requests) < MAX_ROLLS:
            requests.append((option, mode))
    speech = tidy(_MARKER.sub("", text))
    return speech, requests


def _readable(result: str) -> str:
    """A biblioteca devolve markdown (`**20**`, `~~2~~`); a tela mostra texto simples."""
    result = re.sub(r"~~\**(\d+)\**~~", r"\1 descartado", result)
    return result.replace("**", "").replace("`", "")


def _rolled_dice(node) -> list[tuple[int, int, bool]]:
    """Percorre a arvore da biblioteca e lista cada dado: (lados, valor, se contou)."""
    if isinstance(node, d20.Dice):
        return [(int(node.size), int(die.number), bool(die.kept)) for die in node.values]
    return [die for child in node.children for die in _rolled_dice(child)]


def roll(option: Option, mode: str = "", critical: bool = False) -> Outcome:
    if option.group == "dano":
        dice = option.damage
        if critical:  # acerto critico: dobra os dados, nao o modificador
            dice = re.sub(r"(\d+)d(\d+)", lambda m: f"{int(m[1]) * 2}d{m[2]}", dice)
        result = d20.roll(f"{dice}+{option.modifier}" if option.modifier else dice)
        label = f"{option.label} (crítico)" if critical else option.label
        return Outcome(
            label,
            option.group,
            max(0, result.total),
            _readable(result.result),
            dice=tuple(_rolled_dice(result.expr)),
            parts=option.parts,
        )
    die = {"vantagem": "2d20kh1", "desvantagem": "2d20kl1"}.get(mode, "1d20")
    result = d20.roll(f"{die}+{option.modifier}" if option.modifier else die)
    natural = {d20.CritType.CRIT: "20", d20.CritType.FAIL: "1"}.get(result.crit, "")
    label = f"{option.label} com {mode}" if mode else option.label
    return Outcome(
        label,
        option.group,
        result.total,
        _readable(result.result),
        natural,
        tuple(_rolled_dice(result.expr)),
        option.parts,
    )


def healing(label: str, expression: str, source: str) -> Option:
    """Rolagem de cura ("1d10+5"), explicando de onde vem o bonus."""
    match = re.fullmatch(r"(\d+d\d+)([+-]\d+)?", expression)
    assert match, expression
    bonus = int(match[2] or 0)
    parts = ((source, bonus),) if bonus else ()
    return Option(label, "dano", bonus, damage=match[1], parts=parts)


def prompt_section(
    options: dict[str, Option], resources: list[str] | None = None, attacks: int = 1
) -> str:
    if not options:
        return ""
    groups: dict[str, list[str]] = {}
    for option in options.values():
        groups.setdefault(option.group, []).append(option.label)
    valid = "; ".join(label for labels in groups.values() for label in labels)
    extra = f" Você ataca {attacks} vezes por turno: um marcador por ataque." if attacks > 1 else ""
    use = ""
    if resources:
        marks = ", ".join(f"[[usar: {name}]]" for name in resources)
        use = (
            f"\n\nPara usar um recurso (curar, por exemplo), termine a fala com o marcador: {marks}. "
            "O app rola a cura. Não anuncie o que está esgotado."
        )
    return f"""## Seus dados (regras da 5ª edição)
Quando a sua ação exigir um dado, ou quando pedirem que você role, termine a fala com um marcador \
por rolagem, assim: [[rolar: Percepção]]. Acrescente ", vantagem" ou ", desvantagem" se o mestre \
disser. O app rola com os números da sua ficha e anuncia o resultado: você nunca diz um número nem \
se deu certo, apenas o que pretende fazer. Espere o mestre.

No seu turno de combate você tem deslocamento e uma ação (Atacar, Disparada, Desengajar, Esquivar, \
Ajudar, Esconder, Preparar, Procurar ou usar um objeto), além de ação bônus e reação quando uma \
habilidade sua permitir.{extra} Peça o dano somente depois que o mestre disser que o ataque acertou.\
{use}

Se você disser que vai atacar, procurar ou curar, o marcador vai junto na mesma fala. Se estiver \
inconsciente, não fale.

Nomes válidos: {valid}."""
