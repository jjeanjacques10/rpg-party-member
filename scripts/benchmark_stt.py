"""Compara modelos e compute types do Faster-Whisper neste computador.

    uv run python scripts/benchmark_stt.py                       # audio sintetico (Kokoro)
    uv run python scripts/benchmark_stt.py --audio mesa.wav --reference mesa.txt

Prefira uma gravacao real da sua mesa: voz sintetica e limpa demais e superestima a qualidade.
RTF = tempo de transcricao / duracao do audio (menor e melhor).
"""

from __future__ import annotations

import argparse
import re
import subprocess
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr
from rapidfuzz.distance import Levenshtein

from party_member.activation import plain
from party_member.audio.stt import Transcriber, cuda_available
from party_member.config import EnvSettings
from party_member.tts import create_tts

TEXT = (
    "Voces chegam na entrada da mina e encontram marcas estranhas na parede de pedra. "
    "O prefeito Aldo disse que tres mineradores sumiram na semana passada. "
    "Thorin, o que voce acha que devemos fazer agora?"
)
SPOKEN = (
    "Vocês chegam na entrada da mina e encontram marcas estranhas na parede de pedra. "
    "O prefeito Aldo disse que três mineradores sumiram na semana passada. "
    "Thorin, o que você acha que devemos fazer agora?"
)


def words(text: str) -> list[str]:
    return re.findall(r"\w+", plain(text))


def gpu_memory_mb() -> int | None:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return int(out.splitlines()[0])
    except (OSError, subprocess.CalledProcessError, ValueError):
        return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--models", nargs="*", default=["small", "medium", "large-v3-turbo"])
    parser.add_argument("--compute", nargs="*")
    parser.add_argument("--save-audio", type=Path)
    parser.add_argument("--device", help="forca cuda, cpu ou mps")
    args = parser.parse_args()
    env = EnvSettings()

    if args.audio:
        audio, rate = sf.read(args.audio, dtype="float32", always_2d=True)
        audio = audio[:, 0]
        reference = args.reference.read_text(encoding="utf-8") if args.reference else ""
    else:
        tts = create_tts("kokoro", env.models_dir)
        assert tts is not None
        audio, rate = tts.synthesize(SPOKEN, "pf_dora", 1.0)
        reference = TEXT
    if rate != 16000:
        audio = soxr.resample(audio, rate, 16000).astype(np.float32)
    if args.save_audio:
        sf.write(args.save_audio, audio, 16000)
    duration = len(audio) / 16000

    device = args.device or ("cuda" if cuda_available() else "cpu")
    computes = args.compute or {"cuda": ["float16", "int8_float16"], "mps": ["float16"]}.get(
        device, ["int8"]
    )
    print(f"dispositivo={device}  audio={duration:.1f}s")
    print(
        f"{'modelo':16} {'compute':13} {'carga s':>7} {'transc s':>8} {'RTF':>5} {'WER':>6} {'VRAM MB':>8}"
    )
    for model in args.models:
        for compute in computes:
            before = gpu_memory_mb()
            engine = Transcriber(model, device, compute, env.models_dir / "whisper")
            started = time.perf_counter()
            info = engine.load()
            loaded = time.perf_counter() - started
            engine.transcribe(audio)  # aquecimento
            started = time.perf_counter()
            text = engine.transcribe(audio).text
            elapsed = time.perf_counter() - started
            after = gpu_memory_mb()
            wer = (
                f"{Levenshtein.distance(words(reference), words(text)) / len(words(reference)):.1%}"
                if reference
                else "-"
            )
            vram = str(after - before) if before is not None and after is not None else "-"
            print(
                f"{model:16} {info['compute_type']:13} {loaded:7.1f} {elapsed:8.2f} "
                f"{elapsed / duration:5.2f} {wer:>6} {vram:>8}"
            )


if __name__ == "__main__":
    main()
