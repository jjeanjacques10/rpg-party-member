"""Passa uma gravacao pela mesma cadeia do microfone (Silero VAD + Faster-Whisper), tudo local.

    uv run --no-sync python scripts/transcribe_file.py data/exemplos/narracao.m4a

Mostra cada fala detectada, o tempo de transcricao e se ela chamaria o personagem.
Nao usa o LLM nem grava nada na campanha.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
from faster_whisper import decode_audio

from party_member.activation import ActivationDetector
from party_member.audio.stt import Transcriber
from party_member.audio.vad import SAMPLE_RATE, WINDOW, Segmenter, load_vad_iterator
from party_member.character import load_character
from party_member.config import EnvSettings, load_runtime


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("audio", type=Path)
    parser.add_argument("--model", help="small, medium ou large-v3-turbo")
    parser.add_argument("--silence-ms", type=int, help="pausa que encerra uma fala")
    args = parser.parse_args()
    env = EnvSettings()
    runtime = load_runtime(env.data_dir)
    character = load_character(env.characters_dir, runtime.character)

    audio = decode_audio(str(args.audio), sampling_rate=SAMPLE_RATE)
    padded = np.concatenate([audio, np.zeros(SAMPLE_RATE * 2, dtype=np.float32)])
    segmenter = Segmenter(
        load_vad_iterator(runtime.vad_threshold, args.silence_ms or runtime.vad_min_silence_ms),
        runtime.max_segment_s,
    )
    transcriber = Transcriber(
        args.model or runtime.stt_model,
        runtime.stt_device,
        runtime.stt_compute_type,
        env.models_dir / "whisper",
    )
    info = transcriber.load()
    detector = ActivationDetector(
        runtime.wake_words or character.wake_words,
        runtime.wake_min_confidence,
        runtime.wake_fuzziness,
        cooldown_s=0,
    )
    print(f"{len(audio) / SAMPLE_RATE:.1f}s de audio | {info['model']} em {info['device']}")

    spent = count = 0
    for offset in range(0, len(padded), WINDOW):
        for segment in segmenter.feed(padded[offset : offset + WINDOW]):
            end = (offset + WINDOW) / SAMPLE_RATE
            started = time.perf_counter()
            text = transcriber.transcribe(segment).text
            elapsed = time.perf_counter() - started
            spent, count = spent + elapsed, count + 1
            called = "  << CHAMOU" if detector.analyze(text).activated else ""
            print(
                f"[{end:6.1f}s] fala de {len(segment) / SAMPLE_RATE:4.1f}s, "
                f"transcrita em {elapsed:.1f}s: {text}{called}"
            )
    print(f"{count} falas, {spent:.1f}s de transcricao no total")


if __name__ == "__main__":
    main()
