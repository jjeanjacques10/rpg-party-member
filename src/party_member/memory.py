"""Repositorio da campanha: persistencia e recuperacao por relevancia (FTS5/BM25)."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import Engine, text
from sqlmodel import Session, col, delete, select

from .db import (
    CharacterState,
    Chronicle,
    Counter,
    GameSession,
    Interaction,
    Memory,
    Participant,
    Story,
    Utterance,
    now,
)

_STOPWORDS = set(
    """a o as os um uma uns umas de do da dos das em no na nos nas por para pra pro com sem sob
    que se e ou mas como quando onde qual quais quem porque pois ja nao não sim so só eu voce você
    vc tu ele ela eles elas nos nós isso isto esse essa este esta aquele aquela meu minha seu sua
    ser estar ter haver foi era sao são esta está tem tinha vai vou vamos faz fazer acha acho
    muito mais menos bem tambem também entao então ai aí la lá aqui agora depois antes""".split()
)


def fts_query(text_: str, limit: int = 16) -> str:
    """Transforma texto livre numa consulta FTS5 segura (termos entre aspas, unidos por OR)."""
    seen: dict[str, None] = {}
    for word in re.findall(r"\w+", text_.lower()):
        if len(word) > 2 and word not in _STOPWORDS:
            seen.setdefault(word, None)
    words = list(seen)[-limit:]
    return " OR ".join(f'"{w}"' for w in words)


class CampaignStore:
    def __init__(self, engine: Engine):
        self.engine = engine

    def _db(self) -> Session:
        return Session(self.engine, expire_on_commit=False)

    def _add(self, row):
        with self._db() as db:
            db.add(row)
            db.commit()
        return row

    def _update(self, model, row_id: int, changes: dict[str, Any]):
        with self._db() as db:
            row = db.get(model, row_id)
            if row is None:
                raise KeyError(row_id)
            for key, value in changes.items():
                setattr(row, key, value)
            db.add(row)
            db.commit()
        return row

    # --- sessoes -----------------------------------------------------------
    def open_session(self, character: str) -> GameSession:
        """Retoma a sessao ainda aberta do personagem ou cria uma nova."""
        with self._db() as db:
            current = db.exec(
                select(GameSession)
                .where(GameSession.character == character, col(GameSession.ended_at).is_(None))
                .order_by(col(GameSession.id).desc())
            ).first()
            if current:
                return current
            previous = db.exec(
                select(GameSession)
                .where(GameSession.character == character)
                .order_by(col(GameSession.id).desc())
            ).first()
        fresh = GameSession(character=character)
        if previous:  # a party continua onde parou
            fresh.location, fresh.npcs, fresh.pending = (
                previous.location,
                previous.npcs,
                previous.pending,
            )
            fresh.situation = previous.situation
        return self._add(fresh)

    def get_session(self, session_id: int) -> GameSession | None:
        with self._db() as db:
            return db.get(GameSession, session_id)

    def list_sessions(self, character: str) -> list[GameSession]:
        with self._db() as db:
            query = select(GameSession).where(GameSession.character == character)
            return list(db.exec(query.order_by(col(GameSession.id).desc())))

    def update_session(self, session_id: int, changes: dict[str, Any]) -> GameSession:
        return self._update(GameSession, session_id, changes)

    def end_session(self, session_id: int) -> GameSession:
        return self._update(GameSession, session_id, {"ended_at": now()})

    def delete_session(self, session_id: int) -> None:
        """Apaga transcricao, memorias, respostas e a propria sessao."""
        with self._db() as db:
            for model in (Utterance, Memory, Interaction, Chronicle):
                db.exec(delete(model).where(col(model.session_id) == session_id))
            db.exec(delete(GameSession).where(col(GameSession.id) == session_id))
            db.commit()

    # --- transcricao -------------------------------------------------------
    def add_utterance(self, row: Utterance) -> Utterance:
        return self._add(row)

    def update_utterance(self, row_id: int, changes: dict[str, Any]) -> Utterance:
        return self._update(Utterance, row_id, changes)

    def delete_utterance(self, row_id: int) -> None:
        with self._db() as db:
            db.exec(delete(Utterance).where(col(Utterance.id) == row_id))
            db.commit()

    def recent_utterances(
        self, session_id: int, limit: int, perceived_only: bool = False
    ) -> list[Utterance]:
        query = select(Utterance).where(Utterance.session_id == session_id)
        if perceived_only:
            # o que o personagem leva em conta: presenciado e parte da aventura
            query = query.where(
                col(Utterance.perceived).is_(True), col(Utterance.off_game).is_(False)
            )
        with self._db() as db:
            rows = list(db.exec(query.order_by(col(Utterance.id).desc()).limit(limit)))
        return rows[::-1]

    def search_utterances(
        self, character: str, query_text: str, exclude: set[int], limit: int = 4
    ) -> list[Utterance]:
        """Falas antigas (de qualquer sessao) relacionadas ao assunto atual."""
        match = fts_query(query_text)
        if not match:
            return []
        sql = text(
            "SELECT u.id FROM utterance_fts JOIN utterance u ON u.id = utterance_fts.rowid "
            "JOIN gamesession s ON s.id = u.session_id "
            "WHERE utterance_fts MATCH :match AND u.perceived = 1 AND u.off_game = 0 "
            "AND s.character = :character "
            "ORDER BY bm25(utterance_fts) LIMIT :limit"
        )
        params = {"match": match, "character": character, "limit": limit + len(exclude)}
        with self._db() as db:
            ids = [r[0] for r in db.connection().execute(sql, params) if r[0] not in exclude]
            rows = [db.get(Utterance, i) for i in ids[:limit]]
        return sorted((r for r in rows if r), key=lambda r: r.id or 0)

    # --- estado em jogo ----------------------------------------------------
    def load_state(self, character: str) -> str:
        with self._db() as db:
            row = db.get(CharacterState, character)
        return row.data if row else "{}"

    def save_state(self, character: str, data: str) -> None:
        with self._db() as db:
            row = db.get(CharacterState, character) or CharacterState(character=character)
            row.data = data
            db.add(row)
            db.commit()

    # --- historico por personagem ------------------------------------------
    def list_chronicle(self, character: str) -> list[Chronicle]:
        with self._db() as db:
            query = select(Chronicle).where(Chronicle.character == character)
            return list(db.exec(query.order_by(col(Chronicle.session_id), col(Chronicle.id))))

    def save_chronicle(
        self, character: str, session_id: int, entries: list[tuple[str, str, str]]
    ) -> None:
        """(personagem, tipo, texto) da sessao. Atualiza os seus; o que foi corrigido fica."""
        with self._db() as db:
            query = select(Chronicle).where(
                Chronicle.character == character, Chronicle.session_id == session_id
            )
            current = {row.subject.casefold(): row for row in db.exec(query)}
            for subject, kind, content in entries:
                row = current.get(subject.casefold())
                if row is None:
                    row = Chronicle(
                        character=character, session_id=session_id, subject=subject,
                        kind=kind, content=content,
                    )  # fmt: skip
                elif row.edited:
                    continue
                row.content, row.kind = content, kind
                current[subject.casefold()] = row
                db.add(row)
            db.commit()

    def update_chronicle(self, row_id: int, content: str) -> Chronicle:
        return self._update(Chronicle, row_id, {"content": content, "edited": True})

    def delete_chronicle(self, row_id: int) -> None:
        with self._db() as db:
            if row := db.get(Chronicle, row_id):
                db.delete(row)
                db.commit()

    def get_story(self, character: str) -> str:
        with self._db() as db:
            row = db.get(Story, character)
        return row.content if row else ""

    def set_story(self, character: str, content: str) -> None:
        with self._db() as db:
            row = db.get(Story, character) or Story(character=character)
            row.content = content
            db.add(row)
            db.commit()

    # --- participantes -----------------------------------------------------
    def list_participants(self) -> list[Participant]:
        with self._db() as db:
            return list(db.exec(select(Participant).order_by(col(Participant.id))))

    def get_participant(self, row_id: int) -> Participant:
        with self._db() as db:
            row = db.get(Participant, row_id)
        if row is None:
            raise KeyError(row_id)
        return row

    def add_participant(self, row: Participant) -> Participant:
        return self._add(row)

    def update_participant(self, row_id: int, changes: dict[str, Any]) -> Participant:
        return self._update(Participant, row_id, changes)

    def delete_participant(self, row_id: int) -> None:
        with self._db() as db:
            db.exec(delete(Participant).where(col(Participant.id) == row_id))
            db.commit()

    # --- memorias ----------------------------------------------------------
    def add_memory(self, row: Memory) -> Memory:
        return self._add(row)

    def update_memory(self, row_id: int, changes: dict[str, Any]) -> Memory:
        return self._update(Memory, row_id, {**changes, "updated_at": now()})

    def delete_memory(self, row_id: int) -> None:
        with self._db() as db:
            db.exec(delete(Memory).where(col(Memory.id) == row_id))
            db.commit()

    def list_memories(self, character: str, search: str = "") -> list[Memory]:
        if search.strip():
            return self._match_memories(character, search, 100, only_known=False)
        with self._db() as db:
            query = select(Memory).where(Memory.character == character)
            return list(db.exec(query.order_by(col(Memory.id).desc())))

    def _match_memories(
        self, character: str, query_text: str, limit: int, only_known: bool
    ) -> list[Memory]:
        match = fts_query(query_text)
        if not match:
            return []
        known = "AND m.knowledge = 'character' " if only_known else ""
        sql = text(
            "SELECT m.id FROM memory_fts JOIN memory m ON m.id = memory_fts.rowid "
            f"WHERE memory_fts MATCH :match AND m.character = :character {known}"
            "ORDER BY bm25(memory_fts, 4.0, 1.0) LIMIT :limit"
        )
        params = {"match": match, "character": character, "limit": limit}
        with self._db() as db:
            ids = [r[0] for r in db.connection().execute(sql, params)]
            return [m for m in (db.get(Memory, i) for i in ids) if m]

    def relevant_memories(
        self, character: str, query_text: str, session_id: int | None, limit: int = 10
    ) -> list[Memory]:
        """Somente o que o PERSONAGEM sabe: relevancia textual, depois recentes e importantes."""
        base = select(Memory).where(Memory.character == character, Memory.knowledge == "character")
        with self._db() as db:
            recent = list(
                db.exec(
                    base.where(Memory.session_id == session_id, Memory.scope == "session")
                    .order_by(col(Memory.id).desc())
                    .limit(4)
                )
            )
            important = list(
                db.exec(
                    base.where(Memory.importance >= 4)
                    .order_by(col(Memory.importance).desc(), col(Memory.id).desc())
                    .limit(5)
                )
            )
        matched = self._match_memories(character, query_text, limit, only_known=True)
        unique = {m.id: m for m in [*matched, *recent, *important]}
        return list(unique.values())[:limit]

    def seed_memories(self, character: str, seeds: list[dict[str, Any]]) -> None:
        """Importa as memorias iniciais da ficha uma unica vez por titulo."""
        key = f"seeded:{character}"
        with self._db() as db:
            if db.get(Counter, key):
                return
            for seed in seeds:
                db.add(Memory(character=character, seed=True, **seed))
            db.add(Counter(name=key, value=1))
            db.commit()

    def reset_seeds(self, character: str) -> None:
        """Ao substituir a ficha, as lembrancas iniciais antigas dao lugar as novas."""
        with self._db() as db:
            db.exec(
                delete(Memory).where(col(Memory.character) == character, col(Memory.seed).is_(True))
            )
            db.exec(delete(Counter).where(col(Counter.name) == f"seeded:{character}"))
            db.commit()

    # --- consumo -----------------------------------------------------------
    def add_interaction(self, row: Interaction) -> Interaction:
        return self._add(row)

    def list_interactions(self, session_id: int | None, limit: int = 30) -> list[Interaction]:
        query = select(Interaction)
        if session_id is not None:
            query = query.where(Interaction.session_id == session_id)
        with self._db() as db:
            return list(db.exec(query.order_by(col(Interaction.id).desc()).limit(limit)))

    def increment(self, name: str, amount: int = 1) -> None:
        with self._db() as db:
            row = db.get(Counter, name) or Counter(name=name)
            row.value += amount
            db.add(row)
            db.commit()

    def get_counter(self, name: str) -> int:
        with self._db() as db:
            row = db.get(Counter, name)
        return row.value if row else 0

    def set_counter(self, name: str, value: int) -> None:
        with self._db() as db:
            row = db.get(Counter, name) or Counter(name=name)
            row.value = value
            db.add(row)
            db.commit()

    def usage(self) -> dict[str, Any]:
        with self._db() as db:
            rows = list(db.exec(select(Interaction)))
            segments = db.get(Counter, "segments")
        answered = [
            r for r in rows if r.trigger not in ("summary", "import", "hand_check", "filter")
        ]
        return {
            "interactions": len(answered),
            "input_tokens": sum(
                r.input_tokens + r.cache_read_tokens + r.cache_write_tokens for r in rows
            ),
            "uncached_input_tokens": sum(r.input_tokens for r in rows),
            "cache_read_tokens": sum(r.cache_read_tokens for r in rows),
            "output_tokens": sum(r.output_tokens for r in rows),
            "cost_usd": round(sum(r.cost_usd or 0 for r in rows), 6),
            "unpriced_calls": sum(1 for r in rows if r.cost_usd is None),
            "avg_latency_ms": int(sum(r.latency_ms for r in answered) / len(answered))
            if answered
            else 0,
            "segments": segments.value if segments else 0,
        }
