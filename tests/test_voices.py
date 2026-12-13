import shutil

import pytest
from fastapi.testclient import TestClient

from party_member.api import create_app
from party_member.character import load_character
from party_member.config import RuntimeSettings
from party_member.events import EventBus
from party_member.session import SessionManager
from party_member.tts import RoutedTTS
from party_member.tts.voices import list_voices, save_character_voice


def test_voice_line_is_replaced_and_comments_survive(env):
    folder = env.characters_dir / "thorin"
    save_character_voice(folder, "pf_dora")
    text = (folder / "character.yaml").read_text(encoding="utf-8")
    assert load_character(env.characters_dir, "thorin").voice == "pf_dora"
    assert "# Voz do Kokoro" in text and text.count("voice:") == 1


def test_engine_follows_the_voice(tmp_path):
    used = []
    tts = RoutedTTS(tmp_path)
    tts.kokoro.synthesize = lambda *a: used.append("kokoro")
    tts.piper.synthesize = lambda *a: used.append("piper")
    tts.synthesize("oi", "pf_dora", 1.0)
    tts.synthesize("oi", "pt_BR-cadu-medium", 1.0)
    assert used == ["kokoro", "piper"]
    assert {v["gender"] for v in list_voices(tmp_path)} >= {"feminina", "masculina"}


def test_each_character_keeps_its_own_voice(env, store, provider):
    shutil.copytree(env.characters_dir / "thorin", env.characters_dir / "lyra")
    sheet = env.characters_dir / "lyra" / "character.yaml"
    sheet.write_text(sheet.read_text().replace("name: Thorin", "name: Lyra"), encoding="utf-8")
    runtime = RuntimeSettings(tts_engine="none", tts_voice="pm_alex", wake_words=["Thorin"])
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    with TestClient(create_app(env, manager), base_url="http://127.0.0.1") as client:
        assert [c["name"] for c in client.get("/api/characters").json()] == ["Lyra", "Thorin"]
        assert (
            client.put("/api/characters/lyra/voice", json={"voice": "pf_dora"}).status_code == 200
        )
        assert (
            client.put("/api/characters/thorin/voice", json={"voice": "pm_santa"}).status_code
            == 200
        )
        assert manager.runtime.tts_voice == ""  # a escolha do personagem passa a valer
        assert (
            client.put("/api/characters/lyra/voice", json={"voice": "xx_nada"}).status_code == 400
        )
        assert client.put(
            "/api/characters/..%2F../voice", json={"voice": "pf_dora"}
        ).status_code in (404, 405)

        client.post("/api/session/start")
        assert client.post("/api/characters/lyra/use").status_code == 400  # sessao aberta
        client.post("/api/session/end", json={})
        assert client.post("/api/characters/lyra/use").json()["character"] == "Lyra"
        assert manager.character.voice == "pf_dora" and manager.detector.wake_words != ["Thorin"]


@pytest.mark.integration
def test_every_listed_voice_speaks_portuguese():
    from party_member.config import ROOT

    if not (ROOT / "models" / "kokoro" / "kokoro-v1.0.onnx").exists():
        pytest.skip("rode scripts/download_models.py")
    tts = RoutedTTS(ROOT / "models")
    for voice in list_voices(ROOT / "models"):
        samples, rate = tts.synthesize("Vamos em frente.", voice["id"], 1.0)
        assert len(samples) > rate // 3, voice["id"]


def test_removing_a_character_keeps_a_copy_and_never_leaves_the_app_without_one(
    env, store, provider
):
    shutil.copytree(env.characters_dir / "thorin", env.characters_dir / "lyra")
    runtime = RuntimeSettings(tts_engine="none")
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    with TestClient(create_app(env, manager), base_url="http://127.0.0.1") as client:
        assert client.delete("/api/characters/thorin").status_code == 400  # em jogo
        assert client.delete("/api/characters/ninguem").status_code == 404
        backup = client.delete("/api/characters/lyra").json()["backup"]
        assert (env.data_dir / "backups" / backup / "character.yaml").exists()
        assert [c["slug"] for c in client.get("/api/characters").json()] == ["thorin"]

        evil = {"origin": "https://site-malicioso.example"}
        assert client.delete("/api/characters/thorin", headers=evil).status_code == 403


def test_app_opens_even_if_the_chosen_character_folder_is_gone(env, store, provider):
    shutil.copytree(env.characters_dir / "thorin", env.characters_dir / "lyra")
    shutil.rmtree(env.characters_dir / "thorin")
    runtime = RuntimeSettings(tts_engine="none", character="thorin", wake_words=["Antigo"])
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    assert manager.runtime.character == "lyra" and manager.detector.wake_words != ["Antigo"]
