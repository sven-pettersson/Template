"""Local models via Ollama's HTTP API (provider type "ollama")."""

from app.ai.http_provider import HTTPProvider
from app.ai.types import ChatRequest, ChatResult, EmbeddingResult, ProviderError

# num_gpu = number of model layers offloaded to the GPU.
GPU_LAYERS = {"off": 0, "on": 999}


class OllamaProvider(HTTPProvider):
    type_name = "ollama"
    capabilities = frozenset({"chat", "embed"})
    runs_locally = True
    default_base_url = "http://host.docker.internal:11434"

    def _options(self, gpu: str | None) -> dict:
        mode = gpu or self.settings.gpu
        return {"num_gpu": GPU_LAYERS[mode]} if mode in GPU_LAYERS else {}

    def chat(self, request: ChatRequest) -> ChatResult:
        model = request.model or self.settings.model
        messages = ([{"role": "system", "content": request.system}] if request.system else []) + [
            {"role": m.role, "content": m.content} for m in request.messages
        ]
        options = {"num_predict": request.max_tokens, **self._options(request.gpu)}
        data = self._post("/api/chat", {"model": model, "messages": messages, "stream": False, "options": options})
        try:
            text = data["message"]["content"]
        except (KeyError, TypeError) as error:
            raise ProviderError("ollama returned an unexpected response") from error
        return self._result(
            text,
            data.get("model", model),
            stop_reason=data.get("done_reason"),
            input_tokens=data.get("prompt_eval_count"),
            output_tokens=data.get("eval_count"),
        )

    def embed(self, texts: list[str], model: str | None = None, gpu: str | None = None) -> EmbeddingResult:
        model = model or self.settings.embed_model or self.settings.model
        payload = {"model": model, "input": texts}
        if options := self._options(gpu):
            payload["options"] = options
        data = self._post("/api/embed", payload)
        try:
            vectors = data["embeddings"]
        except (KeyError, TypeError) as error:
            raise ProviderError("ollama returned an unexpected response") from error
        return EmbeddingResult(vectors=vectors, target=self.settings.name, provider=self.type_name, model=model)
