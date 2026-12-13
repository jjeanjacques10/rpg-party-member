import pytest

from party_member import dice, rules
from party_member.character import load_character


@pytest.fixture
def thorin(env):
    character = load_character(env.characters_dir, "thorin")
    return rules.profile(character.sheet, character.dnd5e)


def test_profile_comes_from_the_sheet(thorin):
    assert (thorin.level, thorin.max_hp, thorin.proficiency, thorin.attacks_per_action) == (
        5,
        45,
        3,
        2,
    )
    assert thorin.resources == ("retomar_folego", "surto_de_acao", "pocao_de_cura")
    assert thorin.hit_die == 10 and thorin.constitution == 3 and thorin.potions == 1
    assert [rules.proficiency_for(n) for n in (1, 4, 5, 9, 13, 17, 20)] == [2, 2, 3, 4, 5, 6, 6]


def test_attacks_per_turn_and_action_surge(thorin):
    state = rules.State.new(thorin)
    for _ in range(5):
        rules.spend_attack(state, thorin)  # fora de combate, sem limite
    rules.start_turn(state, thorin)
    rules.spend_attack(state, thorin)
    rules.spend_attack(state, thorin)
    with pytest.raises(rules.RuleError):
        rules.spend_attack(state, thorin)
    rules.use_resource(state, thorin, "surto_de_acao")
    rules.spend_attack(state, thorin)
    rules.spend_attack(state, thorin)
    with pytest.raises(rules.RuleError, match="descanso"):
        rules.use_resource(state, thorin, "surto_de_acao")


def test_resources_cost_bonus_action_and_recharge_on_rest(thorin):
    state = rules.State.new(thorin)
    state.hp = 10
    rules.start_turn(state, thorin)
    assert rules.use_resource(state, thorin, "retomar_folego") == "1d10+5" and not state.bonus
    assert rules.use_resource(state, thorin, "pocao_de_cura") == "2d4+2" and state.action == 0
    rules.rest(state, thorin, "curto")
    assert "retomar_folego" not in state.used and state.used["pocao_de_cura"] == 1
    rules.rest(state, thorin, "longo")
    assert state.hp == 45 and state.used["pocao_de_cura"] == 1  # pocao gasta nao volta


def test_damage_death_saves_and_healing(thorin):
    state = rules.State.new(thorin)
    state.temp_hp = 5
    rules.damage(state, thorin, 10)
    assert (state.hp, state.temp_hp) == (40, 0)
    rules.damage(state, thorin, 11, "veneno")  # resistencia: metade
    assert state.hp == 35
    assert rules.damage(state, thorin, 50) == "Caí inconsciente."
    assert rules.can_act(state) and "inconsciente" in state.conditions
    with pytest.raises(rules.RuleError):
        rules.spend_attack(state, thorin)
    rules.death_save(state, thorin, 1)
    assert state.death_failures == 2
    rules.death_save(state, thorin, 20)
    assert state.hp == 1 and state.death_failures == 0 and "inconsciente" not in state.conditions
    assert rules.damage(state, thorin, 60) == "Dano maciço. Morri." and state.dead


def test_damage_while_down_counts_as_failures(thorin):
    state = rules.State.new(thorin)
    rules.damage(state, thorin, 45)
    rules.damage(state, thorin, 3, critical=True)
    rules.damage(state, thorin, 1)
    assert state.dead


def test_conditions_change_rolls_and_cancel_each_other(thorin):
    state = rules.State.new(thorin)
    rules.set_condition(state, "envenenado", True)
    assert rules.roll_mode(state, "ataque", "força", "")[0] == "desvantagem"
    assert rules.roll_mode(state, "ataque", "força", "vantagem")[0] == ""
    assert rules.roll_mode(state, "salvaguarda", "constituição", "")[0] == ""
    assert rules.roll_mode(state, "dano", "força", "")[0] == ""
    rules.set_condition(state, "atordoado", True)
    assert rules.roll_mode(state, "salvaguarda", "força", "")[2]  # falha automatica
    with pytest.raises(rules.RuleError):
        rules.set_condition(state, "apaixonado", True)


