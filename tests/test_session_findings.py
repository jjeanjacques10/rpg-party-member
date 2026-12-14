"""Frases reais de uma mesa em que o app deixou passar algo."""

import asyncio

import pytest

from party_member import offgame, rules

NAMES, OTHERS = ["Mira"], ["Borivik", "Token"]


@pytest.mark.parametrize(
    "text",
    [
        "Continuamos, que vai ser longo. É a Mira ou é ele? É a Mira. Depois é ele e depois eu. "
        "É você agora, Mira.",
        "Agora é a Mira.",
        "Mira, agora é você.",
    ],
)
def test_more_ways_of_passing_the_turn(text):
    assert rules.announces_turn(text, NAMES)


def test_mentioning_a_later_turn_is_not_a_turn():
    assert not rules.announces_turn("Depois é a sua vez.", NAMES)
    assert not rules.announces_turn("Mira, agora é a hora de fugir.", NAMES)


def test_the_master_asking_for_a_save_becomes_a_button():
    heard = "Você tem um teste de constituição de nível 19. Tem que tirar 19 para não tomar o dano."
    event = rules.parse_check(heard, NAMES, OTHERS)
    assert event == {"action": "roll", "name": "Salvaguarda de Constituição", "value": 19}
    assert rules.describe_event(event) == "Rolar Salvaguarda de Constituição (CD 19)"
    assert (
        rules.parse_check("Mira, faz um teste de percepção.", NAMES, OTHERS)["name"] == "Percepção"
    )
    assert (
        rules.parse_check("Vocês fazem um teste de força.", NAMES, OTHERS)["name"]
        == "Teste de Força"
    )
    for other_talk in (
        "Essa foi de constituição e essa daqui tá sem armadura.",
        "Eu vou fazer um teste de força.",
        "Borivik, faz um teste de constituição.",
        "Você passou no teste de sabedoria.",
    ):
        assert rules.parse_check(other_talk, NAMES, OTHERS) is None, other_talk


def test_noise_phrases_are_ignored_but_real_talk_is_not():
    for ghost in ("Obrigado.", "Tchau.", "Tchau, tchau.", "Legendas pela comunidade Amara.org"):
        assert offgame.is_ghost(ghost), ghost
    for real in ("E aí?", "Obrigado, Mira, pode atacar.", "Quatro.", "Tá bom."):
        assert not offgame.is_ghost(real), real


async def test_ghosts_from_the_microphone_are_not_stored(manager, store):
    manager._inbox.put_nowait(("Obrigado.", None))
    manager._inbox.put_nowait(("O golem avança.", None))
    await asyncio.sleep(0.1)
    assert [u.content for u in store.recent_utterances(manager.session_id, 10)] == [
        "O golem avança."
    ]


async def test_the_save_button_rolls_and_she_does_not_say_her_name(manager, provider, store):
    await manager.hear("Você tem um teste de constituição de nível 19.")
    (item,) = manager.play_view()["suggestions"]
    message = await manager.resolve_suggestion(item["id"], True)
    assert "Salvaguarda de Constituição" in message  # pode vir "Vinte natural!" antes
    assert manager.play_view()["suggestions"] == []
    await manager.wait_idle()

    provider.text = "Thorin: Fico de guarda."
    manager.activate()
    await manager.wait_idle()
    assert store.recent_utterances(manager.session_id, 1)[0].content == "Fico de guarda."
