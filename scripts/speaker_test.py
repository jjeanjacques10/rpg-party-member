"""Mesa simulada com varias vozes: quem o app reconhece, pelo mesmo caminho do microfone.

    uv sync --extra piper
    uv run --no-sync python -m piper.download_voices pt_BR-cadu-medium pt_BR-jeff-medium \\
        pt_BR-faber-medium pt_BR-edresson-low --data-dir models/piper
    uv run --no-sync python scripts/speaker_test.py

Vozes sinteticas com eco, ruido e distancia simulados. Serve para achar problemas e comparar ajustes;
nao substitui o teste com o seu grupo. Nao toca na campanha nem usa o LLM.
"""

from __future__ import annotations

import argparse
import asyncio
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
import soxr

from party_member.activation import ActivationDetector
from party_member.audio.vad import SAMPLE_RATE, WINDOW, Segmenter, load_vad_iterator
from party_member.character import load_character
from party_member.config import EnvSettings, load_runtime
from party_member.db import Participant, open_database
from party_member.events import EventBus
from party_member.memory import CampaignStore
from party_member.session import SessionManager
from party_member.tts import create_tts

VOICES = {
    "Mestre": ("kokoro", "pm_alex"),
    "Ana": ("kokoro", "pf_dora"),
    "Rui": ("piper", "pt_BR-faber-medium"),
    "Léo": ("piper", "pt_BR-cadu-medium"),
    "Caio": ("piper", "pt_BR-jeff-medium"),
    "visitante 1": ("kokoro", "pm_santa"),
    "visitante 2": ("piper", "pt_BR-edresson-low"),
}
PLAYERS = ["Mestre", "Ana", "Rui", "Léo", "Caio"]
ENROLL = (
    "Esta é a minha voz para a campanha de hoje. Eu gosto de explorar ruínas antigas, conversar "
    "com os moradores, resolver enigmas e, quando não tem outro jeito, partir para a batalha."
)
LINES = {
    "Mestre": [
        "Vocês entram numa caverna úmida e escutam água pingando no escuro.",
        "O goblin mais alto ergue a lança e grita alguma coisa para os outros.",
        "A ponte de cordas balança quando o primeiro de vocês pisa nela.",
        "Tudo bem, pode rolar o teste de percepção agora.",
    ],
    "Ana": [
        "Eu preparo meu arco e fico na parte de trás do grupo.",
        "Quero examinar a parede antes de todo mundo seguir em frente.",
        "Acho melhor a gente voltar e descansar um pouco.",
        "Tirei dezessete no dado, mais quatro de destreza.",
    ],
    "Rui": [
        "Eu vou na frente com a tocha levantada.",
        "Se ele se mexer, eu ataco com a minha adaga.",
        "Vamos negociar com eles antes de partir para a briga.",
        "Quanto de vida eu ainda tenho sobrando?",
    ],
    "Léo": [
        "Meu personagem lança uma magia de luz no teto da caverna.",
        "Eu não confio nesse mercador de jeito nenhum.",
        "Alguém segura a corda enquanto eu desço pelo poço.",
        "Espera, eu quero procurar armadilhas no chão primeiro.",
    ],
    "Caio": [
        "Eu chuto a porta e entro com o escudo na frente.",
        "Podemos acampar aqui e montar guarda em turnos.",
        "Vou perguntar ao prisioneiro onde está o resto do bando.",
        "Guardem as moedas, a gente divide depois da luta.",
    ],
    "visitante 1": [
        "Posso entrar na aventura de vocês também?",
        "Eu trouxe o lanche, onde eu deixo as coisas?",
        "Nossa, que mapa bonito que vocês montaram na mesa.",
    ],
    "visitante 2": [
        "Desculpa interromper, o carro de alguém está na frente da garagem.",
        "Vocês vão demorar muito para terminar essa partida?",
        "Eu só vim buscar o meu casaco que ficou aqui.",
    ],
}
SHORT = ["Eu vou.", "Pode ser.", "Ataco ele.", "Não, espera.", "Dezoito.", "Boa ideia."]
CALLS = [
    "Thorin, o que você acha?",
    "Thorin, você conhece esse símbolo?",
    "O que você acha, Thorin?",
]
rng = np.random.default_rng(7)


