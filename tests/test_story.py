import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from test_scene import FakeMic, FakeSTT

from party_member.api import create_app
from party_member.audio.recorder import Recorder
from party_member.config import RuntimeSettings
from party_member.events import EventBus
from party_member.llm import LLMError
from party_member.session import SessionManager

PROPOSAL = {
    "story": "O grupo partiu de Pedravale para procurar os mineradores.",
    "memories": [
        {"scope": "long", "category": "quest", "knowledge": "character", "importance": 4,
         "title": "Mineradores sumidos", "content": "O prefeito pediu ajuda."},
        {"scope": "long", "category": "secret", "knowledge": "unknown", "importance": 3,
         "title": "Mercador espião", "content": "O mercador informa os bandidos."},
        {"scope": "long", "category": "event", "knowledge": "character", "importance": 1,
         "title": "   ", "content": "sem título, descartado"},
    ],
}  # fmt: skip


@pytest.fixture
def teller(manager):
    manager._transcriber = FakeSTT()
    manager._recorder_factory = lambda rate, device, limit: Recorder(
        rate, device, limit, stream_factory=FakeMic
    )
    return manager


async def test_dictation_returns_text_without_llm_or_session(teller, provider):
    await teller.end_session()
    with pytest.raises(PermissionError):
        await teller.start_dictation(consent=False)
    events = teller.bus.subscribe()
    await teller.start_dictation(consent=True)
    assert teller.status["story"] == "recording" and FakeMic.opened == 1
    text = await teller.stop_dictation()
    assert text == teller._transcriber.text and FakeMic.opened == 0 and provider.calls == []
    await asyncio.sleep(0.05)
    seen = []
    while not events.empty():
        seen.append(events.get_nowait())
    assert {"type": "dictation", "data": {"text": text}} in seen
    with pytest.raises(ValueError):
        await teller.stop_dictation()


async def test_cancel_discards_the_dictation(teller):
    await teller.start_dictation(consent=True)
    await teller.cancel()
    assert FakeMic.opened == 0 and teller.status["story"] == "off"


async def test_organize_proposes_and_saves_nothing(teller, provider, store):
    store.set_story("thorin", "Antes disso, o grupo se conheceu numa taverna.")
    before = len(store.list_memories("thorin"))
    provider.text = json.dumps(PROPOSAL)
    result = await teller.organize_story("a gente saiu de pedravale atrás dos mineradores")
    assert result["story"].startswith("O grupo partiu")
    assert [m["knowledge"] for m in result["memories"]] == ["character", "unknown"]
    system, user = provider.calls[0]
    assert "Thorin" in system and "numa taverna" in user and "saiu de pedravale" in user
    assert store.get_story("thorin").startswith("Antes disso")  # só a pessoa salva
    assert len(store.list_memories("thorin")) == before

    provider.text = "isso não é json"
    with pytest.raises(LLMError):
        await teller.organize_story("a gente saiu de pedravale")


def test_api_organizes_and_the_review_can_be_saved(env, store, provider):
    provider.text = json.dumps(PROPOSAL)
    runtime = RuntimeSettings(tts_engine="none", live_preview=False)
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    with TestClient(create_app(env, manager), base_url="http://127.0.0.1") as client:
        assert client.post("/api/story/organize", json={"text": "curto"}).status_code == 422
        result = client.post(
            "/api/story/organize", json={"text": "contando a aventura toda"}
        ).json()
        for memory in result["memories"]:
            assert client.post("/api/memories", json=memory).status_code == 200
        titles = [m["title"] for m in client.get("/api/memories").json()]
        assert "Mineradores sumidos" in titles and "Mercador espião" in titles
