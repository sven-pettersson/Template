"""/api/ai: chat with target/model/gpu per request, using a fake router (no real AI calls)."""

import pytest

from app.ai import ProviderError, TargetNotConfiguredError, UnknownTargetError, get_ai_router
from app.ai.types import ChatResult
from app.main import app


class FakeRouter:
    def __init__(self, error=None):
        self.calls, self.error = [], error

    def chat(self, request, target=None):
        self.calls.append((request, target))
        if self.error:
            raise self.error
        return ChatResult(text="answer", target=target or "external", provider="fake",
                          model=request.model or "default-model", stop_reason="end_turn",
                          input_tokens=3, output_tokens=1)

    def targets(self):
        return [{"name": "external", "provider": "anthropic", "model": "m", "embed_model": None,
                 "configured": False, "missing": ["AI_EXTERNAL_API_KEY"], "capabilities": ["chat"],
                 "runs_locally": False, "gpu": None, "default": True, "embed_default": False}]


@pytest.fixture
def fake_router(db_client):
    router = FakeRouter()
    app.dependency_overrides[get_ai_router] = lambda: router
    return router


def test_prompt_with_target_model_and_gpu(db_client, fake_router):
    response = db_client.post("/api/ai/chat", json={
        "prompt": "Hej", "system": "Kort", "target": "local", "model": "llama3.1", "gpu": "off", "max_tokens": 50})
    assert response.status_code == 200
    assert response.json() == {"text": "answer", "target": "local", "provider": "fake", "model": "llama3.1",
                               "stop_reason": "end_turn", "input_tokens": 3, "output_tokens": 1}
    request, target = fake_router.calls[0]
    assert target == "local"
    assert (request.model, request.gpu, request.max_tokens, request.system) == ("llama3.1", "off", 50, "Kort")
    assert [(m.role, m.content) for m in request.messages] == [("user", "Hej")]


def test_messages_conversation_and_defaults(db_client, fake_router):
    db_client.post("/api/ai/chat", json={"messages": [
        {"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}]})
    request, target = fake_router.calls[0]
    assert target is None and request.model is None and request.gpu is None and request.max_tokens == 16000
    assert [m.role for m in request.messages] == ["user", "assistant", "user"]


@pytest.mark.parametrize("body", [
    {},
    {"prompt": "a", "messages": [{"role": "user", "content": "b"}]},
    {"prompt": ""},
    {"messages": []},
    {"messages": [{"role": "system", "content": "x"}]},
    {"prompt": "a", "gpu": "maybe"},
    {"prompt": "a", "max_tokens": 0},
    {"prompt": "a", "max_tokens": 32001},
    {"prompt": "x" * 200_001},
    {"messages": [{"role": "user", "content": "x"}] * 101},
], ids=["empty", "both", "empty-prompt", "no-messages", "bad-role", "bad-gpu", "zero-tokens",
        "too-many-tokens", "too-long", "too-many-messages"])
def test_invalid_requests_give_422(db_client, fake_router, body):
    assert db_client.post("/api/ai/chat", json=body).status_code == 422
    assert fake_router.calls == []


@pytest.mark.parametrize(("error", "status"), [
    (UnknownTargetError("Unknown AI target 'x'"), 422),
    (TargetNotConfiguredError("AI target 'external' is not configured (set AI_EXTERNAL_API_KEY)"), 503),
    (ProviderError("ollama returned 500"), 502),
])
def test_router_errors_map_to_status(db_client, error, status):
    app.dependency_overrides[get_ai_router] = lambda: FakeRouter(error)
    response = db_client.post("/api/ai/chat", json={"prompt": "hi"})
    assert response.status_code == status
    assert response.json()["detail"] == str(error)


def test_targets_list(db_client, fake_router):
    body = db_client.get("/api/ai/targets").json()
    assert body[0]["name"] == "external" and body[0]["missing"] == ["AI_EXTERNAL_API_KEY"]


def test_requires_token_when_auth_is_on(db_client, fake_router, make_user, login, auth_on):
    assert db_client.post("/api/ai/chat", json={"prompt": "hi"}).status_code == 401
    assert db_client.get("/api/ai/targets").status_code == 401
    make_user("a@example.com")
    assert db_client.post("/api/ai/chat", json={"prompt": "hi"}, headers=login("a@example.com")).status_code == 200