def room(audio: np.ndarray, gain: float | None = None) -> np.ndarray:
    """Eco curto de sala, distancia aleatoria do microfone e ruido de fundo."""
    tail = rng.normal(0, 1, int(0.35 * SAMPLE_RATE)) * np.exp(
        -np.linspace(0, 7, int(0.35 * SAMPLE_RATE))
    )
    tail[: int(0.008 * SAMPLE_RATE)] = 0
    wet = np.convolve(audio, tail / np.abs(tail).sum() * 6)[: len(audio)]
    mixed = audio + 0.35 * wet
    mixed = mixed / (np.abs(mixed).max() + 1e-6) * (gain or rng.uniform(0.15, 0.6))
    return (mixed + rng.normal(0, 0.004, len(mixed))).astype(np.float32)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--silence-ms", type=int)
    parser.add_argument("--threshold", type=float)
    args = parser.parse_args()
    env = EnvSettings()
    runtime = load_runtime(env.data_dir)
    runtime.tts_engine = "none"
    silence_ms = args.silence_ms or runtime.vad_min_silence_ms
    if args.threshold:
        runtime.speaker_threshold = args.threshold
    env.data_dir = Path(tempfile.mkdtemp(prefix="rpg-vozes-"))
    engines = {name: create_tts(name, env.models_dir) for name in ("kokoro", "piper")}
    cache: dict[tuple[str, str], np.ndarray] = {}

    def say(who: str, text: str) -> np.ndarray:
        if (who, text) not in cache:
            engine, voice = VOICES[who]
            samples, rate = engines[engine].synthesize(text, voice, 1.0)
            cache[who, text] = soxr.resample(samples, rate, SAMPLE_RATE).astype(np.float32)
        return cache[who, text]

    manager = SessionManager(
        env, runtime, CampaignStore(open_database(env.data_dir / "c.db")), EventBus()
    )

    def enroll(names: list[str]) -> None:
        for person in manager.store.list_participants():
            manager.store.delete_participant(person.id)
        for name in names:
            role = "mestre" if name == "Mestre" else "jogador"
            row = manager.store.add_participant(Participant(role=role, player_name=name))
            manager.refresh_participants()
            manager._save_voice(row.id, manager.encoder.enroll(room(say(name, ENROLL), 0.4)))
        manager.refresh_participants()

    def table(turns: list[tuple[str, str]], gap: tuple[float, float], overlap: bool = False):
        """Monta a gravacao da mesa e devolve (audio, [(inicio, fim, quem, texto)])."""
        audio = np.zeros(SAMPLE_RATE, np.float32)
        truth = []
        for i, (who, text) in enumerate(turns):
            voice = room(say(who, text))
            start = len(audio)
            if overlap and i % 2:  # entra por cima da fala anterior
                start = max(0, len(audio) - int(rng.uniform(1.0, 1.8) * SAMPLE_RATE))
            end = start + len(voice)
            if end > len(audio):
                audio = np.concatenate(
                    [audio, rng.normal(0, 0.004, end - len(audio)).astype(np.float32)]
                )
            audio[start:end] += voice
            truth.append((start / SAMPLE_RATE, end / SAMPLE_RATE, who, text))
            if not (overlap and i % 2 == 0):
                silence = rng.normal(0, 0.004, int(rng.uniform(*gap) * SAMPLE_RATE)).astype(
                    np.float32
                )
                audio = np.concatenate([audio, silence])
        return np.concatenate([audio, np.zeros(2 * SAMPLE_RATE, np.float32)]), truth

    def segments(audio: np.ndarray):
        segmenter = Segmenter(
            load_vad_iterator(runtime.vad_threshold, silence_ms), runtime.max_segment_s
        )
        for offset in range(0, len(audio), WINDOW):
            for segment in segmenter.feed(audio[offset : offset + WINDOW]):
                end = (offset + WINDOW) / SAMPLE_RATE
                yield end - len(segment) / SAMPLE_RATE, end, segment

    def measure(turns, gap, overlap=False) -> Counter:
        audio, truth = table(turns, gap, overlap)
        heard = []
        for start, _, segment in segments(audio):
            for a, b, (label, _) in manager._identify(segment) or []:
                heard.append((start + a, start + b, label.replace("Mestre (Mestre)", "Mestre")))
        result: Counter = Counter()
        registered = {p.player_name for p in manager.store.list_participants()}
        for start, end, who, _ in truth:
            shares: Counter = Counter()  # quanto da fala ficou com cada nome
            for a, b, label in heard:
                if min(end, b) > max(start, a):
                    shares[label] += min(end, b) - max(start, a)
            label = shares.most_common(1)[0][0] if shares else "Mesa"
            if label == "Mesa":
                result["certo" if who not in registered else "Mesa"] += 1
            else:
                result["certo" if label == who else "nome errado"] += 1
        return result

    def report(title: str, result: Counter) -> None:
        total = sum(result.values())
        rest = ", ".join(f"{v} {k}" for k, v in result.most_common() if k != "certo")
        print(
            f"{title:44} certo {result['certo']:3}/{total:<3} ({result['certo'] / total:4.0%})  {rest}"
        )

    async def run() -> None:
        await manager.startup()
        print(f"pausa {silence_ms} ms | limiar {runtime.speaker_threshold}")
        enroll(PLAYERS)
        turns = [(who, LINES[who][i]) for i in range(4) for who in PLAYERS]
        short = [(PLAYERS[i % 5], text) for i, text in enumerate(SHORT * 3)]
        guests = [(who, line) for who in ("visitante 1", "visitante 2") for line in LINES[who]]
        report("1. cada um na sua vez, com pausa", measure(turns, (1.6, 2.5)))
        report("2. conversa rápida (pausas de 0,2 a 0,8 s)", measure(turns, (0.2, 0.8)))
        report("3. respostas curtas", measure(short, (1.6, 2.2)))
        report("4. um falando por cima do outro", measure(turns, (1.6, 2.2), overlap=True))
        report("5. visitantes sem cadastro (certo = Mesa)", measure(guests, (1.6, 2.2)))
        enroll(["Mestre"])
        only_gm = turns + guests
        report("6. só o mestre cadastrado", measure(only_gm, (1.6, 2.5)))

        transcriber = manager.transcriber
        detector = ActivationDetector(
            load_character(env.characters_dir, runtime.character).wake_words, cooldown_s=0
        )
        audio, _ = table([(who, call) for who in PLAYERS for call in CALLS], (1.6, 2.2))
        texts = [transcriber.transcribe(segment).text for _, _, segment in segments(audio)]
        called = sum(detector.analyze(t).activated for t in texts)
        missed = [t for t in texts if not detector.analyze(t).activated]
        print(
            f"{'7. chamar o Thorin por voz':44} certo {called:3}/{len(PLAYERS) * len(CALLS):<3} falhas: {missed[:4]}"
        )

    asyncio.run(run())


if __name__ == "__main__":
    main()
