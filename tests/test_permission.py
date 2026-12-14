import pytest

from party_member import rules

NAMES, OTHERS = ["Mira"], ["Borivik", "Token"]


def parse(text):
    return rules.parse_permission(text, NAMES, OTHERS)


@pytest.mark.parametrize(
    "text",
    [  # frases ditas na mesa em que o app travou
        "Segundo ataque, pode dar mais um. Pode dar mais um ataque, Mira.",
        "Pode atacar mais um. Mira, pode atacar mais um. A gente deixou.",
        "Pode atacar mais um, tem uma ação extra",
    ],
)
def test_extra_attacks_said_at_the_table(text):
    assert parse(text)["attack"] == "extra"


def test_table_rule_and_authorization():
    text = (
        "Pode atacar. Está autorizado. O mestre autorizou. A regra da mesa é que a mira tem duas "
        "ações no turno dela. Então você pode atacar de novo."
    )
    assert parse(text) == {"attack": "extra", "per_turn": 2}
    assert parse("Tá autorizado, Mira.") == {"attack": "allow"}
    assert parse("Borivik e Mira, mais uma ação bônus.") == {"bonus": True}


@pytest.mark.parametrize(
    "text",
    [
        "Mira, você não pode atacar de novo.",
        "Posso atacar mais um?",
        "Borivik, pode atacar mais um.",
        "Se acertar, pode atacar de novo.",
        "Se a mulher não é uma ação extra do nível 5, é só copa-corta.",
        "Eu tenho ataque extra.",
        "Vamos continuar fazendo os testes.",
    ],
)
def test_other_talk_releases_nothing(text):
    assert parse(text) is None


WHO = rules.Profile(6, 45, 3, 1, (), (), 8, 2, 0)


def test_the_master_overrides_the_turn_limit():
    state = rules.State.new(WHO)
    rules.start_turn(state, WHO)
    rules.spend_attack(state, WHO)
    with pytest.raises(rules.RuleError, match="mestre deixar"):
        rules.spend_attack(state, WHO)

    assert rules.grant(state, WHO, {"attack": "extra"}) == "O mestre liberou: mais um ataque."
    assert rules.grant(state, WHO, {"attack": "extra"}) == ""  # repetido nao acumula
    rules.spend_attack(state, WHO)
    with pytest.raises(rules.RuleError):
        rules.spend_attack(state, WHO)

    rules.grant(state, WHO, {"per_turn": 2, "attack": "extra"})
    rules.start_turn(state, WHO)  # a regra da mesa continua; o extra do turno, nao
    assert (state.granted, state.action, rules.attacks_available(state, WHO)) == (0, 2, 2)


def test_permission_also_beats_a_condition_but_not_death():
    state = rules.State.new(WHO)
    state.conditions = ["atordoado"]
    rules.grant(state, WHO, {"attack": "allow"})  # fora de combate nao ha o que liberar
    assert state.granted == 0
    rules.start_turn(state, WHO)
    rules.grant(state, WHO, {"attack": "allow"})
    rules.spend_attack(state, WHO)
    state.granted, state.dead = 1, True
    with pytest.raises(rules.RuleError):
        rules.spend_attack(state, WHO)


async def test_hearing_the_master_releases_the_attack_without_llm(manager, provider):
    await manager.play("turn")
    await manager.roll_dice("Ataque com Machado de batalha")
    await manager.roll_dice("Ataque com Machado de batalha")  # Thorin tem dois
    with pytest.raises(ValueError):
        await manager.roll_dice("Ataque com Machado de batalha")
    await manager.hear("Pode atacar mais um, a gente deixou.")
    await manager.roll_dice("Ataque com Machado de batalha")
    await manager.wait_idle()
    assert provider.calls == []


def test_two_actions_a_turn_allow_an_attack_and_a_heal():
    hands = {"nome": "Mãos", "usos": 3, "descanso": "longo", "custo": "acao", "cura": "1d8+2"}
    who = rules.Profile(6, 45, 3, 1, ("maos",), (), 8, 2, 0, {"maos": hands})
    state = rules.State.new(who)
    rules.grant(state, who, {"per_turn": 2})
    rules.start_turn(state, who)
    rules.spend_attack(state, who)
    assert rules.use_resource(state, who, "maos") == "1d8+2"
    with pytest.raises(rules.RuleError, match="mestre deixar"):
        rules.use_resource(state, who, "maos")
    rules.grant(state, who, {"attack": "extra"})
    assert rules.use_resource(state, who, "maos") == "1d8+2"
