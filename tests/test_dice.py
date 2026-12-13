import pytest

from party_member import dice
from party_member.character import load_character
from party_member.context import build_system_prompt
from party_member.importer import draft_to_files


@pytest.fixture
def thorin(env):
    return load_character(env.characters_dir, "thorin")


@pytest.fixture
def options(thorin):
    return dice.build_options(thorin.sheet, thorin.dnd5e)


def test_modifiers_follow_the_sheet(options):
    value = {k: o.modifier for k, o in options.items()}
    assert value["atletismo"] == 7  # forca 18 (+4) + proficiencia 3
    assert value["percepcao"] == 4 and value["furtividade"] == 1 and value["persuasao"] == -1
    assert value["salvaguarda de constituicao"] == 6 and value["salvaguarda de sabedoria"] == 1
    assert value["ataque com machado de batalha"] == 7 and value["dano de machado de batalha"] == 4
    assert value["iniciativa"] == 1


def test_rolls_stay_in_range_and_critical_doubles_only_the_dice(options):
    for _ in range(200):
        check = dice.roll(options["percepcao"], "vantagem")
        assert 5 <= check.total <= 24
        normal = dice.roll(options["dano de machado de batalha"])
        critical = dice.roll(options["dano de machado de batalha"], critical=True)
        assert 5 <= normal.total <= 12 and 6 <= critical.total <= 20


def test_roll_detail_is_plain_text(options):
    assert (
        dice._readable("2d20kh1 (**20**, ~~**1**~~) + 4 = `24`")
        == "2d20kh1 (20, 1 descartado) + 4 = 24"
    )
    for _ in range(100):
        detail = dice.roll(options["percepcao"], "vantagem").detail
        assert not any(mark in detail for mark in ("*", "~", "`"))


def test_each_die_and_bonus_is_described(options):
    check = dice.roll(options["atletismo"])
    ((sides, value, used),) = check.dice
    assert (sides, used) == (20, True) and check.total == value + 7
    assert f"Tirei {value} no d20, mais 4 de Força, mais 3 de proficiência." in check.spoken()
    advantage = dice.roll(options["furtividade"], "vantagem")
    assert [used for _, _, used in advantage.dice].count(True) == 1 and len(advantage.dice) == 2
    assert "fiquei com o" in advantage.spoken()
    critical = dice.roll(options["dano de machado de batalha"], critical=True)
    assert len(critical.dice) == 2 and "no 2d8, mais 4 de Força." in critical.spoken()
    assert "menos 1 de Carisma" in dice.roll(options["persuasao"]).spoken()


def test_markers_are_read_and_removed_from_the_speech(options):
    speech, requests = dice.extract(
        "Vou olhar de perto. [[rolar: teste de Percepção]] [[rolar: Atletismo, desvantagem]] "
        "[[rolar: voar]]",
        options,
    )
    assert speech == "Vou olhar de perto."
    assert [(o.label, mode) for o, mode in requests] == [
        ("Percepção", ""),
        ("Atletismo", "desvantagem"),
    ]
    assert len(dice.extract("[[rolar: Iniciativa]]" * 9, options)[1]) == dice.MAX_ROLLS


def test_without_the_5e_block_there_are_no_dice(thorin):
    assert dice.build_options(thorin.sheet, {}) == {}
    thorin.dnd5e = {}
    assert "Seus dados" not in build_system_prompt(thorin)


async def test_character_announces_real_rolls_and_never_the_marker(manager, provider, store):
    provider.text = "Deixa comigo. [[rolar: Percepção]]"
    manager.activate()
    await manager.wait_idle()
    assert "Nomes válidos" in provider.calls[0][0]
    rows = store.recent_utterances(manager.session_id, 5)
    assert [u.source for u in rows] == ["character", "dice"]
    assert rows[0].content == "Deixa comigo." and rows[1].content.startswith(
        ("Percepção:", "Vinte natural! Percepção:", "Um natural... Percepção:")
    )
    assert "[[" not in store.list_interactions(manager.session_id)[0].answer

    outcome = await manager.roll_dice("iniciativa")
    await manager.wait_idle()
    assert 2 <= outcome.total <= 21 and len(provider.calls) == 1  # sem LLM
    with pytest.raises(ValueError):
        await manager.roll_dice("voar")


def test_imported_5e_sheet_gets_the_dice_block():
    import json

    from test_importer import DRAFT

    extra = {
        "rules_system": "D&D 5e",
        "proficiency_bonus": "+2",
        "save_proficiencies": ["carisma"],
        "skill_proficiencies": ["atuação"],
        "attacks": [{"name": "Adaga", "ability": "destreza", "damage": "1d4"}],
    }
    _, files, _ = draft_to_files(json.dumps(DRAFT | extra))
    assert "bonus_proficiencia: 2" in files["character.yaml"] and "Adaga" in files["character.yaml"]
    _, other, _ = draft_to_files(json.dumps(DRAFT))
    assert "dnd5e" not in other["character.yaml"]
