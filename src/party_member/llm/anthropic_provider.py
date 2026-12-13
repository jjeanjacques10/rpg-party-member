"""Claude via SDK oficial, com prompt caching da ficha."""

from __future__ import annotations

import base64
from typing import Any

import anthropic

from .base import Attachment, LLMError, LLMProvider, LLMResponse

# Modelos para os quais a API aceita `fallbacks="default"` (reprocessa recusas noutro modelo).
_FALLBACK_MODELS = {
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-fable-5-2",
    "claude-fable-5-1",
    "claude-sonnet-5-5",
}
_NO_EFFORT_PREFIXES = ("claude-haiku-4", "claude-sonnet-4-5")


def _explain(error: Exception) -> str:
    if isinstance(error, anthropic.AuthenticationError):
        return "Chave da Anthropic inválida."
    if isinstance(error, anthropic.NotFoundError):
        return "Modelo da Anthropic não encontrado. Confira ANTHROPIC_MODEL."
    if isinstance(error, anthropic.RateLimitError):
        return "Limite de uso da API atingido. Tente de novo em instantes."
    if isinstance(error, anthropic.APIStatusError):
        return f"Erro da API da Anthropic ({error.status_code}): {error.message}"
    if isinstance(error, anthropic.APIConnectionError):
        return "Sem conexão com a API da Anthropic."
    if "authentication" in str(error).lower():
        return "Sem credenciais da Anthropic: defina ANTHROPIC_API_KEY no .env ou rode `ant auth login`."
    return f"Falha ao consultar a Anthropic ({type(error).__name__})."


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    supports_pdf = True

    def __init__(
        self,
        model: str,
        api_key: str = "",
        effort: str = "low",
        cache_ttl: str = "1h",
        client: Any = None,
    ):
        self.model = model
        self.effort = effort
        self.cache_ttl = cache_ttl
        # Sem chave explicita o SDK procura ANTHROPIC_API_KEY ou o perfil do `ant auth login`.
        self.client = client or anthropic.AsyncAnthropic(api_key=api_key or None, timeout=45.0)

    def _system(self, system: str) -> Any:
        cache: dict[str, str] = {"type": "ephemeral"}
        if self.cache_ttl == "1h":
            cache["ttl"] = "1h"
        return [{"type": "text", "text": system, "cache_control": cache}]

    @staticmethod
    def _content(user: str, attachments: list[Attachment] | None) -> Any:
        if not attachments:
            return user
        blocks: list[dict[str, Any]] = [
            {
                "type": "document" if a.media_type == "application/pdf" else "image",
                "source": {
                    "type": "base64",
                    "media_type": a.media_type,
                    "data": base64.standard_b64encode(a.data).decode("ascii"),
                },
            }
            for a in attachments
        ]
        return [*blocks, {"type": "text", "text": user}]

    async def generate_response(
        self, system, user, max_tokens, json_schema=None, attachments=None
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": self._system(system),
            "messages": [{"role": "user", "content": self._content(user, attachments)}],
        }
        if max_tokens > 3000:  # importar ficha e resumir demoram mais que uma fala
            kwargs["timeout"] = 180.0
        output_config: dict[str, Any] = {}
        if self.effort and not self.model.startswith(_NO_EFFORT_PREFIXES):
            output_config["effort"] = self.effort
        if json_schema:
            output_config["format"] = {"type": "json_schema", "schema": json_schema}
        if output_config:
            kwargs["output_config"] = output_config
        try:
            if self.model in _FALLBACK_MODELS:
                response = await self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
                )
            else:
                response = await self.client.messages.create(**kwargs)
        except Exception as error:  # o SDK tambem levanta TypeError sem credenciais
            raise LLMError(_explain(error)) from error

        if response.stop_reason == "refusal":
            raise LLMError("O modelo recusou este pedido.")
        answer = "".join(b.text for b in response.content if b.type == "text").strip()
        if not answer:
            raise LLMError("Resposta vazia. Aumente o limite de tokens de saída nas configurações.")
        usage = response.usage
        return LLMResponse(
            text=answer,
            provider=self.name,
            model=response.model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_read_tokens=usage.cache_read_input_tokens or 0,
            cache_write_tokens=usage.cache_creation_input_tokens or 0,
            stop_reason=response.stop_reason or "",
        )

    async def health_check(self) -> tuple[bool, str]:
        try:
            await self.client.models.retrieve(self.model)  # nao consome tokens
        except Exception as error:
            return False, _explain(error)
        return True, f"Anthropic pronta ({self.model})"

    async def estimate_tokens(self, system: str, user: str) -> int:
        try:
            count = await self.client.messages.count_tokens(
                model=self.model,
                system=self._system(system),
                messages=[{"role": "user", "content": user}],
            )
        except Exception as error:
            raise LLMError(_explain(error)) from error
        return count.input_tokens
