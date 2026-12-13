import pytest

from party_member.character import load_character
from party_member.context import ContextInput, build_system_prompt, build_user_prompt
from party_member.db import GameSession, Memory, Utterance, open_database
from party_member.memory import CampaignStore, fts_query


def test_character_sheet_loads_all_files(env):
    thorin = load_character(env.characters_dir, "thorin")
    assert thorin.name == "Thorin"
    assert thorin.sheet["attributes"]["força"] == 18
    assert any("Machado" in item for item in thorin.sheet["inventory"])
    assert "Desconfiado" in thorin.personality
    assert "Durin" in thorin.background
    assert thorin.seed_memories


def test_sheet_is_system_agnostic(env):
    folder = env.characters_dir / "nyx"
    folder.mkdir()
    (folder / "character.yaml").write_text(
        "name: Nyx\nsistema: cyberpunk\nimplantes: [olho otico]\n", encoding="utf-8"
    )
    nyx = load_character(env.characters_dir, "nyx")
    assert "implantes" in build_system_prompt(nyx)
    with pytest.raises(FileNotFoundError):
        load_character(env.characters_dir, "../thorin")


def test_fts_query_is_safe():
    assert fts_query('o "dragão" AND (NEAR) * -') == '"dragão" OR "and" OR "near"'
    assert fts_query("o que é") == ""


def test_retrieval_only_returns_character_knowledge(store):
    store.add_memory(Memory(character="thorin", title="Símbolo anão", content="visto em Pedravale"))
    store.add_memory(
        Memory(
            character="thorin",
            title="Símbolo do vilão",
            content="o prefeito trai a party",
            knowledge="unknown",
            importance=5,
        )
    )
    store.add_memory(
        Memory(character="thorin", title="Símbolo falso", content="spoiler", knowledge="player")
    )
    found = store.relevant_memories("thorin", "conhece esse simbolo?", None)
    assert [m.title for m in found] == ["Símbolo anão"]  # acento nao importa
    assert len(store.list_memories("thorin", "símbolo")) == 3  # o usuario ve tudo


def test_memory_edit_and_delete_update_the_index(store):
    row = store.add_memory(Memory(character="thorin", title="Ponte", content="ponte quebrada"))
    store.update_memory(row.id, {"content": "tunel inundado"})
    assert not store.list_memories("thorin", "quebrada")
    assert store.list_memories("thorin", "inundado")
    store.delete_memory(row.id)
    assert not store.list_memories("thorin", "inundado")


def test_campaign_survives_restart_and_session_delete(env):
    path = env.data_dir / "c.db"
    store = CampaignStore(open_database(path))
    first = store.open_session("thorin")
    store.update_session(first.id, {"location": "Mina de Pedravale"})
    store.add_utterance(Utterance(session_id=first.id, content="Há um dragão na mina"))
    store.end_session(first.id)

    reopened = CampaignStore(open_database(path))
    second = reopened.open_session("thorin")
    assert second.id != first.id and second.location == "Mina de Pedravale"
    assert reopened.search_utterances("thorin", "dragão", set())

    reopened.delete_session(first.id)
    assert not reopened.search_utterances("thorin", "dragão", set())
    assert reopened.get_session(first.id) is None


def test_seed_memories_are_imported_once(env, store):
    thorin = load_character(env.characters_dir, "thorin")
    store.seed_memories("thorin", thorin.seed_memories)
    store.seed_memories("thorin", thorin.seed_memories)
    assert len(store.list_memories("thorin")) == len(thorin.seed_memories)


def test_context_respects_limit_and_keeps_newest(env):
    thorin = load_character(env.characters_dir, "thorin")
    recent = [Utterance(session_id=1, content=f"fala numero {i} " + "x" * 80) for i in range(200)]
    data = ContextInput(
        session=GameSession(character="thorin", location="Mina"),
        memories=[Memory(character="thorin", title="t", content="y" * 100) for _ in range(50)],
        older=[],
        recent=recent,
        question="Thorin, e agora?",
        trigger="wake",
    )
    prompt = build_user_prompt(data, thorin, 3000)
    assert len(prompt) < 3500
    assert "fala numero 199" in prompt and "fala numero 0 " not in prompt
    assert "Local: Mina" in prompt and "Thorin, e agora?" in prompt
