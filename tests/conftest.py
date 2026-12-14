from __future__ import annotations

import shutil

import pytest

from party_member.config import ROOT, EnvSettings, RuntimeSettings
from party_member.db import open_database
from party_member.events import EventBus
from party_member.llm import LLMProvider, LLMResponse
from party_member.memory import CampaignStore
from party_member.session import SessionManager


class FakeProvider(LLMProvider):
    name = "fake"
    model = "fake-1"

    def __init__(self, text: str = "Eu vou na frente."):
        self.text = text
        self.calls: list[tuple[str, str]] = []

    async def generate_response(self, system, user, max_tokens, json_schema=None, attachments=None):
        self.calls.append((system, user))
        return LLMResponse(self.text, self.name, self.model, input_tokens=100, output_tokens=10)

    async def health_check(self):
        return True, "ok"

    async def estimate_tokens(self, system, user):
        return 1


@pytest.fixture
def env(tmp_path):
    shutil.copytree(ROOT / "tests" / "fixtures" / "characters", tmp_path / "characters")
    return EnvSettings(
        _env_file=None,  # type: ignore[call-arg]
        data_dir=tmp_path / "data",
        models_dir=ROOT / "models",
        characters_dir=tmp_path / "characters",
    )


@pytest.fixture
def store(env):
    return CampaignStore(open_database(env.data_dir / "test.db"))


@pytest.fixture
def provider():
    return FakeProvider()


@pytest.fixture
async def manager(env, store, provider):
    runtime = RuntimeSettings(
        tts_engine="none", followup_window_s=0.1, wake_cooldown_s=0, live_preview=False
    )
    session = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    await session.startup()
    await session.start_session()
    yield session
    await session.shutdown()
