"""Providers: request format and response parsing, without real network calls."""

import pytest

pytest.importorskip("anthropic")
pytest.importorskip("httpx2")

import json  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import anthropic  # noqa: E402
import httpx2 as httpx  # noqa: E402

from app.ai import ChatMessage, ChatRequest, ProviderError  # noqa: E402
from app.ai.anthropic_provider import FALLBACK_BETA, AnthropicProvider  # noqa: E402
from app.ai.ollama_provider import OllamaProvider  # noqa: E402
from app.ai.openai_compatible_provider import OpenAICompatibleProvider  # noqa: E402
from app.settings import AITargetSettings  # noqa: E402


def http_client(handler):
    """An httpx2 client whose requests go to handler(request) -> Response."""
    return httpx.Client(transport=httpx.MockTransport(handler))


def recorder(response_json, status=200):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(status, json=response_json)

    return seen, handler


def chat_request(**kwargs):
    return ChatRequest(messages=[ChatMessage("user", "Hello")], **kwargs)


# ---------- Ollama ----------

OLLAMA = AITargetSettings("local", "ollama", "llama3.2", base_url="http://ollama:11434", embed_model="nomic", gpu="auto")


def test_ollama_chat_request_and_response():
    seen, handler = recorder({"model": "llama3.2", "message": {"role": "assistant", "content": "Hi!"},
                              "done_reason": "stop", "prompt_eval_count": 5, "eval_count": 2})
    provider = OllamaProvider(OLLAMA, 30, http_client(handler))
    result = provider.chat(chat_request(system="Be brief", max_tokens=100))
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == "http://ollama:11434/api/chat"
    assert body["messages"] == [{"role": "system", "content": "Be brief"}, {"role": "user", "content": "Hello"}]
    assert body["stream"] is False
    assert body["options"] == {"num_predict": 100}  # gpu auto -> no num_gpu
    assert (result.text, result.provider, result.target, result.input_tokens, result.output_tokens) == (
        "Hi!", "ollama", "local", 5, 2)


@pytest.mark.parametrize(("setting", "per_call", "expected"), [
    ("off", None, 0), ("on", None, 999), ("auto", None, None),
    ("auto", "off", 0), ("off", "on", 999), ("on", "auto", None),
])
def test_ollama_gpu_setting_and_per_call_override(setting, per_call, expected):
    seen, handler = recorder({"message": {"content": "x"}})
    settings = AITargetSettings("local", "ollama", "llama3.2", gpu=setting)
    OllamaProvider(settings, 30, http_client(handler)).chat(chat_request(gpu=per_call))
    assert json.loads(seen[0].content)["options"].get("num_gpu") == expected


def test_ollama_embed():
    seen, handler = recorder({"embeddings": [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]})
    result = OllamaProvider(OLLAMA, 30, http_client(handler)).embed(["a", "b"])
    assert str(seen[0].url) == "http://ollama:11434/api/embed"
    assert json.loads(seen[0].content) == {"model": "nomic", "input": ["a", "b"]}
    assert (result.dimensions, len(result.vectors), result.model) == (3, 2, "nomic")


# ---------- OpenAI-compatible (OpenAI, AnythingLLM, ...) ----------

OPENAI = AITargetSettings("external", "openai_compatible", "gpt-x", base_url="https://api.example.com/v1", api_key="sk-test")


def test_openai_compatible_chat():
    seen, handler = recorder({"model": "gpt-x", "choices": [{"message": {"content": "Hej"}, "finish_reason": "stop"}],
                              "usage": {"prompt_tokens": 7, "completion_tokens": 1}})
    result = OpenAICompatibleProvider(OPENAI, 30, http_client(handler)).chat(chat_request(model="other", max_tokens=50))
    request = seen[0]
    assert str(request.url) == "https://api.example.com/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-test"
    assert json.loads(request.content) == {"model": "other", "messages": [{"role": "user", "content": "Hello"}],
                                           "max_tokens": 50}
    assert (result.text, result.stop_reason, result.input_tokens) == ("Hej", "stop", 7)


def test_openai_compatible_without_key_sends_no_auth_header():
    seen, handler = recorder({"choices": [{"message": {"content": "x"}}]})
    settings = AITargetSettings("local", "openai_compatible", "ws", base_url="http://anythingllm:3001/api/v1/openai")
    OpenAICompatibleProvider(settings, 30, http_client(handler)).chat(chat_request())
    assert "authorization" not in seen[0].headers


