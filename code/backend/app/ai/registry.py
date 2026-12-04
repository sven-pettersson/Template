"""Provider types by name. To add one: write an AIProvider subclass, add it here."""

from app.ai.anthropic_provider import AnthropicProvider
from app.ai.base import AIProvider
from app.ai.ollama_provider import OllamaProvider
from app.ai.openai_compatible_provider import OpenAICompatibleProvider
from app.settings import AI_PROVIDER_TYPES, AITargetSettings

PROVIDERS: dict[str, type[AIProvider]] = {
    "anthropic": AnthropicProvider,
    "openai_compatible": OpenAICompatibleProvider,
    "ollama": OllamaProvider,
}
assert set(PROVIDERS) == set(AI_PROVIDER_TYPES)


def build_provider(settings: AITargetSettings, timeout_seconds: int) -> AIProvider:
    try:
        provider_class = PROVIDERS[settings.provider]
    except KeyError:
        raise ValueError(
            f"AI_{settings.name.upper()}_PROVIDER={settings.provider!r} is not a known provider type. "
            f"Use one of: {', '.join(sorted(PROVIDERS))}"
        ) from None
    return provider_class(settings, timeout_seconds)
