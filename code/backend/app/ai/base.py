"""The interface every AI provider implements."""

from abc import ABC, abstractmethod

from app.ai.types import CapabilityNotSupportedError, ChatRequest, ChatResult, EmbeddingResult
from app.settings import AITargetSettings


class AIProvider(ABC):
    """One configured backend (Claude, an OpenAI-compatible API, Ollama, ...).

    A provider is created per target from AITargetSettings. chat() is required;
    embed() is optional and raises CapabilityNotSupportedError by default.
    """

    type_name: str = ""
    capabilities: frozenset[str] = frozenset({"chat"})
    runs_locally: bool = False  # True when the GPU setting applies

    def __init__(self, settings: AITargetSettings, timeout_seconds: int):
        self.settings = settings
        self.timeout_seconds = timeout_seconds

    def missing_settings(self) -> list[str]:
        """Names of settings that must be set before the target can be used."""
        return [] if self.settings.model else ["MODEL"]

    def is_configured(self) -> bool:
        return not self.missing_settings()

    @abstractmethod
    def chat(self, request: ChatRequest) -> ChatResult: ...

    def embed(self, texts: list[str], model: str | None = None) -> EmbeddingResult:
        raise CapabilityNotSupportedError(f"Provider {self.type_name!r} does not support embeddings")

    def _result(self, text: str, model: str, **kwargs) -> ChatResult:
        return ChatResult(text=text, target=self.settings.name, provider=self.type_name, model=model, **kwargs)