def test_openai_compatible_embed_keeps_order():
    seen, handler = recorder({"data": [{"index": 1, "embedding": [2.0]}, {"index": 0, "embedding": [1.0]}]})
    result = OpenAICompatibleProvider(OPENAI, 30, http_client(handler)).embed(["a", "b"], model="emb")
    assert result.vectors == [[1.0], [2.0]]
    assert str(seen[0].url) == "https://api.example.com/v1/embeddings"


# ---------- errors for HTTP providers ----------

@pytest.mark.parametrize("provider_class,settings", [(OllamaProvider, OLLAMA), (OpenAICompatibleProvider, OPENAI)])
@pytest.mark.parametrize("handler,message", [
    (lambda r: httpx.Response(500, json={"error": "boom"}), "returned 500"),
    (lambda r: httpx.Response(200, text="not json"), "invalid JSON"),
    (lambda r: httpx.Response(200, json={"unexpected": True}), "unexpected response"),
])
def test_http_errors_become_provider_errors(provider_class, settings, handler, message):
    with pytest.raises(ProviderError, match=message):
        provider_class(settings, 30, http_client(handler)).chat(chat_request())


@pytest.mark.parametrize("error", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow")])
def test_network_errors_become_provider_errors(error):
    def handler(request):
        raise error

    with pytest.raises(ProviderError):
        OllamaProvider(OLLAMA, 30, http_client(handler)).chat(chat_request())


# ---------- Anthropic ----------

ANTHROPIC = AITargetSettings("external", "anthropic", "claude-opus-5-5", api_key="sk-ant-test")


class FakeMessages:
    def __init__(self, response=None, error=None):
        self.calls, self.response, self.error = [], response, error

    def create(self, **params):
        self.calls.append(params)
        if self.error:
            raise self.error
        return self.response


def fake_client(messages):
    return SimpleNamespace(beta=SimpleNamespace(messages=messages))


def anthropic_response(stop_reason="end_turn", text="Svar"):
    return SimpleNamespace(
        model="claude-opus-5-5",
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=12, output_tokens=3),
    )


def test_anthropic_request_parameters_and_response():
    messages = FakeMessages(anthropic_response())
    provider = AnthropicProvider(ANTHROPIC, 30, client=fake_client(messages))
    result = provider.chat(chat_request(system="Svara kort", max_tokens=200))
    params = messages.calls[0]
    assert params["model"] == "claude-opus-5-5"
    assert params["max_tokens"] == 200
    assert params["system"] == "Svara kort"
    assert params["messages"] == [{"role": "user", "content": "Hello"}]
    assert params["betas"] == [FALLBACK_BETA] and params["fallbacks"] == "default"
    assert "thinking" not in params and "temperature" not in params
    assert (result.text, result.provider, result.input_tokens, result.output_tokens) == ("Svar", "anthropic", 12, 3)


def test_anthropic_model_per_call_and_no_system():
    messages = FakeMessages(anthropic_response())
    AnthropicProvider(ANTHROPIC, 30, client=fake_client(messages)).chat(chat_request(model="claude-haiku-5-5"))
    assert messages.calls[0]["model"] == "claude-haiku-5-5"
    assert "system" not in messages.calls[0]


def test_anthropic_refusal_is_returned_not_raised():
    messages = FakeMessages(anthropic_response(stop_reason="refusal", text=""))
    result = AnthropicProvider(ANTHROPIC, 30, client=fake_client(messages)).chat(chat_request())
    assert (result.stop_reason, result.text) == ("refusal", "")


@pytest.mark.parametrize("error", [
    anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com")),
    anthropic.APIStatusError("rate limited", response=httpx.Response(
        429, request=httpx.Request("POST", "https://api.anthropic.com")), body=None),
])
def test_anthropic_errors_become_provider_errors(error):
    messages = FakeMessages(error=error)
    with pytest.raises(ProviderError):
        AnthropicProvider(ANTHROPIC, 30, client=fake_client(messages)).chat(chat_request())


def test_anthropic_api_key_never_in_error_message():
    error = anthropic.APIStatusError("bad", response=httpx.Response(
        401, request=httpx.Request("POST", "https://api.anthropic.com")), body=None)
    with pytest.raises(ProviderError) as info:
        AnthropicProvider(ANTHROPIC, 30, client=fake_client(FakeMessages(error=error))).chat(chat_request())
    assert "sk-ant-test" not in str(info.value)
