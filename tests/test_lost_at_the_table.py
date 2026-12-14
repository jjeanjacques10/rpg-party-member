"""Falas reais em que a personagem se perdeu: nao rolou, nao atendeu ou nao sabia o que se passava."""

import asyncio
import json

import pytest

from party_member import dice, rules
from party_member.character import load_character
from party_member.context import fix_names
from party_member.db import Participant
from party_member.importer import save_character
from party_member.session import RECAP_LINES, set_chapter, without_chapter

HANDS = (
    "Mãos de Remendeira (3 por descanso longo): como ação, toca uma criatura e ela recupera "
    "1d8 + 2 PV; pode estabilizar alguém a 0 PV como ação bônus, sem teste"
)


def test_limited_abilities_come_from_the_sheet():
    (data,) = rules.sheet_resources(["Ação Ardilosa: como ação bônus, pode correr", HANDS]).values()
    assert data == {
        "nome": "Mãos de Remendeira", "usos": 3, "descanso": "longo", "custo": "acao",
        "cura": "1d8+2", "aliado": True,
    }  # fmt: skip


@pytest.mark.parametrize(
    ("speech", "attacks"),
    [
        ("Sou eu, então. Vou agir: quero atacar o que tá vindo com a besta leve.", True),
        ("Vou de besta leve na junta do braço dele.", True),
        ("Vou atacar sim, mas antes preciso que o Borivik saia da linha de tiro.", False),
        ("Se os cultistas fugiram, não preciso gastar flecha à toa.", False),
        ("Eu acho que a gente não faz isso agora.", False),
    ],
)
def test_announced_attacks(speech, attacks):
    assert dice.declared(speech) is attacks


def test_announced_healing_and_attack_orders():
    speech = "Vou encostar a mão nele e usar as Mãos de Remendeira."
    assert dice.declared_use(speech, ["mãos de remendeira"]) == "mãos de remendeira"
    assert (
        dice.declared_use("Guardo as Mãos de Remendeira pra depois.", ["mãos de remendeira"]) == ""
    )
    options = dice.build_options(
        {},
        {"ataques": [{"nome": "Rapieira", "dano": "1d8"}, {"nome": "Besta leve", "dano": "1d8"}]},
    )
    option, _ = dice.requested("Vai lá Mira, ataque com a besta e rode o dado", options)
    assert option.label == "Ataque com Besta leve"


def give_healing_hands(env):
    path = env.characters_dir / "thorin" / "abilities.yaml"
    path.write_text(path.read_text(encoding="utf-8") + f"\n- '{HANDS}'\n", encoding="utf-8")


async def test_she_rolls_what_she_says_and_what_is_asked_without_the_name(
    manager, env, provider, store
):
    give_healing_hands(env)
    provider.text = "*olha para a mesa* Vou usar as Mãos de Remendeira no Borivik."
    manager.activate()
    await manager.wait_idle()
    said, roll = store.recent_utterances(manager.session_id, 2)
    assert said.content == "Vou usar as Mãos de Remendeira no Borivik."
    assert roll.content.startswith("Cura de Mãos de Remendeira")
    _, state = manager.play_state()
    assert state.used == {"maos_de_remendeira": 1} and state.hp == 45  # a cura foi no outro

    provider.text = "Lá vai."
    await manager.hear("Roda os dados.")
    await manager.wait_idle()
    assert provider.calls[-1][1].count("Roda os dados") >= 1 and len(provider.calls) == 2
    await manager.hear("Borivik, roda os dados aí.")
    await manager.wait_idle()
    assert len(provider.calls) == 2


async def test_a_running_recap_keeps_her_in_the_story(manager, provider, store):
    provider.text = json.dumps(
        {
            "recap": "- O golem caiu; o grupo está na floresta.",
            "facts": [
                {"category": "event", "title": "Golem de cobre", "content": "Caiu na floresta."},
                {"category": "event", "title": "golem de cobre", "content": "repetido"},
            ],
        }
    )
    for i in range(RECAP_LINES):
        await manager.hear(f"O golem avança {i}.")
    await asyncio.sleep(0.1)
    assert store.get_session(manager.session_id).summary.startswith("- O golem caiu")
    assert len(provider.calls) == 1
    titles = [m.title for m in store.list_memories("thorin")]
    assert titles.count("Golem de cobre") == 1 and "golem de cobre" not in titles

    manager.activate()
    await manager.wait_idle()
    system, user = provider.calls[-1]
    assert "O que já aconteceu nesta sessão" in user and "O golem caiu" in user
    assert "Você é Thorin" in system and "Retomar Fôlego" in system

    for i in range(5):
        await manager.hear(f"Vocês vencem {i}.")
    provider.text = json.dumps(
        {"recap": "- Vitória.", "facts": [], "chapter": "O grupo derrubou o golem.",
         "location": "", "pending": "", "characters": []}
    )  # fmt: skip
    await manager.end_session()
    assert store.get_story("thorin").endswith(": O grupo derrubou o golem.")


