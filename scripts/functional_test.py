"""Ensaio de uma sessao inteira com os modelos reais, sem microfone nem alto-falante de verdade.

    uv run --no-sync python scripts/functional_test.py

Sobe o app num servidor temporario (porta 8767) com uma COPIA das suas configuracoes e fichas. A placa
de som e virtual: as falas sao sintetizadas e entram como se viessem do microfone. A campanha real
nao e tocada. Consome algumas chamadas curtas do provider configurado.
"""

from __future__ import annotations

import json
import queue
import shutil
import tempfile
import threading
import time
from pathlib import Path

import httpx
import numpy as np
import sounddevice
import soxr
import uvicorn
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from party_member.api import create_app
from party_member.config import EnvSettings
from party_member.tts import create_tts

PORT = 8767
BLOCK = 800  # 50 ms em 16 kHz
speech: queue.Queue = queue.Queue()
microphones: list = []
spoken: list[tuple[float, float]] = []  # (inicio, segundos) do que o personagem tocou
results: list[tuple[bool, str, str]] = []


class VirtualMic:
    def __init__(self, **kwargs):
        self.callback = kwargs["callback"]

    def start(self):
        microphones.append(self.callback)

    def stop(self):
        if self.callback in microphones:
            microphones.remove(self.callback)

    def close(self):
        self.stop()


class VirtualSpeaker:
    def __init__(self, **kwargs):
        self.rate = kwargs["samplerate"]

    def start(self):
        spoken.append((time.time(), 0.0))

    def write(self, block):
        time.sleep(len(block) / self.rate)  # toca no tempo real, para poder interromper
        started, seconds = spoken[-1]
        spoken[-1] = (started, seconds + len(block) / self.rate)

    def stop(self): ...
    def abort(self): ...
    def close(self): ...


def feed_microphones() -> None:
    silence = np.zeros(BLOCK, np.float32)
    due = time.time()
    while True:
        try:
            block = speech.get_nowait()
        except queue.Empty:
            block = silence
        for callback in list(microphones):
            callback(block.reshape(-1, 1), len(block), None, None)
        due += BLOCK / 16000
        time.sleep(max(0.0, due - time.time()))


def check(ok: bool, name: str, detail: str = "") -> None:
    results.append((bool(ok), name, detail))
    print(f"{'OK   ' if ok else 'FALHA'} {name}" + (f" | {detail}" if detail else ""), flush=True)


