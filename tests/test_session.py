import asyncio

from party_member.llm import LLMError

SUMMARY = (
    '{"summary": "A party entrou na mina.", "location": "Mina", "pending": "", "memories": '
    '[{"scope": "long", "category": "clue", "title": "Marcas", "content": "Marcas na parede", '
    '"importance": 3}]}'
)


async def test_passive_listening_never_calls_the_llm(manager, provider, store):
    for text in ["O mestre descreve a caverna.", "O Thorin está ferido.", "Vamos acampar aqui."]:
        await manager.hear(text)
    await manager.wait_idle()
    assert provider.calls == []
    assert store.usage()["segments"] == 3
    assert store.usage()["interactions"] == 0


async def test_wake_word_builds_context_and_answers(manager, provider, store):
    await manager.hear("Há um símbolo anão gravado na porta.")
    await manager.hear("Thorin, você conhece esse símbolo?")
    await manager.wait_idle()
    system, user = provider.calls[0]
    assert "Thorin" in system and "Desconfiado" in system and "Machado" in system
    assert "símbolo anão gravado" in user and "você conhece esse símbolo?" in user
    last = store.recent_utterances(manager.session_id, 1)[0]
    assert last.source == "character" and last.content == "Eu vou na frente."
    assert store.usage()["interactions"] == 1


async def test_bare_name_waits_for_the_question(manager, provider):
    await manager.hear("Thorin!")
    await manager.hear("Qual é o seu plano?")
    await manager.wait_idle()
    assert len(provider.calls) == 1
    assert "Thorin! Qual é o seu plano?" in provider.calls[0][1]


async def test_out_of_scene_speech_stays_unknown(manager, provider):
    manager.perceiving = False
    await manager.hear("O vilão esconde a chave sob o altar.")
    await manager.hear("Thorin, o que você acha?")
    manager.perceiving = True
    await manager.wait_idle()
    assert provider.calls == []
    manager.activate()
    await manager.wait_idle()
    assert "altar" not in provider.calls[0][1]


async def test_cancel_aborts_a_slow_llm_call(manager, provider, store):
    async def slow(*args, **kwargs):
        await asyncio.sleep(30)

    provider.generate_response = slow
    manager.activate()
    await asyncio.sleep(0.05)
    await manager.hear("A mesa continua conversando.")  # nao bloqueia a escuta
    assert manager.busy
    await asyncio.wait_for(manager.cancel(), 1)
    assert not manager.busy and manager.status["llm"] == "idle"
    assert store.usage()["interactions"] == 0


async def test_llm_errors_are_reported_not_raised(manager, provider):
    async def fail(*args, **kwargs):
        raise LLMError("sem credito")

    provider.generate_response = fail
    manager.activate()
    await manager.wait_idle()
    assert manager.status["error"] == "sem credito"


async def test_summary_is_opt_in(manager, provider, store):
    await manager.hear("Vocês entram na mina e veem marcas.")
    await manager.end_session(summarize=False)
    assert provider.calls == []
    await manager.start_session()
    await manager.hear("Vocês examinam as marcas.")
    provider.text = SUMMARY
    session_id = manager.session_id
    assert await manager.end_session(summarize=True) == ""
    assert store.get_session(session_id).summary == "A party entrou na mina."
    assert store.list_memories("thorin", "marcas")
