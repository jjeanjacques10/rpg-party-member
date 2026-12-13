"""Baixa os modelos locais (Kokoro, Whisper e, opcionalmente, uma voz do Piper).

O Silero VAD ja vem dentro do pacote pip `silero-vad`.

    uv run python scripts/download_models.py                  # Kokoro + Whisper small
    uv run python scripts/download_models.py --whisper large-v3-turbo medium
    uv run python scripts/download_models.py --piper          # requer: uv sync --extra piper
"""

from __future__ import annotations

import argparse
import io
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

from party_member.audio.speakers import MODEL_FILE, SEGMENTATION_FILE
from party_member.config import EnvSettings

KOKORO_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")
SPEAKER_BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
SEGMENTATION_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-segmentation-models/"
    "sherpa-onnx-pyannote-segmentation-3-0.tar.bz2"
)


def fetch(url: str, target: Path) -> None:
    if target.exists():
        print(f"ok   {target.name}")
        return
    print(f"baixando {target.name} ...")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    urllib.request.urlretrieve(url, partial)
    partial.rename(target)


def fetch_segmentation(target: Path) -> None:
    """Modelo que separa os falantes; vem num pacote do qual so o .onnx e extraido."""
    if target.exists():
        print(f"ok   {target.name}")
        return
    print(f"baixando {target.name} ...")
    with urllib.request.urlopen(SEGMENTATION_URL) as response:
        with tarfile.open(fileobj=io.BytesIO(response.read()), mode="r:bz2") as archive:
            member = archive.extractfile("sherpa-onnx-pyannote-segmentation-3-0/model.onnx")
            assert member is not None
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(member.read())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--whisper", nargs="*", default=["small"])
    parser.add_argument("--piper", action="store_true")
    args = parser.parse_args()
    models = EnvSettings().models_dir

    for name in KOKORO_FILES:
        fetch(KOKORO_BASE + name, models / "kokoro" / name)

    fetch(SPEAKER_BASE + MODEL_FILE, models / "speaker" / MODEL_FILE)
    fetch_segmentation(models / "speaker" / SEGMENTATION_FILE)

    from faster_whisper import download_model

    for size in args.whisper:
        print(f"whisper {size} ...")
        download_model(size, cache_dir=str(models / "whisper"))

    if args.piper:
        folder = models / "piper"
        folder.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "piper.download_voices",
                "pt_BR-faber-medium",
                "--data-dir",
                str(folder),
            ],
            check=True,
        )
    print("Modelos prontos.")


if __name__ == "__main__":
    main()