def wait(condition, limit: float = 60.0):
    deadline = time.time() + limit
    while time.time() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.2)
    return None


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="rpg-ensaio-"))
    env = EnvSettings()
    shutil.copytree(env.characters_dir, work / "characters")
    (work / "data").mkdir()
    saved = env.data_dir / "settings.json"
    settings = json.loads(saved.read_text()) if saved.exists() else {}
    settings.update(input_device=None, output_device=None, sample_rate=16000, raise_hand=False)
    (work / "data" / "settings.json").write_text(json.dumps(settings))
    env.data_dir, env.characters_dir, env.app_port = work / "data", work / "characters", PORT

    sounddevice.InputStream, sounddevice.OutputStream = VirtualMic, VirtualSpeaker
    threading.Thread(target=feed_microphones, daemon=True).start()
    app = create_app(env)
    manager = app.state.manager
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    wait(lambda: server.started, 60)

    tts = create_tts("kokoro", env.models_dir)
    assert tts is not None
    voices = {"mestre": "pm_alex", "elara": "pf_dora"}

    def synth(text: str, who: str) -> np.ndarray:
        samples, rate = tts.synthesize(text, voices[who], 1.0)
        return soxr.resample(samples, rate, 16000).astype(np.float32)

    def say(text: str, who: str) -> float:
        """Fala no microfone virtual; devolve o instante em que terminou."""
        audio = synth(text, who)
        for i in range(0, len(audio), BLOCK):
            speech.put(audio[i : i + BLOCK])
        wait(speech.empty, 60)
        return time.time()

    api = httpx.Client(base_url=f"http://127.0.0.1:{PORT}/api", timeout=240)
    events: list[dict] = []

    def listen_events() -> None:
        try:
            with connect(f"ws://127.0.0.1:{PORT}/ws", max_size=None) as socket:
                for message in socket:
                    events.append({**json.loads(message), "at": time.time()})
        except ConnectionClosed:
            pass  # o servidor temporario foi encerrado no fim do ensaio

    threading.Thread(target=listen_events, daemon=True).start()

    def state() -> dict:
        return api.get("/state").json()

    def utterances() -> list[dict]:
        return api.get("/utterances").json()

    def answers() -> list[dict]:
        return [r for r in api.get("/interactions").json() if r["answer"]][::-1]

    def idle() -> bool:
        s = state()["status"]
        return s["llm"] != "thinking" and s["tts"] == "idle"

    def heard_answer(count: int, limit: float = 90.0) -> dict | None:
        found = wait(lambda: len(answers()) > count and answers()[-1], limit)
        wait(idle, 120)
        return found or None

    def heard_lines(count: int) -> bool:
        return bool(
            wait(lambda: len([u for u in utterances() if u["source"] == "mic"]) >= count, 60)
        )

    # --- preparacao ------------------------------------------------------------
    health = api.get("/health").json()
    check(health["ok"], "LLM configurado responde", health["message"])
    character = state()["character"]
    api.post("/session/start")
    check(state()["session"] is not None, "Iniciar sessao", f"personagem {character}")

    intro = (
        "Esta é a minha voz para a campanha de hoje. Eu gosto de explorar ruínas antigas, "
        "conversar com os moradores, resolver enigmas e, quando não tem jeito, partir para a batalha."
    )
    for who, body in (
        ("mestre", {"role": "mestre", "player_name": "João"}),
        ("elara", {"role": "jogador", "player_name": "Ana", "character_name": "Elara"}),
    ):
        person = api.post("/participants", json=body).json()
        api.post(f"/participants/{person['id']}/voice/start", json={"consent": True})
        say(intro, who)
        response = api.post("/participants/voice/stop")
        check(
            response.status_code == 200, f"Cadastrar a voz de {person['label']}", response.text[:80]
        )

    api.post("/scene/start", json={"consent": True})
    say(
        "Vocês estão numa praia de pedras negras, à noite. O mar está revolto e há uma floresta ao fundo.",
        "mestre",
    )
    time.sleep(1.5)
    drafts = [
        e
        for e in events
        if e["type"] == "partial" and e["data"]["kind"] == "scene" and e["data"]["text"]
    ]
    narrated = api.post("/scene/stop").json().get("text", "")
    check("praia" in narrated.lower(), "Narrar a cena por voz", narrated[:90])
    check(bool(drafts), "Rascunho ao vivo da narracao", f"{len(drafts)} atualizacoes")

    # --- escuta passiva --------------------------------------------------------
    refused = api.post("/listen/start", json={"consent": False})
    check(refused.status_code == 403, "Escuta exige consentimento")
    api.post("/listen/start", json={"consent": True})
    wait(lambda: state()["status"]["stt"] == "idle", 90)
    time.sleep(1)
    before = len([e for e in events if e["type"] == "partial"])
    say("Entre os destroços há metade de um medalhão de prata com um brasão anão.", "mestre")
    heard_lines(1)
    time.sleep(2)
    say("Eu vou vigiar a floresta enquanto vocês olham os destroços.", "elara")
    heard_lines(2)
    lines = [u for u in utterances() if u["source"] == "mic"]
    check(len(lines) >= 2, "Transcrever a mesa", " / ".join(u["content"][:45] for u in lines))
    speakers = [u["speaker"] for u in lines]
    check(
        "Mestre (João)" in speakers and "Elara (Ana)" in speakers,
        "Reconhecer quem fala",
        str(speakers),
    )
    partials = [e for e in events if e["type"] == "partial" and e["data"]["text"]][before:]
    check(bool(partials), "Rascunho ao vivo da fala", f"{len(partials)} atualizacoes")
    say("O machado do Thorin está brilhando à luz da lua.", "elara")
    heard_lines(3)
    time.sleep(3)
    usage = api.get("/usage").json()
    check(
        usage["interactions"] == 0,
        "Ouvir e citar o nome nao chama o LLM",
        f"{usage['interactions']} chamadas",
    )

    # --- chamadas --------------------------------------------------------------
    plays = len(spoken)
    ended = say("Thorin, o que você acha que devemos fazer?", "mestre")
    answer = heard_answer(0)
    if answer:
        created = next(e["at"] for e in events if e["type"] == "answer")
        audio_at = spoken[plays][0] if len(spoken) > plays else 0
        check(True, "Chamar pelo nome", f'"{answer["answer"][:110]}"')
        check(
            audio_at > 0,
            "Responder por voz",
            f"texto {created - ended:.1f}s e voz {audio_at - ended:.1f}s depois da pergunta",
        )
        check(
            answer["provider"] == state()["llm"]["provider"],
            "Usou o provider configurado",
            answer["provider"],
        )
    else:
        check(False, "Chamar pelo nome", state()["status"]["error"])

    time.sleep(9)  # intervalo entre chamadas
    count = len(answers())
    say("É a vez do Thorin.", "mestre")
    answer = heard_answer(count)
    check(answer is not None, "Responder na vez dele", (answer or {}).get("answer", "")[:100])

    # --- dados (so para fichas com bloco dnd5e) ----------------------------------
    if api.get("/dice").json():

        def rolls() -> list[dict]:
            return [u for u in utterances() if u["source"] == "dice"]

        time.sleep(9)
        count, rolled = len(answers()), len(rolls())
        say("Thorin, faça um teste de percepção.", "mestre")
        heard_answer(count)
        new = rolls()[rolled:]
        check(
            any("Percepção" in r["content"] for r in new),
            "Rolar o teste que o mestre pediu",
            " / ".join(r["content"] for r in new) or "nenhum dado",
        )
        time.sleep(9)
        count, rolled = len(answers()), len(rolls())
        say("Thorin, um goblin pula na sua frente e é a sua vez. O que você faz?", "mestre")
        answer = heard_answer(count)
        new = rolls()[rolled:]
        check(
            any("Ataque" in r["content"] for r in new),
            "Escolher a acao de combate e rolar",
            f'"{(answer or {}).get("answer", "")[:120]}"',
        )
        outcome = api.post("/dice/roll", json={"name": "Iniciativa"}).json()
        check(
            2 <= outcome.get("total", 0) <= 21,
            "Rolar pelo botao da tela",
            outcome.get("detail", ""),
        )
        wait(idle, 30)

    api.post("/perception", json={"perceiving": False})
    say("A chave do tesouro está escondida dentro do poço seco.", "mestre")
    wait(lambda: any("poço" in u["content"].lower() for u in utterances()), 60)
    api.post("/perception", json={"perceiving": True})
    prompt = manager.build_prompt("manual", "onde está a chave?")[1].lower()
    check("poço" not in prompt, "Fora de cena: o personagem nao fica sabendo")

    count = len(answers())
    api.post(
        "/activate", json={"question": "Conte com detalhes o que você sabe sobre o seu irmão."}
    )
    speaking = wait(lambda: state()["status"]["tts"] == "speaking", 90)
    time.sleep(1.0)
    started = time.time()
    api.post("/cancel")
    check(
        speaking and wait(idle, 5) and time.time() - started < 3,
        "Interromper a fala",
        f"{time.time() - started:.1f}s",
    )

    # --- levantar a mao --------------------------------------------------------
    current = api.get("/settings").json()["settings"]
    current.update(raise_hand=True, hand_pause_s=3, hand_interval_s=0, hand_min_lines=3)
    api.put("/settings", json=current)
    wait(lambda: state()["status"]["stt"] == "idle", 90)
    time.sleep(1)
    for text, who in (
        ("Enquanto vocês conversam, a maré sobe e a água já cobre os destroços.", "mestre"),
        ("Eu vou sentar aqui e continuar lendo o diário com calma.", "elara"),
        ("Fiquem à vontade, podem descansar na areia.", "mestre"),
    ):
        say(text, who)
        time.sleep(1.8)
    hand = wait(lambda: state()["hand"], 90)
    check(bool(hand), "Levantar a mao sem falar", str(hand))
    if hand:
        count = len(answers())
        api.post("/activate", json={})
        answer = heard_answer(count)
        check(
            answer and answer["trigger"] == "hand",
            "Ouvir o que ele queria dizer",
            (answer or {}).get("answer", "")[:100],
        )

    # --- memoria entre sessoes -------------------------------------------------
    api.post("/listen/pause")
    first = state()["session"]["id"]
    warning = api.post("/session/end", json={"summarize": True}).json()["warning"]
    session = next(s for s in api.get("/sessions").json() if s["id"] == first)
    memories = [m for m in api.get("/memories").json() if m["session_id"] == first]
    check(
        not warning and session["summary"] and memories,
        "Resumo ao encerrar",
        f"{len(memories)} memorias | {session['summary'][:80]}",
    )
    api.post("/session/start")
    count = len(answers())
    api.post(
        "/activate", json={"question": "Você lembra o que encontramos nos destroços da praia?"}
    )
    answer = heard_answer(count)
    text = (answer or {}).get("answer", "")
    check(
        "medalh" in text.lower() or "brasão" in text.lower(),
        "Lembrar da sessao anterior",
        text[:120],
    )
    found = api.get("/memories", params={"search": "medalhão"}).json()
    check(bool(found), "Buscar nas memorias", ", ".join(m["title"] for m in found[:3]))

    # --- ficha e dados ---------------------------------------------------------
    api.post("/session/end", json={})
    sheet = (
        "Nome: Lyra Vento-Norte. Apelido: Lyra. Raça: Elfa. Classe: Barda. Nível 3. Carisma 4. "
        "Pontos de vida 22. Equipamento: alaúde e adaga. Personalidade: curiosa e falante. "
        "História: cresceu num porto e sobreviveu a um naufrágio."
    )
    draft = api.post(
        "/character/import", params={"filename": "lyra.txt"}, content=sheet.encode()
    ).json()
    saved_as = (
        api.post("/characters", json={"files": draft.get("files", {})}).json()
        if draft.get("files")
        else {}
    )
    check(
        saved_as.get("activated") and state()["character"].startswith("Lyra"),
        "Importar ficha e usar",
        draft.get("name", json.dumps(draft)[:120]),
    )
    deleted = api.delete(f"/sessions/{first}").status_code
    check(
        deleted == 200 and not any(s["id"] == first for s in api.get("/sessions").json()),
        "Apagar uma sessao",
    )

    server.should_exit = True
    time.sleep(2)
    shutil.rmtree(work, ignore_errors=True)
    failed = [name for ok, name, _ in results if not ok]
    print(
        f"\n{len(results) - len(failed)}/{len(results)} passaram"
        + (f" | falharam: {failed}" if failed else "")
    )


if __name__ == "__main__":
    main()
