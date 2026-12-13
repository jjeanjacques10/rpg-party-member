import asyncio
import json

from fastapi.testclient import TestClient

from party_member.api import create_app
from party_member.config import RuntimeSettings
from party_member.events import EventBus
from party_member.monsters import MonsterLibrary
from party_member.session import SessionManager


def page(index, title, license_name="Public domain"):
    info = {
        "thumburl": f"https://img/{index}.jpg",
        "descriptionurl": f"https://commons/{index}",
        "extmetadata": {
            "LicenseShortName": {"value": license_name},
            "Artist": {"value": "<a>Bauer</a>"},
        },
    }
    return {"index": index, "title": f"File:{title}", "imageinfo": [info]}


class FakeCommons:
    def __init__(self):
        self.queries: list[str] = []

    def __call__(self, url, params=None):
        if params is None:
            return b"imagem", "image/jpeg"
        self.queries.append(params["gsrsearch"])
        pages = [
            page(1, "Goblin cosplay at Comiccon.jpg"),
            page(2, "Old church street.jpg"),
            page(3, "Goblin drawing.jpg", "All rights reserved"),
            page(4, "Goblin 1914.jpg"),
            page(5, "Goblin woodcut.jpg", "CC BY 4.0"),
        ]
        return json.dumps(
            {"query": {"pages": {str(i): p for i, p in enumerate(pages)}}}
        ).encode(), "application/json"


def test_monsters_are_recognized_in_portuguese(tmp_path):
    library = MonsterLibrary(tmp_path, FakeCommons())

    def names(text):
        return sorted(m.name for _, m in library.detect(text))

    assert names("Três goblins e um dragão saem da caverna.") == ["Dragão", "Goblin"]
    assert names("Um drol, um humano, e um Meryl") == ["Drow", "Merrow"]
    assert names("Os lobisomens cercam vocês") == ["Lobisomem"]
    assert names("Vocês cobram caro e acham isso um mero detalhe gigantesco.") == []


def test_only_free_relevant_pictures_are_used_and_cached(tmp_path):
    commons = FakeCommons()
    library = MonsterLibrary(tmp_path, commons)
    first = library.picture("Goblin")
    assert first["license"] == "Public domain" and first["author"] == "Bauer"
    assert first["page"] == "https://commons/4"  # cosplay, lugar e imagem fechada ficaram de fora
    assert library.picture("Goblin", step=1)["license"] == "CC BY 4.0"
    assert MonsterLibrary(tmp_path, commons).picture("goblin")["page"] == "https://commons/5"
    assert len(commons.queries) == 1  # busca uma vez so
    assert library.picture("Observador") is None  # nada achado: fica sem imagem


async def test_table_talk_shows_monsters_that_can_be_corrected(env, store, provider):
    runtime = RuntimeSettings(tts_engine="none", show_monsters=True)
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    manager.library = MonsterLibrary(env.data_dir, FakeCommons())
    await manager.startup()
    await manager.start_session()
    await manager.hear("Um goblin pula na frente de vocês.")
    await asyncio.sleep(0.2)
    (sighting,) = manager.visible_monsters()
    assert sighting["name"] == "Goblin" and sighting["image"] and not sighting["confirmed"]
    assert provider.calls == []  # nenhum token

    manager.rename_monster(sighting["id"], "Hobgoblin")
    await asyncio.sleep(0.2)
    assert manager.visible_monsters()[0]["name"] == "Hobgoblin"
    assert [m.name for _, m in manager.library.detect("outro goblin")] == ["Hobgoblin"]
    manager.dismiss_monster(sighting["id"])
    await manager.hear("Um goblin de novo.")
    assert manager.visible_monsters() == []

    manager.activate()
    await manager.wait_idle()
    assert "Hobgoblin" not in provider.calls[0][0]  # fora do contexto do personagem
    await manager.shutdown()


def test_api_toggle_and_images_are_safe(env, store, provider):
    runtime = RuntimeSettings(tts_engine="none")
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    manager.library = MonsterLibrary(env.data_dir, FakeCommons())
    with TestClient(create_app(env, manager), base_url="http://127.0.0.1") as client:
        client.post("/api/session/start")
        client.post("/api/say", json={"text": "Aparece um goblin."})
        assert client.get("/api/monsters").json() == []  # desligado por padrao
        client.put("/api/monsters/enabled", json={"enabled": True})
        assert [m["name"] for m in client.get("/api/monsters").json()] == ["Goblin"]
        assert client.get("/api/state").json()["show_monsters"]
        assert client.get("/api/monsters/image/..%2F..%2Fsettings.json").status_code == 404
