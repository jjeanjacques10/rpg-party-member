"""Claude pelo plano do usuario (Pro/Max), usando a CLI oficial `claude -p`.

O uso sai dos limites da assinatura. Para nunca cair na cobranca da API, o processo filho recebe um
ambiente sem variaveis ANTHROPIC_* e o provider recusa qualquer login que nao seja o do plano.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from .base import Attachment, LLMError, LLMProvider, LLMResponse

# Somente o necessario: nada de chave de API nem variaveis de outra sessao do Claude Code.
_PASS_ENV = (
    "HOME", "USER", "LOGNAME", "PATH", "SHELL", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP",
    "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
    "NODE_EXTRA_CA_CERTS", "SYSTEMROOT", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PATHEXT",
)  # fmt: skip

Runner = Callable[[list[str], bytes, dict[str, str], Path, float], Awaitable[tuple[int, str, str]]]


def child_env(max_tokens: int | None = None) -> dict[str, str]:
    env = {key: os.environ[key] for key in _PASS_ENV if key in os.environ}
    if max_tokens:
        env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(max_tokens)
    return env


async def run_cli(
    args: list[str], stdin: bytes, env: dict[str, str], cwd: Path, limit_s: float
) -> tuple[int, str, str]:
    process = await asyncio.create_subprocess_exec(
        *args,
        env=env,
        cwd=cwd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(process.communicate(stdin), limit_s)
    except TimeoutError as error:
        raise LLMError("O Claude Code demorou demais para responder.") from error
    finally:  # cancelamento pelo usuario ou estouro de tempo: nao deixar processo solto
        if process.returncode is None:
            process.kill()
            await process.wait()
    return process.returncode or 0, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


class ClaudeCodeProvider(LLMProvider):
    name = "claude-code"
    supports_pdf = True

    def __init__(
        self,
        model: str,
        workdir: Path,
        executable: str = "claude",
        effort: str = "low",
        runner: Runner = run_cli,
    ):
        self.model = model
        self.effort = effort
        self.workdir = workdir  # pasta vazia: sem CLAUDE.md nem configuracoes de projeto
        self.executable = executable
        self._runner = runner
        self._plan = ""
        self._extra_usage_until = 0.0

    def _binary(self) -> str:
        found = shutil.which(self.executable)
        if not found:
            raise LLMError("Claude Code não encontrado. Instale a CLI `claude` e faça login.")
        return found

    async def _check_plan(self) -> str:
        """Garante que a CLI esta logada com a assinatura, e nao com uma conta paga por uso."""
        if self._plan:
            return self._plan
        self.workdir.mkdir(parents=True, exist_ok=True)
        _, out, _ = await self._runner(
            [self._binary(), "auth", "status", "--json"], b"", child_env(), self.workdir, 30.0
        )
        try:
            status = json.loads(out[out.index("{") :])
        except ValueError as error:
            raise LLMError("Não consegui verificar o login do Claude Code.") from error
        if not status.get("loggedIn") or status.get("authMethod") != "claude.ai":
            raise LLMError(
                "O Claude Code não está conectado com o seu plano. Rode `claude auth login` "
                "e entre com a conta do Claude (não a do Console)."
            )
        self._plan = str(status.get("subscriptionType") or "assinatura")
        return self._plan

    async def generate_response(
        self, system, user, max_tokens, json_schema=None, attachments=None
    ) -> LLMResponse:
        await self._check_plan()
        if time.time() < self._extra_usage_until:
            raise LLMError("O limite do plano acabou; não vou consumir uso extra pago.")
        args = [
            self._binary(), "-p",
            "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--model", self.model,
            "--system-prompt", system,
            "--tools", "",  # so conversa: nenhuma ferramenta, servidor MCP, skill ou configuracao
            "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
            "--no-session-persistence",
        ]  # fmt: skip
        if self.effort:
            args += ["--effort", self.effort]
        if json_schema:
            args += ["--json-schema", json.dumps(json_schema)]
        long_task = max_tokens > 3000
        code, out, err = await self._runner(
            args,
            self._message(user, attachments),
            child_env(max_tokens),
            self.workdir,
            180.0 if long_task else 60.0,
        )
        return self._parse(code, out, err, json_schema is not None)

    @staticmethod
    def _message(user: str, attachments: list[Attachment] | None) -> bytes:
        content: list[dict[str, Any]] = [
            {
                "type": "document" if a.media_type == "application/pdf" else "image",
                "source": {
                    "type": "base64",
                    "media_type": a.media_type,
                    "data": base64.standard_b64encode(a.data).decode("ascii"),
                },
            }
            for a in attachments or []
        ]
        content.append({"type": "text", "text": user})
        message = {"type": "user", "message": {"role": "user", "content": content}}
        return (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")

    def _parse(self, code: int, out: str, err: str, structured: bool) -> LLMResponse:
        events = []
        for line in out.splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
        init = next((e for e in events if e.get("subtype") == "init"), {})
        if init.get("apiKeySource", "none") != "none":
            raise LLMError(
                "O Claude Code usou uma chave de API em vez do plano; resposta recusada."
            )
        for event in events:  # "uso extra" da conta e cobrado por fora: parar ate o limite voltar
            limits = event.get("rate_limit_info") or {}
            if limits.get("isUsingOverage"):
                self._extra_usage_until = float(limits.get("resetsAt") or time.time() + 3600)
        result = next((e for e in events if e.get("type") == "result"), None)
        if result is None or result.get("is_error"):
            detail = (result or {}).get("result") or err.strip()[-200:] or f"código {code}"
            raise LLMError(f"Claude Code falhou: {detail}")
        if structured:
            data = result.get("structured_output")
            answer = json.dumps(data, ensure_ascii=False) if data is not None else ""
        else:
            answer = str(result.get("result") or "").strip()
        if not answer:
            raise LLMError("O Claude Code não devolveu texto.")
        usage = result.get("usage") or {}
        return LLMResponse(
            text=answer,
            provider=self.name,
            model=self.model,
            input_tokens=usage.get("input_tokens") or 0,
            output_tokens=usage.get("output_tokens") or 0,
            cache_read_tokens=usage.get("cache_read_input_tokens") or 0,
            cache_write_tokens=usage.get("cache_creation_input_tokens") or 0,
            stop_reason=str(result.get("stop_reason") or ""),
        )

    async def health_check(self) -> tuple[bool, str]:
        self._plan = ""
        try:
            plan = await self._check_plan()
        except LLMError as error:
            return False, str(error)
        return True, f"Claude Code pronto, pelo plano {plan} ({self.model})"

    async def estimate_tokens(self, system: str, user: str) -> int:
        return (len(system) + len(user)) // 4  # a CLI nao oferece contagem previa
