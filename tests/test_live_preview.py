import asyncio
import time

import numpy as np

from party_member.audio.capture import AudioPipeline
from party_member.audio.recorder import Recorder
from party_member.audio.stt import Transcription
from party_member.audio.vad import WINDOW, Segmenter


class EnergyVAD:
    speaking = False

    def __call__(self, window):
        loud = bool(np.abs(window).max() > 0.1)
        if loud != self.speaking:
            self.speaking = loud
            return {"start": 0} if loud else {"end": 0}
        return None


class Fake:
    def __init__(self, text):
        self.text = text

    def load(self): ...

    def transcribe(self, audio, vad_filter=False, beam_size=5):
        return Transcription(self.text)


class Stream:
    def __init__(self, **kwargs):
        self.callback = kwargs.get("callback")

    def start(self): ...
    def stop(self): ...
    def close(self): ...


def wait_for(condition):
    deadline = time.time() + 3
    while not condition() and time.time() < deadline:
        time.sleep(0.02)
    assert condition()


def test_draft_appears_while_speaking_and_gives_way_to_the_final_text():
    events = []
    pipeline = AudioPipeline(
        Segmenter(EnergyVAD()),
        Fake("texto final"),
        lambda text, who: events.append(("final", text)),
        stream_factory=Stream,
        preview=Fake("rascunho"),
        on_partial=lambda text: events.append(("partial", text)),
        preview_interval_s=0,
    )
    pipeline.start()
    pipeline.feed(np.ones(WINDOW * 40, dtype=np.float32))  # ainda falando
    wait_for(lambda: ("partial", "rascunho") in events)
    assert not any(kind == "final" for kind, _ in events)
    pipeline.feed(np.zeros(WINDOW * 3, dtype=np.float32))  # pausa
    wait_for(lambda: events[-1] == ("partial", ""))
    pipeline.stop()
    assert [e for e in events if e[0] == "final"] == [("final", "texto final")]
    assert events[-2] == ("final", "texto final")


async def test_narration_shows_a_draft_that_is_never_stored(manager, store):
    class Mic(Stream):
        def start(self):
            self.callback(np.ones((32000, 1), dtype=np.float32), 32000, None, None)

    manager.runtime = manager.runtime.model_copy(
        update={"live_preview": True, "preview_interval_s": 0.02}
    )
    manager._preview = Fake("uma praia...")
    manager._transcriber = Fake("Uma praia de pedras negras.")
    manager._recorder_factory = lambda rate, device, limit: Recorder(
        rate, device, limit, stream_factory=Mic
    )
    events = manager.bus.subscribe()
    await manager.start_scene(consent=True)
    await asyncio.sleep(0.2)
    assert store.recent_utterances(manager.session_id, 10) == []
    await manager.stop_scene()
    await asyncio.sleep(0.05)
    partials = []
    while not events.empty():
        event = events.get_nowait()
        if event["type"] == "partial":
            partials.append(event["data"]["text"])
    assert "uma praia..." in partials and partials[-1] == ""
    assert [u.content for u in store.recent_utterances(manager.session_id, 10)] == [
        "Uma praia de pedras negras."
    ]
