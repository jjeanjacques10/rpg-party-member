import pytest

from party_member.activation import ActivationDetector


def detector(**kwargs):
    return ActivationDetector(["Thorin"], cooldown_s=0, **kwargs)


@pytest.mark.parametrize(
    "text",
    [
        "Thorin, o que você acha?",
        "Thorin, você conhece esse símbolo?",
        "Thorin qual é seu plano",
        "Thorin, o que vamos fazer?",
        "O que você acha, Thorin?",
        "o que voce acha thorin",
        "E você, Thorin?",
        "Ei, Thorin! Olha isso.",
        "E o Thorin, o que faz?",
        "Torim, o que você acha?",
        "Tórin, me ajuda aqui.",
        "Beleza. Thorin, é a sua vez.",
        "Thorin sabe ler runas?",
        "Thorin!",
    ],
)
def test_direct_calls_activate(text):
    assert detector().analyze(text).activated, detector().analyze(text)


@pytest.mark.parametrize(
    "text",
    [
        "O Thorin atacou o goblin.",
        "O machado do Thorin está brilhando.",
        "Eu dou a poção pro Thorin.",
        "Vou perguntar pro Thorin o que ele acha.",
        "Thorin está ferido e caiu no chão.",
        "Eu acho que o Thorin deveria ir na frente.",
        "Ontem o Thorin sabe o que fez.",
        "Vamos subir a torre antes do anoitecer.",
        "O que vocês acham disso?",
    ],
)
def test_casual_mentions_do_not_activate(text):
    assert not detector().analyze(text).activated, detector().analyze(text)


@pytest.mark.parametrize(
    "text",
    [
        "É a vez do Thorin.",
        "Agora é a vez do Thorin",
        "Beleza, agora é o Thorin.",
        "Vez do Thorin!",
        "O Thorin age agora.",
        "Turno do Thorin.",
    ],
)
def test_announcing_the_turn_calls_the_character(text):
    assert detector().analyze(text).activated, detector().analyze(text)


@pytest.mark.parametrize(
    "text",
    [
        "Depois é a vez do Thorin.",
        "Na próxima rodada é a vez do Thorin.",
        "Foi a vez do Thorin.",
        "Quando for a vez do Thorin a gente vê.",
        "Agora é o Thorin que está ferido.",
        "O Thorin age agora como um louco.",
    ],
)
def test_talking_about_the_turn_does_not_call(text):
    assert not detector().analyze(text).activated, detector().analyze(text)


def test_bare_name_is_flagged_for_followup():
    assert detector().analyze("Thorin?").bare
    assert not detector().analyze("Thorin, o que acha?").bare


def test_duplicate_calls_are_suppressed():
    now = [0.0]
    d = ActivationDetector(["Thorin"], cooldown_s=8, clock=lambda: now[0])
    assert d.detect("Thorin, o que você acha?").activated
    now[0] = 3
    assert d.detect("Thorin, o que você acha?").reason == "chamada duplicada"
    now[0] = 12
    assert d.detect("Thorin, o que você acha?").activated


def test_custom_wake_words_and_confidence():
    assert ActivationDetector(["anão"]).analyze("Anão, qual é o plano?").activated
    assert not ActivationDetector(["Thorin"], min_confidence=0.99).analyze("Thorin!").activated
