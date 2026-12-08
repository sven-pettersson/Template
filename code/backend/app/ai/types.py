"""Data types and errors shared by all AI providers."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "user" or "assistant"
    content: str


@dataclass(frozen=True)
class ChatRequest:
    messages: list[ChatMessage]
    system: str | None = None
    model: str | None = None  # None = the target's default model
    max_tokens: int = 16000
    gpu: str | None = None  # "auto" | "on" | "off"; None = the target's setting


@dataclass(frozen=True)
class ChatResult:
    text: str
    target: str
    provider: str
    model: str
    stop_reason: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: list[list[float]]
    target: str
    provider: str
    model: str
    dimensions: int = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "dimensions", len(self.vectors[0]) if self.vectors else 0)


class AIError(Exception):
    """Base class for AI errors."""


class UnknownTargetError(AIError):
    """The requested target is not in AI_TARGETS."""


class TargetNotConfiguredError(AIError):
    """The target lacks something it needs (API key, base URL, model)."""


class CapabilityNotSupportedError(AIError):
    """The provider cannot do this (e.g. embeddings)."""


class ProviderError(AIError):
    """The provider answered with an error or could not be reached."""
