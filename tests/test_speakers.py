import asyncio

import numpy as np
import pytest
from fastapi.testclient import TestClient

from party_member.api import create_app
from party_member.audio.capture import split_by_speaker
from party_member.audio.speakers import identify
from party_member.config import ROOT, RuntimeSettings
from party_member.db import Participant
from party_member.events import EventBus
from party_member.llm.base import LLMError
from party_member.session import SessionManager


def vec(*values):
    v = np.array(values, dtype=np.float32)
    return v / np.linalg.norm(v)


class FakeEncoder:
    """A "voz" e o primeiro valor do audio."""

    voices = {1: vec(1, 0, 0), 2: vec(0, 1, 0), 3: vec(0, 0, 1)}

    def __init__(self, models_dir=None):
        pass

    def embed(self, audio):
        return self.voices[int(audio[0])]

    def enroll(self, audio):
        return self.embed(audio)

    def turns(self, audio):
        """Cada bloco de valor igual e um turno."""
        edges = [0, *(np.flatnonzero(np.diff(audio)) + 1), len(audio)]
        return [(a / 16000, b / 16000) for a, b in zip(edges, edges[1:], strict=False)]


def test_identification_requires_threshold_and_margin():
    voices = {1: vec(1, 0, 0), 2: vec(0, 1, 0)}
    assert identify(vec(0.9, 0.1, 0), voices, 0.45) == 1
    assert identify(vec(0, 0, 1), voices, 0.45) is None  # desconhecido
    assert identify(vec(1, 1, 0), voices, 0.45) is None  # empate
    assert identify(vec(1, 0, 0), {}, 0.45) is None


async def test_recognized_speakers_label_the_transcript_and_the_prompt(manager, provider, store):
    manager.encoder = FakeEncoder()
    gm = store.add_participant(Participant(role="mestre", player_name="João"))
    ana = store.add_participant(Participant(player_name="Ana", character_name="Elara"))
    manager.refresh_participants()
    manager._save_voice(gm.id, FakeEncoder.voices[1])
    manager._save_voice(ana.id, FakeEncoder.voices[2])

    speech = np.full(16000 * 2, 1, dtype=np.float32)

    def who(audio):
        return [label for _, _, (label, _) in manager._identify(audio)]

    assert who(speech) == ["Mestre (João)"] and who(speech * 2) == ["Elara (Ana)"]
    assert who(speech * 3) == ["Mesa"]
    assert manager._identify(speech[:8000]) is None  # curto demais
    assert who(np.concatenate([speech, speech * 2])) == ["Mestre (João)", "Elara (Ana)"]

    manager._on_text_from_thread("A porta range.", manager._identify(speech)[0][2])
    await asyncio.sleep(0.05)
    manager.activate()
    await manager.wait_idle()
    prompt = provider.calls[0][1]
    assert "Mestre (João): A porta range." in prompt
    assert "## Quem está na mesa" in prompt and "Elara (Ana), jogador" in prompt


async def test_manual_correction_teaches_the_voice(manager, store):
    manager.encoder = FakeEncoder()
    pip = store.add_participant(Participant(player_name="Rui", character_name="Pip"))
    manager.refresh_participants()
    ((_, _, (speaker, vector)),) = manager._identify(np.full(32000, 3, dtype=np.float32))
    assert speaker == "Mesa"
    row = await manager.hear("Eu abro o baú.", speaker, vector=vector)
    assert manager.assign_speaker(row.id, pip.id).speaker == "Pip (Rui)"
    assert store.get_participant(pip.id).samples == 1
    assert manager._identify(np.full(32000, 3, dtype=np.float32))[0][2][0] == "Pip (Rui)"


def test_voiceprints_never_leave_the_api_and_can_be_deleted(env, store, provider):
    manager = SessionManager(
        env,
        RuntimeSettings(tts_engine="none"),
        store,
        EventBus(),
        provider_factory=lambda e, r: provider,
        encoder_factory=FakeEncoder,
    )
    with TestClient(create_app(env, manager), base_url="http://127.0.0.1") as client:
        body = {"role": "jogador", "player_name": "Ana", "character_name": "Elara"}
        person = client.post("/api/participants", json=body).json()
        manager._save_voice(person["id"], FakeEncoder.voices[2])
        listed = client.get("/api/participants").json()[0]
        assert listed["has_voice"] and "voiceprint" not in listed
        url = f"/api/participants/{person['id']}/voice/start"
        assert client.post(url, json={"consent": False}).status_code == 403
        client.delete(f"/api/participants/{person['id']}")
        assert client.get("/api/participants").json() == [] and manager._people == []


async def test_claude_failure_falls_back_to_the_local_model(env, store, provider):
    class Broken(type(provider)):
        name = "anthropic"

        async def generate_response(self, *args, **kwargs):
            raise LLMError("Sem credenciais.")

    env.ollama_model = "qwen3:14b"
    runtime = RuntimeSettings(tts_engine="none", summary_provider="ollama")
    asked = []

    def factory(e, r):
        asked.append(r.llm_provider)
        return provider if r.llm_provider == "ollama" else Broken()

    manager = SessionManager(env, runtime, store, EventBus(), provider_factory=factory)
    await manager.startup()
    await manager.start_session()
    manager.activate()
    await manager.wait_idle()
    assert provider.calls and "modelo local" in manager.status["error"]
    assert manager.provider_for("summary") is provider and asked[-1] == "ollama"
    await manager.shutdown()


def test_words_of_one_segment_are_split_between_speakers():
    turns = [(0.0, 2.0, ("Mestre", None)), (2.1, 4.0, ("Elara", None))]
    words = [
        (0.1, 0.5, "A"),
        (0.6, 1.9, "porta"),
        (2.2, 2.8, "Eu"),
        (2.9, 3.9, "abro."),
        (4.1, 4.3, "Já."),
    ]
    lines = split_by_speaker(words, turns)
    assert [(text, who[0]) for text, who in lines] == [
        ("A porta", "Mestre"),
        ("Eu abro. Já.", "Elara"),
    ]


@pytest.mark.integration
@pytest.mark.skipif(
    not (ROOT / "models" / "speaker").exists(), reason="rode scripts/download_models.py"
)
def test_real_voice_model_tells_two_voices_apart():
    import soxr

    from party_member.audio.speakers import VoiceEncoder
    from party_member.tts import create_tts

    tts = create_tts("kokoro", ROOT / "models")
    encoder = VoiceEncoder(ROOT / "models")

    def say(text, voice):
        samples, rate = tts.synthesize(text, voice, 1.0)
        return soxr.resample(samples, rate, 16000).astype(np.float32)

    long = "Hoje eu vou explorar as ruínas, conversar com os moradores e resolver os enigmas."
    voices = {
        1: encoder.enroll(say(long + " " + long, "pf_dora")),
        2: encoder.enroll(say(long + " " + long, "pm_alex")),
    }
    for who, voice in ((1, "pf_dora"), (2, "pm_alex")):
        heard = encoder.embed(say("Eu acho melhor não abrir essa porta agora.", voice))
        assert identify(heard, voices, 0.45) == who
