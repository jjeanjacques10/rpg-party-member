"""Detecta, localmente, se uma fala CHAMA o personagem ou apenas o menciona."""

from __future__ import annotations

import re
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from rapidfuzz import fuzz

_INTERJECTIONS = set(
    "e ei hey o oh ah eh ai entao ok bom mas olha opa beleza certo ta agora voce tu so fala diz".split()
)
_ARTICLES = set("o a os as do da dos das de no na pro pra ao aos com que pelo pela".split())
# Inicio de frase dirigido ao personagem, mesmo sem virgula na transcricao.
_DIRECTED_STRONG = re.compile(
    r"^(o que|oque|qual|quais|como|onde|quem|quando|por que|porque|voce|vc|tu|me |seu|sua|"
    r"e agora|e ai|fala|diz|responde|conta|vamos)\b"
)
# Verbos que so contam quando a frase e uma pergunta ("Thorin sabe ler runas?").
_DIRECTED_QUESTION = re.compile(
    r"^(sabe|conhece|tem|pode|consegue|quer|vai|acha|viu|lembra|ta|esta)\b"
)
# O mestre anunciando a vez: a frase precisa COMECAR assim (nao vale "depois e a vez do...").
_OPENERS = r"^(?:(?:e|entao|beleza|ok|bom|ai|certo|pronto|muito bem|agora) )*"
_TURN_BEFORE = re.compile(_OPENERS + r"(?:(?:a )?(?:vez|turno) d[oea]|agora (?:e )?[oa])$")
_TURN_AFTER = re.compile(r"^(?:age|joga|comeca|vai)(?: agora)?$|^(?:e a sua vez|sua vez)$")
_DIRECTED_BEFORE = re.compile(
    r"\b(voce|vc|seu|sua|o que|qual|e agora|me diz|me fala|responde|acha|sugere|ne)\b"
)


@dataclass(frozen=True)
class Detection:
    activated: bool
    confidence: float
    matched: str = ""
    bare: bool = False  # so o nome: a pergunta provavelmente vem na proxima fala
    reason: str = ""


def plain(text: str) -> str:
    """Minusculas e sem acentos."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def phonetic(word: str) -> str:
    """Aproxima grafias que o Whisper costuma alternar (Thorin/Torim/Tórin)."""
    word = plain(word)
    for old, new in (("th", "t"), ("ph", "f"), ("y", "i"), ("k", "c"), ("w", "u")):
        word = word.replace(old, new)
    if word.endswith("m"):
        word = word[:-1] + "n"
    return re.sub(r"(.)\1+", r"\1", word)


class ActivationDetector:
    def __init__(
        self,
        wake_words: list[str],
        min_confidence: float = 0.7,
        fuzziness: float = 84,
        cooldown_s: float = 8.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.wake_words = [w for w in wake_words if w.strip()]
        self.min_confidence = min_confidence
        self.fuzziness = fuzziness
        self.cooldown_s = cooldown_s
        self._clock = clock
        self._last = float("-inf")

    def detect(self, text: str) -> Detection:
        """Analisa uma fala e aplica o intervalo minimo entre ativacoes."""
        result = self.analyze(text)
        if not result.activated:
            return result
        if self._clock() - self._last < self.cooldown_s:
            return Detection(False, result.confidence, result.matched, reason="chamada duplicada")
        self._last = self._clock()
        return result

    def analyze(self, text: str) -> Detection:
        tokens = re.findall(r"\w+|[,.!?;:…-]", plain(text))
        best = Detection(False, 0.0, reason="nome nao citado")
        for wake in self.wake_words:
            parts = re.findall(r"\w+", plain(wake))
            if not parts:
                continue
            target = " ".join(phonetic(p) for p in parts)
            for i in range(len(tokens) - len(parts) + 1):
                window = tokens[i : i + len(parts)]
                if not all(t[0].isalnum() for t in window):
                    continue
                score = fuzz.ratio(" ".join(phonetic(t) for t in window), target)
                if score < self.fuzziness:
                    continue
                confidence, bare, reason = self._classify(tokens, i, i + len(parts))
                confidence *= 1.0 if score >= 99 else 0.93
                if confidence > best.confidence:
                    best = Detection(
                        confidence >= self.min_confidence,
                        round(confidence, 3),
                        " ".join(window),
                        bare,
                        reason,
                    )
        return best

    @staticmethod
    def _classify(tokens: list[str], start: int, end: int) -> tuple[float, bool, str]:
        before_all = tokens[:start]
        after = tokens[end:]
        question = "?" in tokens

        clause: list[str] = []  # palavras desde a ultima pontuacao antes do nome
        for token in reversed(before_all):
            if not token[0].isalnum():
                break
            clause.insert(0, token)
        previous = tokens[start - 1] if start else ""
        words_before = [t for t in before_all if t[0].isalnum()]
        words_after = [t for t in after if t[0].isalnum()]
        after_text = " ".join(words_after)
        comma_after = bool(after) and not after[0][0].isalnum()
        only_fillers = all(w in _INTERJECTIONS for w in words_before)

        directed = bool(_DIRECTED_STRONG.match(after_text)) or (
            question and bool(_DIRECTED_QUESTION.match(after_text))
        )

        next_mark = next((i for i, t in enumerate(after) if not t[0].isalnum()), len(after))
        rest = " ".join(after[:next_mark])  # o restante da mesma oracao
        announced = " ".join(clause)
        if (_TURN_BEFORE.match(announced) and rest in ("", "agora")) or (
            _TURN_AFTER.match(rest)
            and ("agora" in rest or "vez" in rest)
            and previous in ("", "o", "a")
        ):
            return 0.85, False, "anunciaram a vez do personagem"

        if previous in _ARTICLES and not (
            previous == "o" and len(clause) == 1 and not words_before[:-1]
        ):
            # "o machado do Thorin", "pergunta pro Thorin"; excecao: "E o Thorin, o que faz?"
            opener = [w for w in words_before[:-1] if w not in _INTERJECTIONS]
            if previous == "o" and not opener and comma_after and question:
                return 0.8, False, "pergunta direcionada com artigo"
            return 0.2, False, "mencao em terceira pessoa"
        if previous == "o" and clause == ["o"]:
            # "o Thorin ..." no inicio e narracao, salvo "E o Thorin, o que faz?"
            if comma_after and question:
                return 0.8, False, "pergunta direcionada com artigo"
            return 0.2, False, "mencao em terceira pessoa"

        if only_fillers and not words_after:
            return 0.9, True, "chamado pelo nome"
        if only_fillers:
            if directed:
                return 0.95, False, "vocativo seguido de pergunta"
            if comma_after:
                return 0.9, False, "vocativo no inicio"
            return 0.4, False, "nome como sujeito da frase"

        if previous and not previous[0].isalnum():  # virgula ou ponto antes do nome
            if not words_after:
                return (0.95 if question else 0.8), False, "vocativo no final"
            if directed or comma_after:
                return 0.85, False, "vocativo no meio"
            return 0.45, False, "nome inicia nova frase"
        if not words_after and (question or _DIRECTED_BEFORE.search(" ".join(words_before))):
            return 0.85, False, "vocativo no final"
        if directed and question:
            return 0.75, False, "pergunta apos o nome"
        return 0.3, False, "mencao casual"
