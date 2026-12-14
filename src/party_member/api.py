"""API REST + WebSocket local. Sem autenticacao: por isso so aceita origem e host locais."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .audio.devices import list_devices
from .character import list_characters
from .config import ROOT, EnvSettings, RuntimeSettings, load_runtime
from .db import Memory, Participant, open_database
from .events import EventBus
from .importer import MAX_UPLOAD
from .llm import LLMError
from .memory import CampaignStore
from .session import BusyError, SessionManager
from .tts.voices import list_voices

log = logging.getLogger(__name__)
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "testserver"}

Scope = Literal["session", "long", "personal"]
Knowledge = Literal["character", "player", "unknown"]


class MemoryIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=4000)
    scope: Scope = "long"
    category: str = "event"
    knowledge: Knowledge = "character"
    importance: int = Field(3, ge=1, le=5)


class MemoryPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    content: str | None = Field(None, min_length=1, max_length=4000)
    scope: Scope | None = None
    category: str | None = None
    knowledge: Knowledge | None = None
    importance: int | None = Field(None, ge=1, le=5)


class UtterancePatch(BaseModel):
    content: str | None = Field(None, min_length=1)
    speaker: str | None = None
    perceived: bool | None = None
    off_game: bool | None = None


class SessionPatch(BaseModel):
    situation: str | None = None
    location: str | None = None
    npcs: str | None = None
    pending: str | None = None
    summary: str | None = None


class Presence(BaseModel):
    present: bool


class MemberStatus(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    status: Literal["present", "away", "removed"]


class StoryText(BaseModel):
    text: str = Field(max_length=6000)


class ToldStory(BaseModel):
    text: str = Field(min_length=10, max_length=20000)


class ChronicleText(BaseModel):
    content: str = Field(min_length=1, max_length=900)


class Consent(BaseModel):
    consent: bool = False


class Perception(BaseModel):
    perceiving: bool


class Activate(BaseModel):
    question: str = Field("", max_length=2000)


class Say(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    speaker: str = "Mesa"


Role = Literal["mestre", "jogador"]


class ParticipantIn(BaseModel):
    role: Role = "jogador"
    player_name: str = Field("", max_length=60)
    character_name: str = Field("", max_length=60)


class Speaker(BaseModel):
    participant_id: int | None = None


class Roll(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    mode: Literal["", "vantagem", "desvantagem"] = ""


class Enabled(BaseModel):
    enabled: bool


class MonsterName(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    kind: Literal["monster", "npc"] = "monster"


class Voice(BaseModel):
    voice: str = Field(min_length=2, max_length=60)


class Play(BaseModel):
    action: str = Field(min_length=2, max_length=20)
    value: int = Field(0, ge=0, le=999)
    name: str = Field("", max_length=40)


class Resolve(BaseModel):
    apply: bool


class NewCharacter(BaseModel):
    files: dict[str, str]
    overwrite: bool = False


class EndSession(BaseModel):
    summarize: bool = False


def _is_local_origin(origin: str | None) -> bool:
    return origin is None or urlsplit(origin).hostname in _LOCAL_HOSTS


def create_app(env: EnvSettings | None = None, manager: SessionManager | None = None) -> FastAPI:
    env = env or EnvSettings()
    bus = manager.bus if manager else EventBus()
    if manager is None:
        store = CampaignStore(open_database(env.data_dir / "campaign.db"))
        manager = SessionManager(env, load_runtime(env.data_dir), store, bus)
    store = manager.store

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await manager.startup()
        yield
        await manager.shutdown()

    app = FastAPI(title="AI RPG Party Member", lifespan=lifespan)
    app.state.manager = manager
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(_LOCAL_HOSTS | {env.app_host}))

    @app.middleware("http")
    async def reject_foreign_origins(request: Request, call_next):
        # Impede que um site qualquer aberto no navegador ligue o microfone.
        if request.method not in ("GET", "HEAD") and not _is_local_origin(
            request.headers.get("origin")
        ):
            return JSONResponse({"detail": "Origem não permitida"}, status_code=403)
        return await call_next(request)

    for error_type, status in (
        (ValueError, 400),
        (PermissionError, 403),
        (FileNotFoundError, 404),
        (KeyError, 404),
        (FileExistsError, 409),
        (BusyError, 409),
        (LLMError, 502),
        (RuntimeError, 500),
    ):

        def handler(request: Request, error: Exception, status: int = status):
            return JSONResponse({"detail": str(error)}, status_code=status)

        app.add_exception_handler(error_type, handler)

    # --- estado e sessao ----------------------------------------------------
    @app.get("/api/state")
    async def state():
        return manager.state()

    @app.post("/api/session/start")
    async def start_session():
        return {"session_id": await manager.start_session()}

    @app.post("/api/session/end")
    async def end_session(body: EndSession):
        return {"warning": await manager.end_session(body.summarize)}

    @app.get("/api/sessions")
    async def sessions():
        return store.list_sessions(manager.character.slug)

    @app.patch("/api/sessions/{session_id}")
    async def patch_session(session_id: int, body: SessionPatch):
        row = store.update_session(session_id, body.model_dump(exclude_none=True))
        manager.publish_state()
        return row

    @app.delete("/api/sessions/{session_id}")
    async def delete_session(session_id: int):
        await manager.delete_session(session_id)
        return {"ok": True}

    # --- escuta e interacao --------------------------------------------------
    @app.post("/api/listen/start")
    async def listen_start(body: Consent):
        try:
            await manager.start_listening(body.consent)
        except (PermissionError, ValueError):
            raise
        except Exception as error:
            log.exception("Falha ao abrir o microfone")
            raise HTTPException(500, f"Não foi possível ligar o microfone: {error}") from error
        return manager.state()

    @app.post("/api/listen/pause")
    async def listen_pause():
        await manager.stop_listening(paused=True)
        return manager.state()

    @app.post("/api/scene/start")
    async def scene_start(body: Consent):
        try:
            await manager.start_scene(body.consent)
        except (PermissionError, ValueError, BusyError):
            raise
        except Exception as error:
            log.exception("Falha ao abrir o microfone")
            raise HTTPException(500, f"Não foi possível ligar o microfone: {error}") from error
        return {"ok": True}

    @app.post("/api/scene/stop")
    async def scene_stop():
        return {"text": await manager.stop_scene()}

    @app.post("/api/perception")
    async def perception(body: Perception):
        manager.perceiving = body.perceiving
        manager.publish_state()
        return manager.state()

    @app.post("/api/activate")
    async def activate(body: Activate):
        manager.activate(body.question.strip(), "text" if body.question.strip() else "manual")
        return {"ok": True}

    @app.post("/api/hand/dismiss")
    async def dismiss_hand():
        manager.drop_hand()
        return {"ok": True}

    # --- monstros em cena -----------------------------------------------------
    @app.get("/api/monsters")
    async def monsters():
        return manager.visible_monsters()

    @app.get("/api/party")
    async def party():
        return manager.party()

    @app.put("/api/party")
    async def member_status(body: MemberStatus):
        manager.set_member(body.name, body.status)
        return {"ok": True}

    @app.post("/api/monsters/{monster_id}/presence")
    async def presence(monster_id: int, body: Presence):
        manager.set_presence(monster_id, body.present)
        return {"ok": True}

    @app.post("/api/story/dictate/start")
    async def dictate_start(body: Consent):
        try:
            await manager.start_dictation(body.consent)
        except (PermissionError, ValueError, BusyError):
            raise
        except Exception as error:
            log.exception("Falha ao abrir o microfone")
            raise HTTPException(500, f"Não foi possível ligar o microfone: {error}") from error
        return {"ok": True}

    @app.post("/api/story/dictate/stop")
    async def dictate_stop():
        return {"text": await manager.stop_dictation()}

    @app.post("/api/story/organize")
    async def organize(body: ToldStory):
        return await manager.organize_story(body.text)

    @app.get("/api/chronicle")
    async def chronicle():
        return manager.chronicle()

    @app.patch("/api/chronicle/{row_id}")
    async def edit_chronicle(row_id: int, body: ChronicleText):
        store.update_chronicle(row_id, body.content.strip())
        return {"ok": True}

    @app.delete("/api/chronicle/{row_id}")
    async def delete_chronicle(row_id: int):
        store.delete_chronicle(row_id)
        return {"ok": True}

    @app.get("/api/story")
    async def story():
        return {"text": store.get_story(manager.character.slug)}

    @app.put("/api/story")
    async def save_story(body: StoryText):
        store.set_story(manager.character.slug, body.text.strip())
        return {"ok": True}

    @app.put("/api/monsters/enabled")
    async def monsters_enabled(body: Enabled):
        manager.set_monsters(body.enabled)
        return {"ok": True}

    @app.post("/api/monsters")
    async def add_monster(body: MonsterName):
        manager.add_monster(body.name, body.kind)
        return {"ok": True}

    @app.post("/api/monsters/{monster_id}/confirm")
    async def confirm_monster(monster_id: int):
        manager.confirm_monster(monster_id)
        return {"ok": True}

    @app.post("/api/monsters/{monster_id}/rename")
    async def rename_monster(monster_id: int, body: MonsterName):
        manager.rename_monster(monster_id, body.name)
        return {"ok": True}

    @app.post("/api/monsters/{monster_id}/next-image")
    async def next_image(monster_id: int):
        manager.next_monster_image(monster_id)
        return {"ok": True}

    @app.delete("/api/monsters/{monster_id}")
    async def dismiss_monster(monster_id: int):
        manager.dismiss_monster(monster_id)
        return {"ok": True}

    @app.get("/api/monsters/image/{name}")
    async def monster_image(name: str):
        folder = manager.library.folder.resolve()
        path = (folder / name).resolve()
        if path.parent != folder or not path.is_file():
            raise HTTPException(404, "Sem imagem")
        return FileResponse(path)

    # --- ficha em jogo (regras da 5a edicao) -------------------------------------
    @app.get("/api/play")
    async def play_view():
        return manager.play_view()

    @app.post("/api/play")
    async def play(body: Play):
        return {"message": await manager.play(body.action, body.value, body.name)}

    @app.post("/api/play/suggestions/{suggestion_id}")
    async def suggestion(suggestion_id: int, body: Resolve):
        return {"message": await manager.resolve_suggestion(suggestion_id, body.apply)}

    @app.get("/api/dice")
    async def dice_options():
        return [
            {"label": o.label, "group": o.group, "modifier": o.modifier, "damage": o.damage}
            for o in manager.dice_options().values()
        ]

    @app.post("/api/dice/roll")
    async def roll(body: Roll):
        outcome = await manager.roll_dice(body.name, body.mode)
        return {**asdict(outcome), "spoken": outcome.spoken()}

    @app.post("/api/cancel")
    async def cancel():
        await manager.cancel()
        return {"ok": True}

    @app.post("/api/say")
    async def say(body: Say):
        """Modo demo: simula uma fala da mesa passando pelo mesmo caminho do microfone."""
        return await manager.hear(body.text, body.speaker, source="manual")

    # --- transcricao ---------------------------------------------------------
    @app.get("/api/utterances")
    async def utterances(limit: int = 100):
        if manager.session_id is None:
            return []
        return store.recent_utterances(manager.session_id, max(1, min(limit, 1000)))

    @app.patch("/api/utterances/{row_id}")
    async def patch_utterance(row_id: int, body: UtterancePatch):
        return store.update_utterance(row_id, body.model_dump(exclude_none=True))

    @app.delete("/api/utterances/{row_id}")
    async def delete_utterance(row_id: int):
        store.delete_utterance(row_id)
        return {"ok": True}

    # --- participantes e vozes ------------------------------------------------
    def public(p: Participant) -> dict:
        """A impressao de voz nunca sai do backend."""
        data = p.model_dump(mode="json", exclude={"voiceprint"})
        return {**data, "label": p.label, "has_voice": bool(p.voiceprint)}

    @app.get("/api/participants")
    async def participants():
        return [public(p) for p in store.list_participants()]

    @app.post("/api/participants")
    async def add_participant(body: ParticipantIn):
        row = store.add_participant(Participant(**body.model_dump()))
        manager.refresh_participants()
        return public(row)

    @app.patch("/api/participants/{row_id}")
    async def patch_participant(row_id: int, body: ParticipantIn):
        row = store.update_participant(row_id, body.model_dump(exclude_unset=True))
        manager.refresh_participants()
        return public(row)

    @app.delete("/api/participants/{row_id}")
    async def delete_participant(row_id: int):
        store.delete_participant(row_id)
        manager.refresh_participants()
        return {"ok": True}

    @app.post("/api/participants/{row_id}/voice/start")
    async def voice_start(row_id: int, body: Consent):
        try:
            await manager.start_voice(row_id, body.consent)
        except (PermissionError, ValueError, KeyError, BusyError):
            raise
        except Exception as error:
            log.exception("Falha ao abrir o microfone")
            raise HTTPException(500, f"Não foi possível ligar o microfone: {error}") from error
        return {"ok": True}

    @app.post("/api/participants/voice/stop")
    async def voice_stop():
        await manager.stop_voice()
        return {"ok": True}

    @app.put("/api/utterances/{row_id}/speaker")
    async def set_speaker(row_id: int, body: Speaker):
        return manager.assign_speaker(row_id, body.participant_id)

    # --- memorias -------------------------------------------------------------
    @app.get("/api/memories")
    async def memories(search: str = ""):
        return store.list_memories(manager.character.slug, search)

    @app.post("/api/memories")
    async def add_memory(body: MemoryIn):
        return store.add_memory(
            Memory(
                character=manager.character.slug,
                session_id=manager.session_id,
                **body.model_dump(),
            )
        )

    @app.patch("/api/memories/{row_id}")
    async def patch_memory(row_id: int, body: MemoryPatch):
        return store.update_memory(row_id, body.model_dump(exclude_none=True))

    @app.delete("/api/memories/{row_id}")
    async def delete_memory(row_id: int):
        store.delete_memory(row_id)
        return {"ok": True}

    # --- personagem, consumo, configuracao ------------------------------------
    @app.get("/api/character")
    async def character():
        c = manager.character
        return {
            "name": c.name,
            "sheet": c.sheet,
            "soul": c.soul,
            "personality": c.personality,
            "background": c.background,
            "rules": c.rules,
            "voice": c.voice,
            "wake_words": c.wake_words,
            "has_portrait": c.portrait is not None,
        }

    @app.post("/api/character/import")
    async def import_character(request: Request, filename: str):
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > MAX_UPLOAD:
                raise HTTPException(413, "Arquivo maior que 15 MB.")
        return await manager.import_sheet(filename, bytes(data))

    @app.post("/api/characters")
    async def create_character(body: NewCharacter):
        return await manager.create_character(body.files, body.overwrite)

    @app.get("/api/characters")
    async def cast():
        return manager.cast()

    @app.get("/api/voices")
    async def voices():
        return list_voices(env.models_dir)

    @app.put("/api/characters/{slug}/voice")
    async def character_voice(slug: str, body: Voice):
        manager.set_voice(slug, body.voice)
        return {"ok": True}

    @app.delete("/api/characters/{slug}")
    async def remove_character(slug: str):
        return {"backup": manager.remove_character(slug).name}

    @app.post("/api/characters/{slug}/use")
    async def use_character(slug: str):
        await manager.use_character(slug)
        return manager.state()

    @app.post("/api/voices/preview")
    async def preview(body: Voice):
        manager.preview_voice(body.voice)
        return {"ok": True}

    @app.get("/api/character/portrait")
    async def portrait():
        path = manager.character.portrait
        if path is None:
            raise HTTPException(404, "Sem retrato")
        return FileResponse(path)

    @app.get("/api/interactions")
    async def interactions():
        return store.list_interactions(manager.session_id)

    @app.get("/api/usage")
    async def usage():
        return store.usage()

    @app.get("/api/settings")
    async def settings():
        return {
            "settings": manager.runtime,
            "characters": list_characters(env.characters_dir),
            "env_llm_provider": env.llm_provider,
        }

    @app.put("/api/settings")
    async def put_settings(body: RuntimeSettings):
        await manager.apply_settings(body)
        return manager.state()

    @app.get("/api/devices")
    async def devices():
        return await asyncio.to_thread(list_devices)

    @app.get("/api/health")
    async def health():
        ok, message = await manager.provider.health_check()
        return {"ok": ok, "message": message, **manager.provider.get_provider_info()}

    # --- tempo real -------------------------------------------------------------
    @app.websocket("/ws")
    async def ws(socket: WebSocket):
        if not _is_local_origin(socket.headers.get("origin")):
            await socket.close(code=1008)
            return
        await socket.accept()
        queue = bus.subscribe()

        async def send() -> None:
            await socket.send_json({"type": "state", "data": manager.state()})
            while True:
                await socket.send_json(await queue.get())

        async def receive() -> None:
            while True:
                await socket.receive_text()

        tasks = [asyncio.create_task(send()), asyncio.create_task(receive())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except WebSocketDisconnect:
            pass
        finally:
            for task in tasks:
                task.cancel()
            bus.unsubscribe(queue)

    frontend = ROOT / "frontend" / "dist"
    if frontend.exists():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="ui")
    return app
