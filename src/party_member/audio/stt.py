"""Transcricao local com Faster-Whisper (CTranslate2), CUDA com fallback para CPU."""

from __future__ import annotations

import ctypes
import importlib.util
import logging
import os
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

# Frases que o Whisper costuma "alucinar" sobre ruido ou silencio.
_HALLUCINATIONS = (
    "amara.org",
    "legendas pela comunidade",
    "legenda adriana",
    "inscreva-se no canal",
    "obrigado por assistir",
)


@dataclass
class Transcription:
    text: str
    segments: list[tuple[float, float, str]] = field(default_factory=list)
    words: list[tuple[float, float, str]] = field(default_factory=list)  # so quando pedidas


def _register_nvidia_libraries() -> None:
    """Expoe as DLLs/.so dos pacotes pip nvidia-* (extra `cuda`) ao CTranslate2."""
    if sys.platform == "darwin":
        return
    for package in ("nvidia.cublas", "nvidia.cudnn"):
        try:
            spec = importlib.util.find_spec(package)
        except ModuleNotFoundError:
            continue
        if not spec or not spec.submodule_search_locations:
            continue
        base = Path(next(iter(spec.submodule_search_locations)))
        try:
            if sys.platform == "win32":
                os.add_dll_directory(str(base / "bin"))
                os.environ["PATH"] = f"{base / 'bin'}{os.pathsep}{os.environ['PATH']}"
            else:
                for lib in sorted((base / "lib").glob("*.so*")):
                    ctypes.CDLL(str(lib), mode=ctypes.RTLD_GLOBAL)
        except OSError as error:
            log.warning("Nao foi possivel carregar %s: %s", package, error)


def cuda_available() -> bool:
    import ctranslate2

    try:
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


class Transcriber:
    # Uma inferencia por vez no processo: rascunho e texto final dividem a mesma GPU.
    _inference = threading.Lock()

    def __init__(
        self,
        model: str = "auto",
        device: str = "auto",
        compute_type: str = "auto",
        download_root: Path | None = None,
        hotwords: str = "",
    ):
        self.requested_model = model
        self.requested_device = device
        self.requested_compute = compute_type
        self.download_root = str(download_root) if download_root else None
        self.hotwords = hotwords
        self._model = None
        self._lock = threading.Lock()
        self.info: dict[str, str] = {}

    def _build(self, device: str) -> None:
        from faster_whisper import WhisperModel

        name = self.requested_model
        if name == "auto":
            name = "small" if device == "cpu" else "large-v3-turbo"
        compute = self.requested_compute
        if compute == "auto" or (device == "cpu" and "float16" in compute):
            compute = {"cuda": "int8_float16", "mps": "float16"}.get(device, "int8")
        options = {"device": device, "compute_type": compute, "download_root": self.download_root}
        try:
            self._model = WhisperModel(name, local_files_only=True, **options)  # offline
        except Exception:
            self._model = WhisperModel(name, **options)  # primeiro uso: baixa do Hugging Face
        self.info = {"model": name, "device": device, "compute_type": compute}

    def load(self) -> dict[str, str]:
        with self._lock:
            if self._model is None:
                _register_nvidia_libraries()
                device = self.requested_device
                if device == "auto":
                    device = "cuda" if cuda_available() else "cpu"
                try:
                    self._build(device)
                    if device != "cpu":  # erros de DLL/VRAM so aparecem na 1a inferencia
                        self._run(np.zeros(16000, dtype=np.float32))
                except Exception:
                    if device == "cpu":
                        raise
                    log.exception("Falha na GPU; usando CPU")
                    self._build("cpu")
        return self.info

    def _run(
        self, audio: np.ndarray, vad_filter: bool = False, beam_size: int = 5, words: bool = False
    ) -> list:
        assert self._model is not None
        segments, _ = self._model.transcribe(
            audio,
            language="pt",
            beam_size=beam_size,
            word_timestamps=words,
            condition_on_previous_text=False,
            vad_filter=vad_filter,  # falas da mesa ja chegam segmentadas pelo Silero
            hotwords=self.hotwords or None,
        )
        return list(segments)

    def transcribe(
        self, audio: np.ndarray, vad_filter: bool = False, beam_size: int = 5, words: bool = False
    ) -> Transcription:
        """`vad_filter` pula as pausas de uma gravacao longa que nao foi segmentada antes."""
        self.load()
        with self._inference:
            segments = self._run(audio, vad_filter, beam_size, words)
        kept, timed = [], []
        for segment in segments:
            text = segment.text.strip()
            if segment.no_speech_prob > 0.6 and segment.avg_logprob < -0.8:
                continue
            if not text or any(h in text.lower() for h in _HALLUCINATIONS):
                continue
            kept.append((segment.start, segment.end, text))
            if words:
                timed += [(w.start, w.end, w.word.strip()) for w in segment.words or []]
        return Transcription(" ".join(t for _, _, t in kept), kept, timed)
