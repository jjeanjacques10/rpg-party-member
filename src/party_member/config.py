"""Configuracao: segredos e infraestrutura vem do ambiente/.env; o resto e editavel na UI."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", env_ignore_empty=True)

    llm_provider: str = "anthropic"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"
    anthropic_effort: str = "low"
    anthropic_cache_ttl: str = "1h"
    claude_code_model: str = "claude-haiku-5-5"  # LLM_PROVIDER=claude-code (plano Pro/Max)
    claude_code_path: str = "claude"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = ""

    app_host: str = "127.0.0.1"
    app_port: int = 8765
    data_dir: Path = ROOT / "data"
    models_dir: Path = ROOT / "models"
    characters_dir: Path = ROOT / "characters"


class RuntimeSettings(BaseModel):
    """Preferencias da mesa, persistidas em data/settings.json (nunca contem segredos)."""

    character: str = "thorin"

    input_device: str | None = None
    output_device: str | None = None
    sample_rate: int = Field(default=16000, ge=8000, le=192000)

    wake_words: list[str] = []  # vazio = usar os da ficha
    wake_min_confidence: float = Field(default=0.7, ge=0, le=1)
    wake_fuzziness: float = Field(default=84, ge=50, le=100)
    wake_cooldown_s: float = Field(default=8.0, ge=0)
    followup_window_s: float = Field(default=2.5, ge=0)

    stt_model: str = "auto"  # auto | small | medium | large-v3-turbo
    stt_device: str = "auto"  # auto | cuda | cpu | mps (experimental)
    stt_compute_type: str = "auto"  # auto | float16 | int8_float16 | int8
    live_preview: bool = True  # rascunho enquanto a pessoa fala
    preview_model: str = "small"  # rapido; o texto final usa stt_model
    preview_interval_s: float = Field(default=1.0, ge=0, le=10)
    vad_threshold: float = Field(default=0.5, gt=0, lt=1)
    vad_min_silence_ms: int = Field(default=1200, ge=100, le=5000)
    max_segment_s: float = Field(default=15.0, ge=5, le=30)
    wake_chime: bool = True  # dois bipes quando ouve o proprio nome
    denoise: bool = False
    speaker_threshold: float = Field(default=0.5, gt=0, lt=1)  # similaridade minima de voz

    llm_provider: str = ""  # vazio = LLM_PROVIDER do .env
    llm_model: str = ""  # vazio = modelo do .env
    summary_provider: str = ""  # resumo de sessao; vazio = o mesmo das falas
    summary_model: str = ""
    import_provider: str = ""  # leitura de ficha em texto; vazio = o mesmo das falas
    import_model: str = ""
    fallback_api: bool = False  # se o plano falhar, usar a ANTHROPIC_API_KEY (pago)
    fallback_local: bool = True  # se o Claude falhar, responder com o Ollama
    live_recap: bool = True  # resumo da sessao refeito durante o jogo, para ele nao se perder
    recap_model: str = "claude-sonnet-5-5"  # ao pausar ou encerrar; vazio = o das falas
    filter_offgame: bool = False  # ocultar conversa fora do jogo
    filter_provider: str = "ollama"  # quem classifica; local por padrao
    filter_model: str = ""
    filter_pause_s: float = Field(default=6.0, ge=0, le=120)
    show_monsters: bool = False  # reconhecer monstros nas falas e mostrar imagem (sem LLM)
    dice_enabled: bool = True  # o personagem rola os proprios dados (ficha com bloco dnd5e)
    raise_hand: bool = False  # avisar (sem som) quando o personagem quiser contribuir
    hand_provider: str = "ollama"  # quem avalia; local por padrao, para nao gastar o plano
    hand_model: str = ""
    hand_pause_s: float = Field(default=5.0, ge=0, le=120)
    hand_interval_s: float = Field(default=60.0, ge=0, le=3600)
    hand_min_lines: int = Field(default=3, ge=1, le=50)
    max_output_tokens: int = Field(default=1024, ge=64, le=8192)  # inclui o raciocinio interno
    max_context_chars: int = Field(default=8000, ge=1000, le=100000)
    recent_segments: int = Field(default=100, ge=1, le=500)

    tts_engine: str = "kokoro"  # kokoro | piper | none
    tts_voice: str = ""  # vazio = voz da ficha
    tts_speed: float = Field(default=1.0, ge=0.5, le=2.0)
    tts_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    mute_mic_while_speaking: bool = True


def load_runtime(data_dir: Path) -> RuntimeSettings:
    path = data_dir / "settings.json"
    if path.exists():
        return RuntimeSettings.model_validate(json.loads(path.read_text(encoding="utf-8")))
    return RuntimeSettings()


def save_runtime(data_dir: Path, settings: RuntimeSettings) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "settings.json").write_text(settings.model_dump_json(indent=2), encoding="utf-8")
