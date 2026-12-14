"""Separa da aventura a conversa fora do jogo. Nada e apagado: a fala so fica marcada e oculta."""

from __future__ import annotations

import json
import re
from typing import Any

from .activation import plain
from .db import Utterance

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["fora_do_jogo"],
    "properties": {"fora_do_jogo": {"type": "array", "items": {"type": "integer"}}},
}

SYSTEM = """\
Você filtra a transcrição de uma mesa de RPG presencial. Devolva os números das falas que, sem \
nenhuma dúvida, são assunto de fora do jogo. O texto vem de um microfone, é picotado e tem erros: \
uma frase estranha ou incompleta quase sempre é da aventura mal transcrita.

FORA DO JOGO, somente: pedir ou comentar comida e bebida; telefone, mensagens e campainha; \
trabalho, escola, saúde, agenda e outros assuntos da vida real dos jogadores; notícias, memes e \
política; e ruído sem conteúdo ("obrigado", "tchau, tchau").

NUNCA marque: números, dados, resultados e modificadores; turnos, rodadas e iniciativa; regras \
discutidas durante o jogo; monstros, inimigos, personagens e lugares; ações, planos e falas; \
brincadeiras sobre o que está acontecendo na história.

Na dúvida, NÃO marque. Devolver uma lista vazia é uma ótima resposta."""

# Rede de seguranca: fala com cara de jogo nunca e ocultada, diga o modelo o que disser.
_GAME_WORDS = re.compile(
    r"\d|\b(um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|quatorze|"
    r"catorze|quinze|dezesseis|dezessete|dezoito|dezenove|vinte)\b.*\b(mais|menos|dano|dado)\b|"
    r"\b(dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|quatorze|catorze|"
    r"quinze|dezesseis|dezessete|dezoito|dezenove|vinte)\b|"
    r"\b(dado|dados|d20|turno|rodada|iniciativa|ataque|atac\w*|acert\w*|erra\w*|dano|vida|"
    r"modificador|teste|salvaguarda|vantagem|magia|feitico|mestre|personagem|monstro|bicho\w*|"
    r"inimigo\w*|cultista\w*|criatura\w*|arma|espada|machado|arco|flecha|porta|caverna|tesouro|"
    r"ouro|pocao|aventura|nivel|classe|armadura|pontos?)\b"
)


# Frases que o Whisper inventa em cima de ruido; sozinhas nao dizem nada sobre a aventura.
_GHOSTS = re.compile(
    r"(?:obrigad[oa]|tchau(?: tchau)*|obrigad[oa] por assistir(?:em)?|ate a proxima|"
    r"inscreva se no canal|legendas? (?:pela|por) .*|.*amara org.*)"
)


def is_ghost(text: str) -> bool:
    return bool(_GHOSTS.fullmatch(" ".join(re.findall(r"\w+", plain(text)))))


def looks_like_game(text: str) -> bool:
    return bool(_GAME_WORDS.search(plain(text)))


def build_prompt(lines: list[Utterance], context: list[Utterance]) -> str:
    before = "\n".join(f"{u.speaker}: {u.content}" for u in context) or "(nada)"
    numbered = "\n".join(f"{i}. {u.speaker}: {u.content}" for i, u in enumerate(lines, 1))
    return (
        f"Falas anteriores, só para contexto:\n{before}\n\nFalas a classificar:\n{numbered}\n\n"
        "Quais números estão fora do jogo?"
    )


def parse(text: str, lines: list[Utterance]) -> list[int]:
    """Ids das falas fora do jogo; resposta invalida ou fala com cara de jogo nao marcam."""
    try:
        numbers = json.loads(text)["fora_do_jogo"]
        return [
            row.id
            for i, row in enumerate(lines, 1)
            if row.id
            and i in {n for n in numbers if isinstance(n, int)}
            and not looks_like_game(row.content)
        ]
    except (ValueError, KeyError, TypeError):
        return []
