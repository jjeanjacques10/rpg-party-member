"""Modelos SQLModel + indices de texto FTS5 (mantidos por triggers do proprio SQLite)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine, event, text
from sqlmodel import Field, SQLModel, create_engine


def now() -> datetime:
    return datetime.now(UTC)


class GameSession(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    character: str = Field(index=True)
    started_at: datetime = Field(default_factory=now)
    ended_at: datetime | None = None
    summary: str = ""
    situation: str = ""
    location: str = ""
    npcs: str = ""
    pending: str = ""


class Story(SQLModel, table=True):
    """O que ja aconteceu na campanha antes de o app entrar, escrito pela mesa."""

    character: str = Field(primary_key=True)
    content: str = ""


class Chronicle(SQLModel, table=True):
    """O que cada personagem da mesa fez numa sessao (um registro por personagem e sessao)."""

    id: int | None = Field(default=None, primary_key=True)
    character: str = Field(index=True)  # o personagem do app, dono da campanha
    session_id: int = Field(index=True)
    subject: str
    kind: str = "party"  # party | npc | creature
    content: str
    edited: bool = False  # corrigido na tela: a IA nao reescreve


class Utterance(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    session_id: int = Field(index=True)
    created_at: datetime = Field(default_factory=now)
    speaker: str = "Mesa"
    content: str
    source: str = "mic"  # mic | manual | character
    perceived: bool = True  # False = o personagem nao presenciou
    off_game: bool = False  # conversa fora da aventura: oculta e fora do contexto


class Memory(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    character: str = Field(index=True)
    session_id: int | None = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)
    scope: str = "long"  # session | long | personal
    category: str = "event"
    title: str
    content: str
    knowledge: str = "character"  # character | player | unknown
    importance: int = 3
    seed: bool = False


class Interaction(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    session_id: int | None = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=now)
    trigger: str
    question: str = ""
    answer: str = ""
    provider: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float | None = None
    latency_ms: int = 0


class Participant(SQLModel, table=True):
    """Quem senta a mesa. A impressao de voz e dado biometrico: fica so neste banco local."""

    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=now)
    role: str = "jogador"  # mestre | jogador
    player_name: str = ""
    character_name: str = ""
    voiceprint: str = ""  # vetor em JSON; o audio nunca e guardado
    samples: int = 0

    @property
    def label(self) -> str:
        if self.role == "mestre":
            return f"Mestre ({self.player_name})" if self.player_name else "Mestre"
        if self.character_name and self.player_name:
            return f"{self.character_name} ({self.player_name})"
        return self.character_name or self.player_name or "Jogador"


class CharacterState(SQLModel, table=True):
    """Vida, condicoes e recursos do personagem; persistem entre as sessoes."""

    character: str = Field(primary_key=True)
    data: str = "{}"


class Counter(SQLModel, table=True):
    name: str = Field(primary_key=True)
    value: int = 0


def _fts_statements(table: str, columns: list[str]) -> list[str]:
    cols = ", ".join(columns)
    new = ", ".join(f"new.{c}" for c in columns)
    old = ", ".join(f"old.{c}" for c in columns)
    fts = f"{table}_fts"
    insert = f"INSERT INTO {fts}(rowid, {cols}) VALUES (new.id, {new});"
    delete = f"INSERT INTO {fts}({fts}, rowid, {cols}) VALUES ('delete', old.id, {old});"
    return [
        f"CREATE VIRTUAL TABLE IF NOT EXISTS {fts} USING fts5({cols}, content='{table}', "
        "content_rowid='id', tokenize='unicode61 remove_diacritics 2')",
        f"CREATE TRIGGER IF NOT EXISTS {table}_ai AFTER INSERT ON {table} BEGIN {insert} END",
        f"CREATE TRIGGER IF NOT EXISTS {table}_ad AFTER DELETE ON {table} BEGIN {delete} END",
        f"CREATE TRIGGER IF NOT EXISTS {table}_au AFTER UPDATE ON {table} BEGIN {delete} {insert} END",
    ]


def open_database(path: Path | str) -> Engine:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _secure_delete(connection, record):
        # Conteudo apagado pelo usuario nao deve sobrar em paginas livres do arquivo.
        connection.execute("PRAGMA secure_delete = ON")

    SQLModel.metadata.create_all(engine)
    with engine.begin() as conn:
        # Bancos criados antes desta coluna: create_all nao altera tabelas existentes.
        columns = {row[1] for row in conn.execute(text("PRAGMA table_info(utterance)"))}
        if "off_game" not in columns:
            conn.execute(
                text("ALTER TABLE utterance ADD COLUMN off_game BOOLEAN NOT NULL DEFAULT 0")
            )
        for statement in _fts_statements("memory", ["title", "content"]):
            conn.execute(text(statement))
        for statement in _fts_statements("utterance", ["content"]):
            conn.execute(text(statement))
    return engine
