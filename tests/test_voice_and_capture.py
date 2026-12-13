import asyncio
import threading
import time

import numpy as np

from party_member.audio.capture import AudioPipeline
from party_member.audio.playback import Player
from party_member.audio.stt import Transcription
from party_member.audio.vad import WINDOW, Segmenter
from party_member.tts import speakable, split_sentences


class FakeStream:
    def __init__(self, **kwargs):
        self.callback = kwargs.get("callback")
        self.written = 0
        self.aborted = False

    def start(self): ...
    def stop(self): ...
    def close(self): ...

    def abort(self):
        self.aborted = True

    def write(self, block):
        self.written += len(block)
        time.sleep(0.01)


class EnergyVAD:
    """Imita o VADIterator: sinal != 0 e fala."""

    speaking = False

    def __call__(self, window):
        loud = bool(np.abs(window).max() > 0.1)
        if loud != self.speaking:
            self.speaking = loud
            return {"start": 0} if loud else {"end": 0}
        return None


def speech(windows):
    return np.ones(WINDOW * windows, dtype=np.float32)


def silence(windows):
    return np.zeros(WINDOW * windows, dtype=np.float32)


def test_segmenter_skips_silence_and_keeps_pre_roll():
    segmenter = Segmenter(EnergyVAD(), pre_roll_s=0.1)
    assert segmenter.feed(silence(100)) == []
    segments = segmenter.feed(np.concatenate([speech(20), silence(3)]))
    assert len(segments) == 1
    assert len(segments[0]) == (3 + 20 + 1) * WINDOW  # pre-roll + fala + janela do fim


def test_segmenter_cuts_very_long_speech():
    segmenter = Segmenter(EnergyVAD(), max_segment_s=1.0)
    assert len(segmenter.feed(speech(100))) >= 2
    assert segmenter.in_speech


def test_slow_transcription_does_not_block_capture():
    class SlowTranscriber:
        def load(self): ...

        def transcribe(self, audio):
            time.sleep(0.5)
            return Transcription("ola")

    heard = []
    pipeline = AudioPipeline(
        Segmenter(EnergyVAD()),
        SlowTranscriber(),
        lambda text, who: heard.append(text),
        stream_factory=FakeStream,
    )
    pipeline.start()
    started = time.perf_counter()
    for _ in range(3):
        pipeline.feed(speech(20))
        pipeline.feed(silence(5))
    assert time.perf_counter() - started < 0.1
    deadline = time.time() + 5
    while len(heard) < 3 and time.time() < deadline:
        time.sleep(0.05)
    pipeline.stop()
    assert heard == ["ola"] * 3


def test_playback_can_be_interrupted():
    stream = FakeStream()
    player = Player(stream_factory=lambda **kwargs: stream)
    stop = threading.Event()
    threading.Timer(0.05, stop.set).start()
    finished = player.play(np.zeros(16000 * 5, dtype=np.float32), 16000, 1.0, stop)
    assert not finished and stream.aborted and stream.written < 16000 * 5


async def test_cancel_interrupts_speech_and_unmutes_mic(manager):
    class FakeTTS:
        def synthesize(self, text, voice, speed):
            return np.zeros(16000 * 5, dtype=np.float32), 16000

    stream = FakeStream()
    manager._tts = FakeTTS()
    manager._player = Player(stream_factory=lambda **kwargs: stream)
    manager.pipeline = type("P", (), {"muted": False, "in_speech": False, "stop": lambda s: None})()
    manager.activate()
    while manager.status["tts"] != "speaking" or not stream.written:  # noqa: ASYNC110
        await asyncio.sleep(0.01)
    assert manager.pipeline.muted
    await asyncio.wait_for(manager.cancel(), 3)
    assert stream.aborted and not manager.pipeline.muted and manager.status["tts"] == "idle"


def test_only_the_speech_is_read_aloud():
    assert speakable("*coça a barba* **Não** confio nisso. (baixo) 🪓") == "Não confio nisso."
    assert split_sentences("Não. Eu vou na frente, fiquem atrás. Agora!") == [
        "Não. Eu vou na frente, fiquem atrás.",
        "Agora!",
    ]
