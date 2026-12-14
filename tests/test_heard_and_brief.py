import asyncio

import numpy as np

from party_member.audio.playback import chime
from party_member.audio.vad import SAMPLE_RATE, WINDOW, Segmenter


class Speakers:
    def __init__(self):
        self.played = []

    def play(self, samples, rate, volume, stop):
        self.played.append(len(samples))
        return True


class Voice:
    def load(self): ...

    def synthesize(self, text, voice, speed=1.0):
        return np.zeros(10, dtype=np.float32), 24000


async def test_a_beep_says_she_heard_before_the_answer(manager, provider):
    manager._tts, manager._player = Voice(), Speakers()
    await manager.hear("O golem avança.")
    await asyncio.sleep(0.05)
    assert manager._player.played == []
    await manager.hear("Thorin, o que você faz?")
    await manager.wait_idle()
    assert manager._player.played[0] == len(chime())
    assert "uma ou duas frases curtas" in provider.calls[0][0]


async def test_without_voice_there_is_no_beep(manager):
    manager._player = Speakers()
    await manager.hear("Thorin, o que você faz?")
    await manager.wait_idle()
    assert manager._player.played == []


def test_long_talk_is_cut_at_a_quiet_spot():
    speaking = iter([{"start": 0}])
    segmenter = Segmenter(lambda window: next(speaking, None), max_segment_s=5, pre_roll_s=0.1)
    audio = np.full(6 * SAMPLE_RATE, 0.5, dtype=np.float32)
    quiet = 4 * SAMPLE_RATE  # uma respiração aos 4 s
    audio[quiet : quiet + 4 * WINDOW] = 0.0
    (first,) = segmenter.feed(audio)
    assert abs(len(first) - quiet) <= 4 * WINDOW
    assert len(segmenter.current()) + len(first) >= 6 * SAMPLE_RATE - WINDOW  # nada se perde
