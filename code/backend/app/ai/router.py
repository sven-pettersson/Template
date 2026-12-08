"""AIRouter: picks the target (and with it provider, model, GPU use) per call."""

from dataclasses import replace
from functools import lru_cache

from app.ai.base import AIProvider
from app.ai.registry import build_provider
from app.ai.types import (
    ChatRequest,
    ChatResult,
    EmbeddingResult,
    TargetNotConfiguredError,
    UnknownTargetError,
)
from app.settings import AISettings, get_ai_settings


class AIRouter:
    def __init__(self, settings: AISettings, providers: dict[str, AIProvider] | None = None):
        self.settings = settings
        self.providers = providers if providers is not None else {
            name: build_provider(target, settings.timeout_seconds)
            for name, target in settings.targets.items()
        }

    def provider(self, target: str | None = None) -> AIProvider:
        name = (target or self.settings.default_target).lower()
        provider = self.providers.get(name)
        if provider is None:
            raise UnknownTargetError(f"Unknown AI target {name!r}. Known: {', '.join(self.providers)}")
        if missing := provider.missing_settings():
            settings_names = ", ".join(f"AI_{name.upper()}_{field}" for field in missing)
            raise TargetNotConfiguredError(f"AI target {name!r} is not configured (set {settings_names})")
        return provider

    def chat(self, request: ChatRequest, target: str | None = None) -> ChatResult:
        """Send a chat request to the given target (default: AI_DEFAULT_TARGET)."""
        provider = self.provider(target)
        if not provider.runs_locally and request.gpu is not None:
            request = replace(request, gpu=None)  # GPU choice only applies to local models
        return provider.chat(request)

    def embed(self, texts: list[str], target: str | None = None, model: str | None = None,
              gpu: str | None = None) -> EmbeddingResult:
        """Embed texts with the given target (default: AI_EMBED_TARGET). For RAG."""
        provider = self.provider(target or self.settings.embed_target)
        if provider.runs_locally:
            return provider.embed(texts, model=model, gpu=gpu)
        return provider.embed(texts, model=model)

    def embed_model(self, target: str | None = None, model: str | None = None) -> str:
        """Name of the model embed() uses with these arguments (to pick text prefixes)."""
        if model:
            return model
        return self.provider(target or self.settings.embed_target).settings.embed_model

    def targets(self) -> list[dict]:
        """Public description of every target. Never includes keys."""
        return [
            {
                "name": name,
                "provider": provider.type_name,
                "model": provider.settings.model,
                "embed_model": provider.settings.embed_model or None,
                "configured": provider.is_configured(),
                "missing": [f"AI_{name.upper()}_{f}" for f in provider.missing_settings()],
                "capabilities": sorted(provider.capabilities),
                "runs_locally": provider.runs_locally,
                "gpu": provider.settings.gpu if provider.runs_locally else None,
                "default": name == self.settings.default_target,
                "embed_default": name == self.settings.embed_target,
            }
            for name, provider in self.providers.items()
        ]


@lru_cache
def _cached_router() -> AIRouter:
    return AIRouter(get_ai_settings())


def get_ai_router() -> AIRouter:
    """The application's router, built once from the AI_* settings."""
    return _cached_router()
