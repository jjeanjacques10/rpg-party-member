"""Levantar a mao: nas pausas, um modelo local avalia se o personagem tem algo a dizer.

Ele nunca fala sozinho: apenas avisa na tela. A pessoa decide se quer ouvir.
"""

from __future__ import annotations

import json
from typing import Any

from .character import Character
from .db import GameSession, Utterance

HAND_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["quer_falar", "assunto"],
    "properties": {"quer_falar": {"type": "boolean"}, "assunto": {"type": "string"}},
}

SYSTEM = """\
Você decide se {name}, personagem de um jogador numa mesa de RPG, deve PEDIR A PALAVRA agora. \
Interromper demais estraga o jogo: na dúvida, responda que não.

Responda quer_falar=true somente se, nas FALAS NOVAS, houver ao menos um destes:
- perigo para a party que ainda ninguém percebeu ou tratou;
- algo ligado aos objetivos, ao passado ou aos conhecimentos de {name};
- o grupo decidindo um caminho e {name}, pela personalidade, discordaria;
- uma pergunta ao grupo que ficou sem resposta.

Responda quer_falar=false para narração comum, conversa fora do jogo, regras, dados, comida, ou \
quando os outros já estão resolvendo. Em "assunto", diga em até 10 palavras sobre o que ele falaria.

## {name}
{sheet}"""


def build_prompts(
    character: Character, session: GameSession, older: list[Utterance], new: list[Utterance]
) -> tuple[str, str]:
    sheet = "\n\n".join(p for p in (character.personality, character.background) if p)
    lines = lambda rows: "\n".join(f"{u.speaker}: {u.content}" for u in rows) or "(nada)"  # noqa: E731
    user = (
        f"Cena atual: {session.situation or '(sem descrição)'}\n\n"
        f"Falas anteriores:\n{lines(older)}\n\nFALAS NOVAS:\n{lines(new)}\n\n"
        f"{character.name} deve pedir a palavra?"
    )
    return SYSTEM.format(name=character.name, sheet=sheet), user


def parse(text: str) -> str:
    """Assunto, se ele quer falar; vazio caso contrario (inclusive resposta invalida)."""
    try:
        data = json.loads(text)
        wants = data["quer_falar"] is True
        return (str(data["assunto"]).strip() or "quer comentar")[:120] if wants else ""
    except (ValueError, KeyError, TypeError):
        return ""
