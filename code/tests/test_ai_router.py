"""AIRouter: routing per call, configuration checks and the public target list."""

import pytest

pytest.importorskip("anthropic")
pytest.importorskip("httpx2")

import os  # noqa: E402


from app.ai import (
    AIRouter,
    CapabilityNotSupportedError,
    ChatMessage,
    ChatRequest,
    TargetNotConfiguredError,
    UnknownTargetError,
)
from app.ai.anthropic_provider import AnthropicProvider  # noqa: E402
from app.ai.base import AIProvider  # noqa: E402
from app.ai.ollama_provider import OllamaProvider  # noqa: E402
from app.ai.openai_compatible_provider import OpenAICompatibleProvider  # noqa: E402
from app.ai.registry import build_provider  # noqa: E402
from app.ai.types import ChatResult  # noqa: E402
from app.settings import AISettings, AITargetSettings, get_ai_settings  # noqa: E402


@pytest.fixture(autouse=True)
def clean_ai_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith("AI_"):
            monkeypatch.delenv(name)


class RecordingProvider(AIProvider):
    """Remembers the request instead of calling anything."""

    def __init__(self, settings, runs_locally=False):
        super().__init__(settings, 5)
        self.type_name = settings.provider
        self.runs_locally = runs_locally
        self.requests = []

    def chat(self, request):
        self.requests.append(request)
        return ChatResult(text="ok", target=self.settings.name, provider=self.type_name,
                          model=request.model or self.settings.model)


def make_router(**overrides):
    external = AITargetSettings("external", "anthropic", "claude-opus-5-5", api_key="key")
    local = AITargetSettings("local", "ollama", "llama3.2", gpu="on")
    settings = AISettings({"external": external, "local": local}, "external", "local", 5)
    providers = {"external": RecordingProvider(external), "local": RecordingProvider(local, runs_locally=True)}
    providers.update(overrides)
    return AIRouter(settings, providers), providers


def request(**kwargs):
    return ChatRequest(messages=[ChatMessage("user", "hi")], **kwargs)


def test_default_target_is_used_when_none_given():
    router, providers = make_router()
    assert router.chat(request()).target == "external"
    assert len(providers["external"].requests) == 1


def test_target_and_model_per_call():
    router, providers = make_router()
    result = router.chat(request(model="llama3.1:70b"), target="LOCAL")
    assert (result.target, result.model) == ("local", "llama3.1:70b")
    assert providers["local"].requests[0].model == "llama3.1:70b"


def test_gpu_is_dropped_for_cloud_providers_and_kept_for_local():
    router, providers = make_router()
    router.chat(request(gpu="off"), target="external")
    router.chat(request(gpu="off"), target="local")
    assert providers["external"].requests[0].gpu is None
    assert providers["local"].requests[0].gpu == "off"


def test_unknown_target():
    router, _ = make_router()
    with pytest.raises(UnknownTargetError, match="nope"):
        router.chat(request(), target="nope")


def test_target_without_api_key_is_not_configured():
    no_key = AITargetSettings("external", "anthropic", "claude-opus-5-5")
    router, _ = make_router(external=AnthropicProvider(no_key, 5))
    with pytest.raises(TargetNotConfiguredError, match="AI_EXTERNAL_API_KEY"):
        router.chat(request())


def test_openai_compatible_needs_base_url():
    settings = AITargetSettings("external", "openai_compatible", "m", api_key="k")
    assert OpenAICompatibleProvider(settings, 5).missing_settings() == ["BASE_URL"]


def test_ollama_has_default_base_url_and_needs_no_key():
    provider = OllamaProvider(AITargetSettings("local", "ollama", "llama3.2"), 5)
    assert provider.is_configured()
    assert provider.base_url == "http://host.docker.internal:11434"


def test_embeddings_not_supported_by_anthropic():
    settings = AITargetSettings("external", "anthropic", "claude-opus-5-5", api_key="key")
    router, _ = make_router(external=AnthropicProvider(settings, 5))
    with pytest.raises(CapabilityNotSupportedError):
        router.embed(["text"], target="external")


def test_targets_never_expose_keys():
    router, _ = make_router()
    described = router.targets()
    assert [t["name"] for t in described] == ["external", "local"]
    assert "key" not in str(described).replace("api_key", "")
    assert all("api_key" not in t for t in described)
    local = described[1]
    assert (local["gpu"], local["runs_locally"], local["default"], local["embed_default"]) == ("on", True, False, True)


@pytest.mark.parametrize(
    ("provider", "expected"),
    [("anthropic", AnthropicProvider), ("openai_compatible", OpenAICompatibleProvider), ("ollama", OllamaProvider)],
)
def test_provider_type_from_settings(monkeypatch, provider, expected):
    monkeypatch.setenv("AI_EXTERNAL_PROVIDER", provider)
    settings = get_ai_settings()
    assert isinstance(AIRouter(settings).providers["external"], expected)


def test_unknown_provider_type_gives_clear_error():
    with pytest.raises(ValueError, match="AI_EXTERNAL_PROVIDER='openia'"):
        build_provider(AITargetSettings("external", "openia", "m"), 5)
