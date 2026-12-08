"""AI settings: targets, provider types and GPU come from AI_* environment variables."""

import os

import pytest

from app.settings import get_ai_settings


@pytest.fixture(autouse=True)
def clean_ai_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith("AI_"):
            monkeypatch.delenv(name)


def test_defaults():
    settings = get_ai_settings()
    assert list(settings.targets) == ["external", "local"]
    assert settings.default_target == "external"
    assert settings.embed_target == "local"
    assert settings.timeout_seconds == 120
    external, local = settings.targets["external"], settings.targets["local"]
    assert (external.provider, external.model, external.api_key) == ("anthropic", "claude-opus-5-5", "")
    assert (local.provider, local.model, local.embed_model, local.gpu) == ("ollama", "llama3.2", "nomic-embed-text", "auto")


def test_switch_external_provider_with_settings_only(monkeypatch):
    monkeypatch.setenv("AI_EXTERNAL_PROVIDER", "OpenAI_Compatible")
    monkeypatch.setenv("AI_EXTERNAL_MODEL", "some-model")
    monkeypatch.setenv("AI_EXTERNAL_BASE_URL", "https://api.example.com/v1/")
    monkeypatch.setenv("AI_EXTERNAL_API_KEY", " secret ")
    external = get_ai_settings().targets["external"]
    assert external.provider == "openai_compatible"
    assert external.model == "some-model"
    assert external.base_url == "https://api.example.com/v1"  # trailing slash removed
    assert external.api_key == "secret"


def test_extra_target(monkeypatch):
    monkeypatch.setenv("AI_TARGETS", "external, local, Fast")
    monkeypatch.setenv("AI_FAST_PROVIDER", "ollama")
    monkeypatch.setenv("AI_FAST_MODEL", "phi3")
    monkeypatch.setenv("AI_DEFAULT_TARGET", "FAST")
    settings = get_ai_settings()
    assert list(settings.targets) == ["external", "local", "fast"]
    assert settings.targets["fast"].model == "phi3"
    assert settings.default_target == "fast"


@pytest.mark.parametrize(("value", "expected"), [("on", "on"), ("OFF", "off"), ("auto", "auto"), ("", "auto"), ("maybe", "auto")])
def test_gpu_setting(monkeypatch, value, expected):
    monkeypatch.setenv("AI_LOCAL_GPU", value)
    assert get_ai_settings().targets["local"].gpu == expected