def test_natural_twenty_and_one_only_decide_attacks(env):
    character = load_character(env.characters_dir, "thorin")
    options = dice.build_options(character.sheet, character.dnd5e)
    for natural, text in (("20", "acerto crítico"), ("1", "errei")):
        attack = dice.Outcome("Ataque", "ataque", 10, "", natural)
        assert text in attack.spoken()
        assert text not in dice.Outcome("Atletismo", "pericia", 10, "", natural).spoken()
    assert (
        dice.extract("[[rolar: Percepção, vantagem e desvantagem]]", options)[1][0][1]
        == "desvantagem+vantagem"
    )


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ("Thorin, você toma 8 de dano.", ("damage", 8)),
        ("O Thorin sofre doze pontos de dano de veneno", ("damage", 12)),
        ("Thorin recupera 5 pontos de vida", ("heal", 5)),
        ("Thorin está envenenado.", ("condition", 1)),
        ("Thorin não está mais caído", ("condition", 0)),
        ("Vocês fazem um descanso curto.", ("rest", 0)),
    ],
)
def test_table_events_are_recognized(said, expected):
    event = rules.parse_event(said, ["Thorin", "Torin"])
    assert (event["action"], event.get("value", 0)) == expected


def test_events_about_others_are_ignored():
    for said in (
        "A Elara toma 8 de dano.",
        "O goblin sofre 10 de dano.",
        "Thorin ataca o goblin.",
        "Thorin causa 9 de dano.",
    ):
        assert rules.parse_event(said, ["Thorin"]) is None


def test_turn_announcements_and_punctuation():
    for said in (
        "Thorin, é a sua vez.",
        "Agora é a vez do Thorin.",
        "Agora é o Thorin.",
        "Seu turno, Thorin.",
    ):
        assert rules.announces_turn(said), said
    for said in (
        "Depois é a sua vez, Thorin.",
        "Thorin, o que você acha?",
        "Quando for a vez do Thorin.",
    ):
        assert not rules.announces_turn(said), said
    assert dice.tidy("Eu ataco com o machado, .  Vamos ,") == "Eu ataco com o machado. Vamos"


def test_healing_explains_the_bonus():
    outcome = dice.roll(dice.healing("Cura de Retomar Fôlego", "1d10+5", "nível"))
    assert 6 <= outcome.total <= 15 and "mais 5 de nível" in outcome.spoken()


@pytest.mark.parametrize(
    ("said", "label"),
    [
        ("Thorin, faça um teste de percepção.", "Percepção"),
        ("Thorin, rola atletismo com vantagem", "Atletismo"),
        ("Thorin, teste de resistência de constituição!", "Salvaguarda de Constituição"),
        ("Thorin, role iniciativa.", "Iniciativa"),
        ("Thorin, faça um teste de força.", "Teste de Força"),
        ("Thorin, rola o dano da machadinha.", "Dano de Machadinha"),
    ],
)
def test_explicit_requests_are_read_without_the_model(env, said, label):
    character = load_character(env.characters_dir, "thorin")
    options = dice.build_options(character.sheet, character.dnd5e)
    assert dice.requested(said, options)[0].label == label


def test_ordinary_talk_is_not_a_roll_request(env):
    character = load_character(env.characters_dir, "thorin")
    options = dice.build_options(character.sheet, character.dnd5e)
    for said in (
        "Thorin, o que você acha da história?",
        "Thorin, a sua percepção é boa?",
        "Thorin, rola o dano.",
    ):
        assert dice.requested(said, options) is None, said


async def test_asked_roll_happens_even_if_the_model_forgets(manager, provider, store):
    provider.text = "Thorin: Deixa eu olhar."
    await manager.hear("Thorin, faça um teste de percepção.")
    await manager.wait_idle()
    rows = store.recent_utterances(manager.session_id, 10)
    assert [u.content for u in rows if u.source == "character"] == ["Deixa eu olhar."]
    assert sum("Percepção" in u.content for u in rows if u.source == "dice") == 1


async def test_rules_bind_the_ai_reply(manager, provider, store):
    await manager.hear("Thorin, você toma 40 de dano.")  # chama e sugere
    await manager.wait_idle()
    (suggestion,) = manager.suggestions
    await manager.resolve_suggestion(suggestion["id"], True)
    assert manager.play_state()[1].hp == 5

    await manager.play("turn")
    provider.text = (
        "Toma! [[usar: Retomar Fôlego]]" + " [[rolar: Ataque com Machado de batalha]]" * 3
    )
    manager.activate()
    await manager.wait_idle()
    state = manager.play_state()[1]
    assert state.hp > 5 and not state.bonus and state.action == 0
    answer = store.list_interactions(manager.session_id)[0].answer
    assert "Já usei meus ataques neste turno." in answer and "[[" not in answer
    rolls = [u for u in store.recent_utterances(manager.session_id, 20) if u.source == "dice"]
    assert len([u for u in rolls if "Ataque" in u.content]) == 2  # Ataque Extra, nao tres
    assert "Pontos de vida: 5 de 45" in provider.calls[-1][1]
