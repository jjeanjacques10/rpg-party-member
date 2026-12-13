import asyncio
import json
import sqlite3

from party_member import offgame
from party_member.db import Utterance, open_database
from party_member.memory import CampaignStore


def enable(manager, provider):
    manager.runtime = manager.runtime.model_copy(
        update={"filter_offgame": True, "filter_pause_s": 0.05}
    )
    manager._provider_factory = lambda env, runtime: provider


async def test_off_game_talk_is_hidden_from_the_character_but_not_deleted(manager, provider, store):
    provider.text = json.dumps({"fora_do_jogo": [2]})
    enable(manager, provider)
    await manager.hear("A ponte está rachando.")
    await manager.hear("Alguém pede pizza de calabresa.")
    await asyncio.sleep(0.2)
    rows = store.recent_utterances(manager.session_id, 10)
    assert [u.off_game for u in rows] == [False, True]  # continua no banco
    assert not store.search_utterances("thorin", "pizza", set())
    assert store.usage()["interactions"] == 0

    manager.activate()
    await manager.wait_idle()
    prompt = provider.calls[-1][1]
    assert "ponte" in prompt and "pizza" not in prompt


async def test_calls_to_the_character_are_never_filtered(manager, provider):
    provider.text = json.dumps({"fora_do_jogo": [1]})
    enable(manager, provider)
    await manager.hear("Thorin, o que você acha?")
    await manager.wait_idle()
    await asyncio.sleep(0.2)
    assert all("fora do jogo" not in call[1] for call in provider.calls)


def test_lines_that_sound_like_the_game_are_never_hidden():
    spoken = [
        "Dezessete. Dezessete.",
        "O seu bicho primeiro.",
        "18, 19, acerta?",
        "Na próxima rodada a gente vai.",
        "Qual é o seu modificador?",
        "Cinco mais quatro.",
    ]
    lines = [Utterance(id=i, session_id=1, content=c) for i, c in enumerate(spoken, 1)]
    assert offgame.parse(json.dumps({"fora_do_jogo": list(range(1, 7))}), lines) == []
    for chatter in ("Alguém quer pedir pizza?", "Meu celular está tocando.", "Obrigado."):
        assert not offgame.looks_like_game(chatter)


def test_bad_answers_mark_nothing():
    lines = [Utterance(id=7, session_id=1, content="x")]
    for text in ("", "nada", "{}", '{"fora_do_jogo": "1"}', '{"fora_do_jogo": [9]}'):
        assert offgame.parse(text, lines) == []
    assert offgame.parse('{"fora_do_jogo": [1]}', lines) == [7]


def test_old_databases_gain_the_new_column(tmp_path):
    path = tmp_path / "antigo.db"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE utterance (id INTEGER PRIMARY KEY, session_id INTEGER, created_at DATETIME,"
            " speaker VARCHAR, content VARCHAR, source VARCHAR, perceived BOOLEAN)"
        )
        db.execute("INSERT INTO utterance VALUES (1, 1, '2026-12-13', 'Mesa', 'oi', 'mic', 1)")
    rows = CampaignStore(open_database(path)).recent_utterances(1, 5, perceived_only=True)
    assert [(u.content, u.off_game) for u in rows] == [("oi", False)]
