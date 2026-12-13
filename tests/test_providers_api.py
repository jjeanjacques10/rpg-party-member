import socket
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from party_member.api import create_app
from party_member.config import RuntimeSettings
from party_member.events import EventBus
from party_member.llm import create_provider, estimate_cost
from party_member.llm.anthropic_provider import AnthropicProvider
from party_member.llm.base import LLMResponse
from party_member.llm.ollama_provider import OllamaProvider
from party_member.session import SessionManager


def test_provider_switching(env):
    anthropic = create_provider(env, RuntimeSettings())
    assert anthropic.get_provider_info() == {"provider": "anthropic", "model": "claude-haiku-5-5"}
    env.ollama_model = "qwen3:14b"
    local = create_provider(env, RuntimeSettings(llm_provider="ollama"))
    assert local.get_provider_info() == {"provider": "ollama", "model": "qwen3:14b"}


async def test_anthropic_request_shape():
    sent = {}

    class Messages:
        async def create(self, **kwargs):
            sent.update(kwargs)
            usage = NS(
                input_tokens=50,
                output_tokens=20,
                cache_read_input_tokens=900,
                cache_creation_input_tokens=None,
            )
            return NS(
                content=[NS(type="text", text="Vamos.")],
                usage=usage,
                model="claude-opus-5-5",
                stop_reason="end_turn",
            )

    client = NS(beta=NS(messages=Messages()), messages=Messages())
    response = await AnthropicProvider("claude-opus-5-5", client=client).generate_response(
        "ficha", "mesa", 500
    )
    assert response.text == "Vamos." and response.cache_read_tokens == 900
    assert sent["system"][0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
    assert sent["output_config"] == {"effort": "low"} and sent["fallbacks"] == "default"


async def test_ollama_works_without_internet(monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("tentou acessar a rede")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)

    class Client:
        async def chat(self, **kwargs):
            assert kwargs["think"] is False
            return NS(
                message=NS(content="Sigam-me."),
                prompt_eval_count=10,
                eval_count=3,
                done_reason="stop",
            )

    response = await OllamaProvider("qwen3:14b", client=Client()).generate_response("s", "u", 100)
    assert response.text == "Sigam-me."


def test_cost_uses_configured_prices(env):
    response = LLMResponse("x", "anthropic", "claude-opus-5-5", 1_000_000, 1_000_000)
    assert estimate_cost(response, env.data_dir) == pytest.approx(24.0)
    response.model = "modelo-desconhecido"
    assert estimate_cost(response, env.data_dir) is None
    env.data_dir.mkdir(exist_ok=True)
    (env.data_dir / "pricing.yaml").write_text(
        "modelo-desconhecido: {input: 1, output: 1, cache_read: 0, cache_write_5m: 0, cache_write_1h: 0}\n"
    )
    assert estimate_cost(response, env.data_dir) == pytest.approx(2.0)


def test_api_demo_flow_and_security(env, store, provider):
    runtime = RuntimeSettings(tts_engine="none", wake_cooldown_s=0)
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    with TestClient(create_app(env, manager), base_url="http://127.0.0.1") as client:
        assert client.post("/api/say", json={"text": "oi"}).status_code == 400  # sem sessao
        assert client.post("/api/session/start").status_code == 200
        assert client.post("/api/listen/start", json={"consent": False}).status_code == 403
        evil = {"origin": "https://site-malicioso.example"}
        assert (
            client.post("/api/listen/start", json={"consent": True}, headers=evil).status_code
            == 403
        )
        assert client.get("/api/state", headers={"host": "evil.example"}).status_code == 400

        with client.websocket_connect("/ws") as ws:
            assert ws.receive_json()["type"] == "state"
            client.post("/api/say", json={"text": "Thorin, o que você acha?"})
            seen = []
            while "answer" not in seen:
                seen.append(ws.receive_json()["type"])
        assert [u["source"] for u in client.get("/api/utterances").json()] == [
            "manual",
            "character",
        ]
        assert client.get("/api/usage").json()["interactions"] == 1
        assert client.get("/api/character").json()["name"] == "Thorin"
        assert client.post("/api/session/end", json={}).json() == {"warning": ""}
