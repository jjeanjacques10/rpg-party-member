"""Reconhecimento de quem fala: compara a voz do trecho com as cadastradas (sherpa-onnx).

Nao e diarizacao: so reconhece quem gravou uma amostra. Trechos curtos, falas sobrepostas e
vozes parecidas podem errar; na duvida o resultado e "desconhecido".
"""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from .vad import SAMPLE_RATE

MODEL_FILE = "wespeaker_en_voxceleb_CAM++_LM.onnx"
SEGMENTATION_FILE = "pyannote-segmentation-3-0.onnx"
MIN_IDENTIFY_S = 1.0
MIN_ENROLL_S = 5.0


class VoiceEncoder:
    def __init__(self, models_dir: Path):
        self.path = models_dir / "speaker" / MODEL_FILE
        self.segmentation = models_dir / "speaker" / SEGMENTATION_FILE
        self._extractor = None
        self._diarizer = None
        self._lock = threading.Lock()

    def embed(self, audio: np.ndarray) -> np.ndarray:
        """Vetor normalizado que representa a voz de um trecho em 16 kHz."""
        with self._lock:
            if self._extractor is None:
                import sherpa_onnx

                if not self.path.exists():
                    raise RuntimeError("Modelo de voz ausente: rode scripts/download_models.py")
                config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                    model=str(self.path), num_threads=2
                )
                self._extractor = sherpa_onnx.SpeakerEmbeddingExtractor(config)
            stream = self._extractor.create_stream()
            stream.accept_waveform(SAMPLE_RATE, audio)
            stream.input_finished()
            vector = np.array(self._extractor.compute(stream), dtype=np.float32)
        return vector / np.linalg.norm(vector)

    def turns(self, audio: np.ndarray) -> list[tuple[float, float]]:
        """Pedacos que podem ser de pessoas diferentes: trocas vistas pela diarizacao OU pausas curtas.

        Cortar a mais nao faz mal (vizinhos da mesma pessoa sao reunidos depois); cortar a menos, sim.
        """
        from faster_whisper.vad import VadOptions, get_speech_timestamps

        options = VadOptions(min_silence_duration_ms=150, speech_pad_ms=60)
        speech = get_speech_timestamps(audio, options)
        cuts = [start for start, _ in self._diarize(audio)[1:]]
        cuts += [
            (before["end"] + after["start"]) / 2 / SAMPLE_RATE
            for before, after in zip(speech, speech[1:], strict=False)
        ]
        total = len(audio) / SAMPLE_RATE
        edges = [0.0]
        for cut in sorted(cuts):
            if cut - edges[-1] >= MIN_IDENTIFY_S and total - cut >= MIN_IDENTIFY_S:
                edges.append(cut)
        edges.append(total)
        return list(zip(edges, edges[1:], strict=False))

    def _diarize(self, audio: np.ndarray) -> list[tuple[float, float]]:
        """Turnos segundo a diarizacao do sherpa-onnx, em segundos."""
        whole = [(0.0, len(audio) / SAMPLE_RATE)]
        if not self.segmentation.exists():
            return whole
        with self._lock:
            if self._diarizer is None:
                import sherpa_onnx

                config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
                    segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
                        pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(
                            model=str(self.segmentation)
                        ),
                        num_threads=2,
                    ),
                    embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                        model=str(self.path), num_threads=2
                    ),
                    clustering=sherpa_onnx.FastClusteringConfig(num_clusters=-1, threshold=0.5),
                    min_duration_on=0.3,
                    min_duration_off=0.3,
                )
                self._diarizer = sherpa_onnx.OfflineSpeakerDiarization(config)
            found = self._diarizer.process(audio).sort_by_start_time()
        return [(turn.start, turn.end) for turn in found] or whole

    def enroll(self, audio: np.ndarray) -> np.ndarray:
        """Impressao de voz a partir de uma gravacao, ignorando as pausas."""
        from faster_whisper.vad import get_speech_timestamps

        parts = [audio[t["start"] : t["end"]] for t in get_speech_timestamps(audio)]
        speech = np.concatenate(parts) if parts else audio[:0]
        if len(speech) < MIN_ENROLL_S * SAMPLE_RATE:
            raise ValueError(
                "Voz muito curta: fale por pelo menos 10 segundos, sem outras pessoas."
            )
        return self.embed(speech)


def identify(
    vector: np.ndarray, voices: dict[int, np.ndarray], threshold: float, margin: float = 0.05
) -> int | None:
    """Id da voz mais parecida, se passar do limiar e se destacar da segunda."""
    ranked = sorted(((float(vector @ v), key) for key, v in voices.items()), reverse=True)
    if not ranked or ranked[0][0] < threshold:
        return None
    if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < margin:
        return None
    return ranked[0][1]
