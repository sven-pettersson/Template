"""Any OpenAI-compatible API (provider type "openai_compatible").

Works with OpenAI, Mistral, Groq, Together, OpenRouter, AnythingLLM
(base URL .../api/v1/openai, model = workspace slug), LM Studio, vLLM, ...
"""

from app.ai.http_provider import HTTPProvider
from app.ai.types import ChatRequest, ChatResult, EmbeddingResult, ProviderError


class OpenAICompatibleProvider(HTTPProvider):
    type_name = "openai_compatible"
    capabilities = frozenset({"chat", "embed"})

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.settings.api_key}"} if self.settings.api_key else {}

    def chat(self, request: ChatRequest) -> ChatResult:
        model = request.model or self.settings.model
        messages = ([{"role": "system", "content": request.system}] if request.system else []) + [
            {"role": m.role, "content": m.content} for m in request.messages
        ]
        data = self._post("/chat/completions", {"model": model, "messages": messages, "max_tokens": request.max_tokens})
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as error:
            raise ProviderError("openai_compatible returned an unexpected response") from error
        usage = data.get("usage") or {}
        return self._result(
            text,
            data.get("model", model),
            stop_reason=choice.get("finish_reason"),
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
        )

    def embed(self, texts: list[str], model: str | None = None, gpu: str | None = None) -> EmbeddingResult:
        model = model or self.settings.embed_model or self.settings.model
        data = self._post("/embeddings", {"model": model, "input": texts})
        try:
            vectors = [item["embedding"] for item in sorted(data["data"], key=lambda d: d.get("index", 0))]
        except (KeyError, TypeError) as error:
            raise ProviderError("openai_compatible returned an unexpected response") from error
        return EmbeddingResult(vectors=vectors, target=self.settings.name, provider=self.type_name, model=model)
