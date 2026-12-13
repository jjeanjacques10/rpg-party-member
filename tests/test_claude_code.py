import json

import pytest

from party_member.config import RuntimeSettings
from party_member.events import EventBus
from party_member.llm import create_provider, estimate_cost
from party_member.llm.base import Attachment, LLMError
from party_member.llm.claude_code_provider import ClaudeCodeProvider
from party_member.session import SessionManager

PLAN = {"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "pro"}


def fake_cli(status=PLAN, key_source="none", result=None, calls=None, extra=()):
    result = result or {
        "type": "result",
        "is_error": False,
        "result": "Vamos.",
        "usage": {"input_tokens": 5},
    }

    async def run(args, stdin, env, cwd, limit_s):
        if calls is not None:
            calls.append((args, stdin, env))
        if "auth" in args:
            return 0, json.dumps(status), ""
        init = {"type": "system", "subtype": "init", "apiKeySource": key_source}
        return 0, "\n".join(json.dumps(e) for e in (init, *extra, result)), ""

    return run


def provider(tmp_path, **kwargs):
    # "echo" existe em qualquer sistema: o processo nunca e executado, so localizado.
    return ClaudeCodeProvider("claude-haiku-5-5", tmp_path, "echo", runner=fake_cli(**kwargs))


async def test_uses_the_plan_without_tools_or_api_key(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-de-teste")
    calls = []
    response = await provider(tmp_path, calls=calls).generate_response("ficha", "mesa", 500)
    assert response.text == "Vamos." and response.provider == "claude-code"
    assert estimate_cost(response, tmp_path) == 0.0
    args, stdin, env = calls[-1]
    assert args[args.index("--tools") + 1] == "" and "--strict-mcp-config" in args
    assert args[args.index("--system-prompt") + 1] == "ficha"
    assert not any(k.startswith("ANTHROPIC") for k in env)
    assert json.loads(stdin)["message"]["content"] == [{"type": "text", "text": "mesa"}]


async def test_refuses_anything_that_would_be_billed(tmp_path):
    console = {"loggedIn": True, "authMethod": "console"}
    calls = []
    with pytest.raises(LLMError, match="plano"):
        await provider(tmp_path, status=console, calls=calls).generate_response("s", "u", 500)
    assert len(calls) == 1  # so o status; nenhuma chamada ao modelo
    with pytest.raises(LLMError, match="chave de API"):
        await provider(tmp_path, key_source="ANTHROPIC_API_KEY").generate_response("s", "u", 500)


async def test_structured_output_attachments_and_errors(tmp_path):
    calls = []
    result = {
        "type": "result",
        "is_error": False,
        "result": "",
        "structured_output": {"name": "Lyra"},
    }
    response = await provider(tmp_path, result=result, calls=calls).generate_response(
        "s", "u", 8000, json_schema={"type": "object"}, attachments=[Attachment("image/jpeg", b"x")]
    )
    assert json.loads(response.text) == {"name": "Lyra"}
    assert "--json-schema" in calls[-1][0]
    assert json.loads(calls[-1][1])["message"]["content"][0]["type"] == "image"

    limit = {"type": "result", "is_error": True, "result": "Limite do plano atingido"}
    with pytest.raises(LLMError, match="Limite do plano"):
        await provider(tmp_path, result=limit).generate_response("s", "u", 500)


async def test_stops_before_spending_paid_extra_usage(tmp_path):
    extra = [
        {"type": "rate_limit_event", "rate_limit_info": {"isUsingOverage": True, "resetsAt": 4e9}}
    ]
    calls = []
    chosen = provider(tmp_path, extra=extra, calls=calls)
    await chosen.generate_response("s", "u", 500)
    with pytest.raises(LLMError, match="uso extra"):
        await chosen.generate_response("s", "u", 500)
    assert len(calls) == 2  # status + uma unica chamada ao modelo


def test_provider_can_be_selected(env):
    chosen = create_provider(env, RuntimeSettings(llm_provider="claude-code"))
    assert chosen.get_provider_info() == {"provider": "claude-code", "model": "claude-haiku-5-5"}


@pytest.mark.parametrize(
    ("use_key", "api_works", "answered_by"),
    [(True, True, "anthropic"), (True, False, "ollama"), (False, True, "ollama")],
)
async def test_backup_order_is_plan_then_api_then_local(
    env, store, provider, use_key, api_works, answered_by
):
    used = []

    class Named(type(provider)):
        def __init__(self, name, works):
            super().__init__()
            self.name, self.works = name, works

        async def generate_response(self, *args, **kwargs):
            used.append(self.name)
            if not self.works:
                raise LLMError(f"{self.name} falhou.")
            response = await super().generate_response(*args, **kwargs)
            response.provider = self.name
            return response

    works = {"claude-code": False, "anthropic": api_works, "ollama": True}
    env.anthropic_api_key, env.ollama_model = "chave-de-teste", "qwen3:14b"
    runtime = RuntimeSettings(tts_engine="none", llm_provider="claude-code", fallback_api=use_key)
    manager = SessionManager(
        env,
        runtime,
        store,
        EventBus(),
        provider_factory=lambda e, r: Named(r.llm_provider, works[r.llm_provider]),
    )
    await manager.startup()
    await manager.start_session()
    manager.activate()
    await manager.wait_idle()
    assert used[0] == "claude-code" and used[-1] == answered_by
    assert ("anthropic" in used) is use_key
    assert ("paga" in manager.status["error"]) is (answered_by == "anthropic")
    await manager.shutdown()