def test_misheard_character_names_are_restored():
    names = ["Token", "Borivik"]
    said = "Mira, cura o Tolkien e chama o Borovik. Tomem cuidado, Toda a mesa."
    assert fix_names(said, names) == (
        "Mira, cura o Token e chama o Borivik. Tomem cuidado, Toda a mesa."
    )


def test_the_session_paragraph_is_replaced_and_the_table_text_is_kept():
    written = "O grupo sobreviveu ao naufrágio."
    story = set_chapter(written, 1, "Sessão 1 (13/12): o golem apareceu.")
    story = set_chapter(story, 1, "Sessão 1 (13/12): o golem caiu.")
    assert story == written + "\n\nSessão 1 (13/12): o golem caiu."
    assert without_chapter(story, 1) == written
    short = set_chapter(story, 2, "Sessão 2 (20/12): " + "x" * 30, limit=90)
    assert "golem" not in short and short.startswith(written)
    assert set_chapter("y" * 80, 3, "Sessão 3 (20/12): z", limit=90) == "y" * 80


async def test_pausing_saves_the_session_into_the_campaign(manager, provider, store, monkeypatch):
    monkeypatch.setattr("party_member.session.PAUSE_SETTLE_S", 0)
    provider.text = json.dumps(
        {
            "recap": "- Na floresta.",
            "facts": [{"category": "clue", "title": "Dardo", "content": "Dardo envenenado."}],
            "chapter": "O grupo venceu o golem.",
            "location": "Floresta queimada",
            "pending": "Identificar o veneno",
            "characters": [{"name": "Borivik", "kind": "party", "history": "Curou-se na mata."}],
        }
    )
    for line in ("O golem cai.", "Vocês venceram.", "Há um dardo.", "Olhem.", "Vamos."):
        await manager.hear(line)
    store.set_story("thorin", "Texto da mesa.")
    await manager.stop_listening(paused=True)
    await manager._consolidation

    session = store.get_session(manager.session_id)
    assert (session.location, session.pending) == ("Floresta queimada", "Identificar o veneno")
    assert "Dardo" in [m.title for m in store.list_memories("thorin")]
    story = store.get_story("thorin")
    assert story.startswith("Texto da mesa.\n\nSessão") and story.endswith("venceu o golem.")
    assert manager.status["campaign"] == "saved"

    calls = len(provider.calls)
    await manager.stop_listening(paused=True)  # sem falas novas, nao gasta nada
    await manager._consolidation
    assert len(provider.calls) == calls

    manager.activate()
    await manager.wait_idle()
    system, user = provider.calls[-1]
    assert "venceu o golem" not in system and "Na floresta" in user


async def test_the_soul_file_guides_the_character_and_survives_a_new_import(manager, env, provider):
    folder = env.characters_dir / "thorin"
    (folder / "soul.md").write_text("Nunca deixa um companheiro para trás.", encoding="utf-8")
    manager.activate()
    await manager.wait_idle()
    system = provider.calls[0][0]
    assert "## Sua alma" in system and "Nunca deixa um companheiro" in system

    files = {"character.yaml": "name: Thorin\n"}
    save_character(env.characters_dir, files, env.data_dir / "backups", overwrite=True)
    assert "companheiro" in load_character(env.characters_dir, "thorin").soul


async def test_each_character_keeps_a_history_and_edits_are_respected(manager, provider, store):
    store.add_participant(Participant(player_name="Ana", character_name="Borivik"))
    manager.refresh_participants()

    def answer(text):
        provider.text = json.dumps(
            {"characters": [
                {"name": "Borovik", "kind": "party", "history": text},
                {"name": "Golem", "kind": "creature", "history": "Caiu."},
            ], "recap": "- x", "facts": [], "chapter": "", "location": "", "pending": ""}
        )  # fmt: skip

    for i in range(5):
        await manager.hear(f"O golem avança {i}.")
    answer("Lançou uma bola de fogo.")
    await manager.consolidate(manager.session_id)
    people = {p["subject"]: p for p in manager.chronicle()}
    assert list(people) == ["Borivik", "Golem"]  # nome transcrito errado volta ao certo
    entry = people["Borivik"]["entries"][0]
    assert entry["content"] == "Lançou uma bola de fogo."

    store.update_chronicle(entry["id"], "Corrigido pela mesa.")
    for i in range(5):
        await manager.hear(f"Mais uma coisa {i}.")
    answer("Outra versão.")
    await manager.consolidate(manager.session_id)
    (borivik, golem) = manager.chronicle()
    assert [e["content"] for e in borivik["entries"]] == ["Corrigido pela mesa."]
    assert len(golem["entries"]) == 1

    session = manager.session_id
    await manager.end_session()
    await manager.start_session()
    manager.activate()
    await manager.wait_idle()
    assert "Corrigido pela mesa." in provider.calls[-1][1]  # sessao seguinte: ela lembra
    await manager.delete_session(session)
    assert manager.chronicle() == []
