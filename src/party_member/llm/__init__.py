from __future__ import annotations

from pathlib import Path

import yaml

from ..config import EnvSettings, RuntimeSettings
from .anthropic_provider import AnthropicProvider
from .base import LLMError, LLMProvider, LLMResponse
from .claude_code_provider import ClaudeCodeProvider
from .ollama_provider import OllamaProvider

__all__ = ["LLMError", "LLMProvider", "LLMResponse", "create_provider", "estimate_cost"]


def create_provider(env: EnvSettings, runtime: RuntimeSettings) -> LLMProvider:
    name = (runtime.llm_provider or env.llm_provider).lower()
    if name == "anthropic":
        return AnthropicProvider(
            model=runtime.llm_model or env.anthropic_model,
            api_key=env.anthropic_api_key,
            effort=env.anthropic_effort,
            cache_ttl=env.anthropic_cache_ttl,
        )
    if name == "claude-code":
        return ClaudeCodeProvider(
            model=runtime.llm_model or env.claude_code_model,
            workdir=env.data_dir / "claude-code",
            executable=env.claude_code_path,
            effort=env.anthropic_effort,
        )
    if name == "ollama":
        return OllamaProvider(runtime.llm_model or env.ollama_model, env.ollama_base_url)
    raise LLMError(f"Provider desconhecido: {name}")


def estimate_cost(response: LLMResponse, data_dir: Path, cache_ttl: str = "1h") -> float | None:
    """Custo em USD; 0 para modelos locais e None quando nao ha preco configurado."""
    if response.provider in ("ollama", "claude-code"):  # local, ou coberto pela assinatura
        return 0.0
    prices = yaml.safe_load((Path(__file__).parent / "pricing.yaml").read_text(encoding="utf-8"))
    override = data_dir / "pricing.yaml"
    if override.exists():
        prices.update(yaml.safe_load(override.read_text(encoding="utf-8")) or {})
    price = prices.get(response.model)
    if not price:
        return None
    write = price["cache_write_1h" if cache_ttl == "1h" else "cache_write_5m"]
    return (
        response.input_tokens * price["input"]
        + response.output_tokens * price["output"]
        + response.cache_read_tokens * price["cache_read"]
        + response.cache_write_tokens * write
    ) / 1_000_000
