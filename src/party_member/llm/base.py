"""Contrato comum dos provedores de LLM; a logica do personagem so conhece esta interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


class LLMError(RuntimeError):
    """Erro com mensagem pronta para mostrar ao usuario (sem segredos)."""


@dataclass
class Attachment:
    """Arquivo enviado junto do texto (foto ou PDF de uma ficha)."""

    media_type: str
    data: bytes


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    stop_reason: str = ""


class LLMProvider(ABC):
    name: str
    model: str
    supports_pdf = False

    @abstractmethod
    async def generate_response(
        self,
        system: str,
        user: str,
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
        attachments: list[Attachment] | None = None,
    ) -> LLMResponse: ...

    @abstractmethod
    async def health_check(self) -> tuple[bool, str]: ...

    @abstractmethod
    async def estimate_tokens(self, system: str, user: str) -> int: ...

    def get_provider_info(self) -> dict[str, str]:
        return {"provider": self.name, "model": self.model}
