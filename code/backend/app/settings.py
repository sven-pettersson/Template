"""Runtime settings read from the environment.

get_settings() reads os.environ on every call, so tests can change values
with monkeypatch.setenv without reloading modules.
"""

import os
from dataclasses import dataclass

EDITABLE_ENVS = frozenset({"local", "test"})
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in TRUE_VALUES


def env_int(name: str, default: int, minimum: int = 1) -> int:
    try:
        value = int(os.getenv(name, ""))
    except ValueError:
        return default
    return max(value, minimum)


@dataclass(frozen=True)
class Settings:
    app_env: str
    auth_enabled: bool
    user_management_enabled: bool
    session_ttl_minutes: int
    admin_email: str
    admin_password: str
    pdf_max_mb: int

    @property
    def config_editable(self) -> bool:
        """The config page and PUT /api/config exist only in local and test."""
        return self.app_env in EDITABLE_ENVS


def get_settings() -> Settings:
    return Settings(
        app_env=os.getenv("APP_ENV", "local").strip().lower() or "local",
        auth_enabled=env_bool("AUTH_ENABLED"),
        user_management_enabled=env_bool("USER_MANAGEMENT_ENABLED"),
        session_ttl_minutes=env_int("SESSION_TTL_MINUTES", 60),
        admin_email=os.getenv("ADMIN_EMAIL", "admin@example.com").strip().lower(),
        admin_password=os.getenv("ADMIN_PASSWORD", ""),
        pdf_max_mb=env_int("PDF_MAX_MB", 10),
    )


# ---------- chunking ----------


@dataclass(frozen=True)
class ChunkSettings:
    size: int  # max characters per chunk
    overlap: int  # characters repeated at the start of the next chunk


def get_chunk_settings() -> ChunkSettings:
    """CHUNK_SIZE (default 1000, min 100) and CHUNK_OVERLAP (default 150, < size)."""
    size = env_int("CHUNK_SIZE", 1000, minimum=100)
    overlap = env_int("CHUNK_OVERLAP", 150, minimum=0)
    return ChunkSettings(size=size, overlap=min(overlap, size // 2))


@dataclass(frozen=True)
class AIChunkSettings:
    target: str  # AI target that analyses the text (chunking=rulebook)
    model: str  # "" = the target's default model
    window_chars: int  # characters sent per AI call
    max_chars: int  # longer documents fall back to fixed chunking (cost limit)


def get_ai_chunk_settings() -> AIChunkSettings:
    """AI_CHUNK_TARGET (default external), AI_CHUNK_MODEL, AI_CHUNK_WINDOW_CHARS
    (default 12000) and AI_CHUNK_MAX_CHARS (default 400000)."""
    return AIChunkSettings(
        target=os.getenv("AI_CHUNK_TARGET", "external").strip().lower() or "external",
        model=os.getenv("AI_CHUNK_MODEL", "").strip(),
        window_chars=env_int("AI_CHUNK_WINDOW_CHARS", 12000, minimum=2000),
        max_chars=env_int("AI_CHUNK_MAX_CHARS", 400000, minimum=1000),
    )


# ---------- AI ----------
# Each AI target (e.g. "external", "local") is a provider type + model + optional
# URL/key. Switching provider is a settings change only. See docs/ai.md.

AI_PROVIDER_TYPES = ("anthropic", "openai_compatible", "ollama")
GPU_MODES = ("auto", "on", "off")


@dataclass(frozen=True)
class AITargetSettings:
    name: str
    provider: str
    model: str
    base_url: str = ""
    api_key: str = ""
    embed_model: str = ""
    gpu: str = "auto"


@dataclass(frozen=True)
class AISettings:
    targets: dict[str, AITargetSettings]
    default_target: str
    embed_target: str
    timeout_seconds: int


_AI_DEFAULTS = {
    "external": {"provider": "anthropic", "model": "claude-opus-5-5"},
    "local": {"provider": "ollama", "model": "llama3.2", "embed_model": "nomic-embed-text"},
}


def _target_env(name: str, field: str, default: str = "") -> str:
    return os.getenv(f"AI_{name.upper()}_{field}", default).strip()


def get_ai_settings() -> AISettings:
    names = [n.strip().lower() for n in os.getenv("AI_TARGETS", "external,local").split(",") if n.strip()]
    targets = {}
    for name in names:
        defaults = _AI_DEFAULTS.get(name, {})
        gpu = _target_env(name, "GPU", "auto").lower() or "auto"
        targets[name] = AITargetSettings(
            name=name,
            provider=_target_env(name, "PROVIDER", defaults.get("provider", "")).lower(),
            model=_target_env(name, "MODEL", defaults.get("model", "")),
            base_url=_target_env(name, "BASE_URL").rstrip("/"),
            api_key=_target_env(name, "API_KEY"),
            embed_model=_target_env(name, "EMBED_MODEL", defaults.get("embed_model", "")),
            gpu=gpu if gpu in GPU_MODES else "auto",
        )
    default_target = os.getenv("AI_DEFAULT_TARGET", "external").strip().lower() or "external"
    embed_target = os.getenv("AI_EMBED_TARGET", "local").strip().lower() or "local"
    return AISettings(
        targets=targets,
        default_target=default_target,
        embed_target=embed_target,
        timeout_seconds=env_int("AI_TIMEOUT_SECONDS", 120),
    )
