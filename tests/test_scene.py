import numpy as np
import pytest

from party_member.audio.capture import AudioPipeline
from party_member.audio.recorder import Recorder
from party_member.audio.stt import Transcription
from party_member.audio.vad import Segmenter


class FakeMic:
    opened = 0

    def __init__(self, **kwargs):
        self.callback = kwargs["callback"]

    def start(self):
        FakeMic.opened += 1
        self.callback(np.ones((16000, 1), dtype=np.float32), 16000, None, None)

    def stop(self): ...
    def close(self):
        FakeMic.opened -= 1


class FakeSTT:
    text = "Estamos numa praia de pedras negras, à noite."

    def load(self): ...

    def transcribe(self, audio, vad_filter=False):
        assert len(audio) and vad_filter
        return Transcription(self.text)


@pytest.fixture
def narrator(manager):
    manager._transcriber = FakeSTT()
    manager._recorder_factory = lambda rate, device, limit: Recorder(
        rate, device, limit, stream_factory=FakeMic
    )
    return manager


async def test_narration_becomes_what_the_character_sees_without_llm(narrator, provider, store):
    with pytest.raises(PermissionError):
        await narrator.start_scene(consent=False)
    await narrator.start_scene(consent=True)
    assert narrator.status["scene"] == "recording" and FakeMic.opened == 1
    await narrator.stop_scene()
    assert FakeMic.opened == 0 and provider.calls == []
    assert store.get_session(narrator.session_id).situation == FakeSTT.text

    narrator.activate()
    await narrator.wait_idle()
    prompt = provider.calls[0][1]
    assert f"O que você está vendo agora: {FakeSTT.text}" in prompt
    assert prompt.count("pedras negras") == 1  # sem repetir na conversa recente


async def test_cancel_and_silence_keep_the_previous_scene(narrator, store):
    store.update_session(narrator.session_id, {"situation": "Na taverna."})
    await narrator.start_scene(consent=True)
    await narrator.cancel()
    assert FakeMic.opened == 0 and narrator.status["scene"] == "off"
    with pytest.raises(ValueError):
        await narrator.stop_scene()

    narrator._transcriber.text = ""
    await narrator.start_scene(consent=True)
    with pytest.raises(ValueError, match="mantida"):
        await narrator.stop_scene()
    assert store.get_session(narrator.session_id).situation == "Na taverna."


async def test_narration_reuses_the_open_mic_and_is_not_table_speech(narrator, store):
    class NoVAD:
        def __call__(self, window):
            return None

    pipeline = AudioPipeline(Segmenter(NoVAD()), FakeSTT(), lambda text, who: None)
    narrator.pipeline = pipeline
    await narrator.start_scene(consent=True)
    assert FakeMic.opened == 0 and pipeline.muted
    pipeline.feed(np.ones(800, dtype=np.float32))
    await narrator.stop_scene()
    assert pipeline.tap is None and not pipeline.muted
    assert [u.source for u in store.recent_utterances(narrator.session_id, 10)] == ["scene"]
