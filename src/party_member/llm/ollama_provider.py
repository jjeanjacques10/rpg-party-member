"""Modelos locais via cliente oficial do Ollama (funciona sem internet)."""

from __future__ import annotations

from typing import Any

import ollama

from .base import LLMError, LLMProvider, LLMResponse


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, model: str, base_url: str = "http://localhost:11434", client: Any = None):
        self.model = model
        self.client = client or ollama.AsyncClient(host=base_url, timeout=600.0)

    async def generate_response(
        self, system, user, max_tokens, json_schema=None, attachments=None
    ) -> LLMResponse:
        if not self.model:
            raise LLMError("Defina OLLAMA_MODEL no .env ou o modelo nas configurações.")
        if attachments:
            raise LLMError("Leitura de imagens só é feita com o Claude (provider Anthropic).")
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "options": {"num_predict": max_tokens, "num_ctx": 16384 if max_tokens > 3000 else 8192},
            "keep_alive": "30m",  # evita recarregar o modelo a cada chamada na mesa
            # gpt-oss nao desliga o raciocinio; os demais respondem mais rapido sem ele.
            "think": "low" if self.model.startswith("gpt-oss") else False,
        }
        if json_schema:
            kwargs["format"] = json_schema
        try:
            response = await self.client.chat(**kwargs)
        except Exception as error:
            raise LLMError(f"Falha no Ollama: {error}") from error
        answer = (response.message.content or "").strip()
        if not answer:
            raise LLMError("O modelo local não gerou texto. Aumente o limite de tokens de saída.")
        return LLMResponse(
            text=answer,
            provider=self.name,
            model=self.model,
            input_tokens=response.prompt_eval_count or 0,
            output_tokens=response.eval_count or 0,
            stop_reason=response.done_reason or "",
        )

    async def health_check(self) -> tuple[bool, str]:
        try:
            listing = await self.client.list()
        except Exception:
            return False, "Ollama não está respondendo. Rode `ollama serve`."
        names = {m.model for m in listing.models}
        if self.model in names or f"{self.model}:latest" in names:
            return True, f"Ollama pronto ({self.model})"
        return False, f"Modelo '{self.model}' não instalado (ollama pull {self.model})."

    async def estimate_tokens(self, system: str, user: str) -> int:
        return (len(system) + len(user)) // 4  # o Ollama nao expoe contagem previa
