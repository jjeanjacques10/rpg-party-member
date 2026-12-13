import asyncio

from fastapi.testclient import TestClient
from test_monsters import FakeCommons

from party_member import people
from party_member.api import create_app
from party_member.config import RuntimeSettings
from party_member.db import Participant
from party_member.events import EventBus
from party_member.monsters import MonsterLibrary
from party_member.session import SessionManager


def names(text, known=(), party=()):
    return sorted(n.name for n in people.detect(text, list(known), list(party)))


def test_npcs_are_found_by_role_and_by_known_name():
    assert names("O prefeito Aldo pede ajuda ao ferreiro.") == ["Ferreiro", "Prefeito Aldo"]
    assert names("Vocês falam com um mercador.") == ["Mercador"]
    assert names("Borin acena de longe.", known=["Borin"]) == ["Borin"]
    assert names("O prefeito Aldo, o prefeito, sorri.") == ["Prefeito Aldo"]
    assert names("A Elara conversa com o Pip.", known=["Elara"], party=["Elara", "Pip"]) == []
    assert names("Guarda a espada e vamos.") == []  # verbo, sem artigo nem nome
    assert names("O rei Disse que não.") == ["Rei"]


async def test_scene_shows_party_npcs_and_creatures_without_tokens(env, store, provider):
    store.add_participant(Participant(player_name="Ana", character_name="Elara"))
    store.add_participant(Participant(role="mestre", player_name="João"))
    runtime = RuntimeSettings(tts_engine="none", show_monsters=True)
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    manager.library = MonsterLibrary(env.data_dir, FakeCommons())
    await manager.startup()
    await manager.start_session()

    party = {m["name"]: m for m in manager.party()}
    assert party["Thorin"]["kind"] == "ai" and party["Thorin"]["hp"] == 45
    assert party["Elara"]["note"] == "jogado por Ana" and "arqueira" in party["Elara"]["about"]
    assert party["Pip"]["kind"] == "companion" and "João" not in party

    await manager.hear("O prefeito chega correndo.")
    await manager.hear("O prefeito Aldo diz que um goblin roubou o cofre.")
    await asyncio.sleep(0.2)
    seen = {(m["kind"], m["name"]) for m in manager.visible_monsters()}
    assert seen == {("npc", "Prefeito Aldo"), ("monster", "Goblin")}
    assert provider.calls == []

    aldo = next(m for m in manager.visible_monsters() if m["kind"] == "npc")
    manager.confirm_monster(aldo["id"])
    assert MonsterLibrary(env.data_dir, FakeCommons()).people == ["Prefeito Aldo"]
    manager.activate()
    await manager.wait_idle()
    assert "Prefeito Aldo (" not in provider.calls[0][0]  # o painel nao entra no prompt fixo
    await manager.shutdown()


def test_api_lists_the_party_and_adds_npcs(env, store, provider):
    runtime = RuntimeSettings(tts_engine="none", show_monsters=True)
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    manager.library = MonsterLibrary(env.data_dir, FakeCommons())
    with TestClient(create_app(env, manager), base_url="http://127.0.0.1") as client:
        client.post("/api/session/start")
        assert client.get("/api/party").json()[0]["name"] == "Thorin"
        client.post("/api/monsters", json={"name": "Borin", "kind": "npc"})
        (borin,) = client.get("/api/monsters").json()
        assert (borin["kind"], borin["role"], borin["image"]) == ("npc", "", None)
