import asyncio
import json

from party_member import initiative

YES = json.dumps({"quer_falar": True, "assunto": "o símbolo do irmão"})
NO = json.dumps({"quer_falar": False, "assunto": ""})


def enable(manager, provider, **changes):
    settings = {"raise_hand": True, "hand_pause_s": 0.05, "hand_interval_s": 0, "hand_min_lines": 2}
    manager.runtime = manager.runtime.model_copy(update=settings | changes)
    manager._provider_factory = lambda env, runtime: provider


async def talk(manager, *lines):
    for line in lines:
        await manager.hear(line)
    await asyncio.sleep(0.2)


def test_invalid_answers_never_raise_the_hand():
    for text in ("", "talvez", "{}", '{"quer_falar": "sim", "assunto": "x"}', NO):
        assert initiative.parse(text) == ""
    assert initiative.parse(YES) == "o símbolo do irmão"


async def test_disabled_by_default(manager, provider):
    await talk(manager, "Há um medalhão no chão.", "Vamos embora.", "Sigam.")
    assert provider.calls == []


async def test_raises_after_a_pause_without_speaking_then_talks_when_accepted(
    manager, provider, store
):
    provider.text = YES
    enable(manager, provider)
    await talk(manager, "Há metade de um medalhão no chão.")
    assert provider.calls == []  # poucas falas
    await talk(manager, "Deixa isso aí e vamos embora.")
    assert manager.hand == "o símbolo do irmão" == manager.state()["hand"]
    assert not manager.busy and store.usage()["interactions"] == 0
    assert all(u.source != "character" for u in store.recent_utterances(manager.session_id, 10))

    provider.text = "Esperem! Esse medalhão é do meu irmão."
    manager.activate()
    await manager.wait_idle()
    assert (
        "levantou a mão" in provider.calls[-1][1] and "o símbolo do irmão" in provider.calls[-1][1]
    )
    assert manager.hand == "" and store.usage()["interactions"] == 1


async def test_stays_quiet_waits_the_interval_and_can_be_dismissed(manager, provider):
    provider.text = NO
    enable(manager, provider, hand_interval_s=60)
    await talk(manager, "Alguém quer pizza?", "Quero de queijo.")
    await talk(manager, "Eu também.", "Pede duas.")
    assert manager.hand == "" and len(provider.calls) == 1  # respeita o intervalo

    provider.text = YES
    manager._hand_checked_at = float("-inf")
    await talk(manager, "O teto está cedendo.", "Ninguém viu ainda.")
    assert manager.hand
    manager.drop_hand()
    assert manager.hand == ""


async def test_hand_goes_down_when_the_table_moves_on(manager, provider):
    provider.text = YES
    enable(manager, provider)
    await talk(manager, "Uma porta.", "Um símbolo.")
    assert manager.hand
    for i in range(8):
        await manager.hear(f"Outro assunto {i}.")
    assert manager.hand == ""
