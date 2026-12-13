"""Cadeia real: Kokoro fala em portugues -> Silero segmenta -> Faster-Whisper transcreve."""

import numpy as np
import pytest
import soxr

from party_member.activation import ActivationDetector
from party_member.audio.stt import Transcriber
from party_member.audio.vad import SAMPLE_RATE, Segmenter, load_vad_iterator
from party_member.config import ROOT
from party_member.tts import create_tts

MODELS = ROOT / "models"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not (MODELS / "kokoro" / "kokoro-v1.0.onnx").exists() or not (MODELS / "whisper").exists(),
        reason="rode scripts/download_models.py",
    ),
]


def test_portuguese_speech_is_segmented_transcribed_and_detected():
    tts = create_tts("kokoro", MODELS)
    audio = []
    for text, voice in [
        ("Vocês encontram uma porta de pedra no fundo da mina.", "pf_dora"),
        ("Thorin, o que você acha disso?", "pm_alex"),
    ]:
        samples, rate = tts.synthesize(text, voice, 1.0)
        audio += [soxr.resample(samples, rate, SAMPLE_RATE), np.zeros(SAMPLE_RATE, np.float32)]

    segmenter = Segmenter(load_vad_iterator(0.5, 700))
    segments = segmenter.feed(np.concatenate(audio).astype(np.float32))
    assert len(segments) == 2

    transcriber = Transcriber("small", "cpu", download_root=MODELS / "whisper")
    first, second = (transcriber.transcribe(s).text for s in segments)
    assert "porta de pedra" in first.lower()
    assert ActivationDetector(["Thorin"]).analyze(second).activated, second
