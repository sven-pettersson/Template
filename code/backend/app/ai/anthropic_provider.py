"""Claude via the official Anthropic SDK (provider type "anthropic")."""

import anthropic

from app.ai.base import AIProvider
from app.ai.types import ChatRequest, ChatResult, ProviderError

# Server-side refusal fallback: if the model declines, the API retries on a
# suitable model within the same call (see docs/ai.md).
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider(AIProvider):
    type_name = "anthropic"

    def __init__(self, settings, timeout_seconds, client=None):
        super().__init__(settings, timeout_seconds)
        self._client = client

    def missing_settings(self) -> list[str]:
        return super().missing_settings() + ([] if self.settings.api_key else ["API_KEY"])

    @property
    def client(self):
        if self._client is None:
            kwargs = {"api_key": self.settings.api_key, "timeout": float(self.timeout_seconds)}
            if self.settings.base_url:
                kwargs["base_url"] = self.settings.base_url
            self._client = anthropic.Anthropic(**kwargs)
        return self._client

    def chat(self, request: ChatRequest) -> ChatResult:
        model = request.model or self.settings.model
        params = {
            "model": model,
            "max_tokens": request.max_tokens,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "betas": [FALLBACK_BETA],
            "fallbacks": "default",
        }
        if request.system:
            params["system"] = request.system
        try:
            response = self.client.beta.messages.create(**params)
        except anthropic.APIConnectionError as error:  # includes timeouts
            raise ProviderError("Could not reach the Anthropic API") from error
        except anthropic.APIStatusError as error:
            raise ProviderError(f"Anthropic API returned {error.status_code}") from error

        text = "".join(block.text for block in response.content if block.type == "text")
        usage = response.usage
        return self._result(
            text,
            response.model,
            stop_reason=response.stop_reason,
            input_tokens=getattr(usage, "input_tokens", None),
            output_tokens=getattr(usage, "output_tokens", None),
        )
