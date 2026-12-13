import asyncio

import pytest
from fastapi.testclient import TestClient
from test_monsters import FakeCommons

from party_member import people
from party_member.api import create_app
from party_member.config import RuntimeSettings
from party_member.events import EventBus
from party_member.monsters import MonsterLibrary
from party_member.session import SessionManager

SUBJECTS = {
    "aldo": people.aliases_for("Prefeito Aldo"),
    "goblin": ["goblin"],
    "elara": ["elara"],
    "selene": people.aliases_for("Irmã Selene"),
}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("O prefeito Aldo se despede e vai embora.", {"aldo": False}),
        ("Os goblins fogem para a mata!", {"goblin": False}),
        ("Matamos o goblin.", {"goblin": False}),
        ("O goblin é morto pelo golpe.", {"goblin": False}),
        ("Elara fica para trás.", {"elara": False}),
        ("A Selene sai de cena.", {"selene": False}),
        ("O goblin então foge.", {"goblin": False}),
        ("Elara volta correndo.", {"elara": True}),
        ("Chega o prefeito.", {"aldo": True}),
        ("Dois goblins saem de trás das caixas.", {"goblin": True}),
        # nada disso tira alguem de cena
        ("O goblin não foge.", {}),
        ("O goblin fugiu?", {}),
        ("Se o goblin fugir, a gente segue.", {}),
        ("Se o goblin foge, perdemos o ouro.", {}),
        ("O goblin ataca Elara e foge.", {}),
        ("Depois de ver Elara o orc foge.", {}),
        ("A tocha do goblin some.", {}),
        ("Um dos goblins foge.", {}),
        ("Eu quase matei o goblin.", {}),
        ("Mata o goblin!", {}),
        ("Elara sai da taverna com uma ideia.", {}),
    ],
)
def test_leaving_and_returning_are_read_from_speech(text, expected):
    assert people.presence(text, SUBJECTS) == expected


def build(env, store, provider):
    runtime = RuntimeSettings(tts_engine="none", show_monsters=True)
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    manager.library = MonsterLibrary(env.data_dir, FakeCommons())
    return manager


async def test_scene_follows_who_left_and_each_has_a_color(env, store, provider):
    manager = build(env, store, provider)
    await manager.startup()
    await manager.start_session()
    await manager.hear("O prefeito Aldo chega com um mercador, e aparecem goblins.")
    await manager.hear("O prefeito Aldo vai embora. O Pip fica para trás.")
    await asyncio.sleep(0.2)

    gone = {m["name"]: m["gone"] for m in manager.visible_monsters()}
    assert gone == {"Prefeito Aldo": True, "Mercador": False, "Goblin": False}
    party = {m["name"]: m for m in manager.party()}
    assert party["Pip"]["status"] == "away" and party["Irmã Selene"]["status"] == "present"
    colors = [m["color"] for m in [*party.values(), *manager.visible_monsters()]]
    assert len(set(colors)) == len(colors)

    await manager.hear("O Pip volta.")
    assert {m["name"]: m["status"] for m in manager.party()}["Pip"] == "present"

    manager.set_member("Pip", "removed")
    assert {m["name"]: m["status"] for m in manager.party()}["Pip"] == "removed"
    with pytest.raises(KeyError):
        manager.set_member("Thorin", "removed")

    before = {m["name"]: m["color"] for m in manager.party()}
    await manager.end_session()
    await manager.start_session()  # tirar vale entre sessoes; as cores tambem
    after = {m["name"]: m for m in manager.party()}
    assert after["Pip"]["status"] == "removed"
    assert {n: m["color"] for n, m in after.items()} == before
    assert provider.calls == []
    await manager.shutdown()


def test_story_so_far_reaches_the_character(env, store, provider):
    manager = build(env, store, provider)
    with TestClient(create_app(env, manager), base_url="http://127.0.0.1") as client:
        story = "O grupo resgatou a filha do ferreiro e segue para a mina."
        assert client.put("/api/story", json={"text": story}).status_code == 200
        assert client.get("/api/story").json() == {"text": story}
        assert client.put("/api/story", json={"text": "x" * 6001}).status_code == 422
        client.post("/api/session/start")
        client.post("/api/activate", json={"question": "Para onde vamos?"})
        for _ in range(50):
            if provider.calls:
                break
            client.get("/api/state")
        system = provider.calls[0][0]
        assert "A história até agora" in system and "filha do ferreiro" in system
        assert client.put("/api/party", json={"name": "Pip", "status": "away"}).status_code == 200
        assert (
            client.put("/api/party", json={"name": "Ninguem", "status": "away"}).status_code == 404
        )
