"""Provider-neutral AI access. Use get_ai_router() and never call an SDK directly.

    from app.ai import ChatMessage, ChatRequest, get_ai_router

    router = get_ai_router()
    result = router.chat(ChatRequest(messages=[ChatMessage("user", "Hi")]), target="local")

Targets, providers, models and GPU use are configured with AI_* settings;
every call may override target, model and gpu. See docs/ai.md.
"""

from app.ai.router import AIRouter, get_ai_router
from app.ai.types import (
    AIError,
    CapabilityNotSupportedError,
    ChatMessage,
    ChatRequest,
    ChatResult,
    EmbeddingResult,
    ProviderError,
    TargetNotConfiguredError,
    UnknownTargetError,
)

__all__ = [
    "AIError", "AIRouter", "CapabilityNotSupportedError", "ChatMessage", "ChatRequest",
    "ChatResult", "EmbeddingResult", "ProviderError", "TargetNotConfiguredError",
    "UnknownTargetError", "get_ai_router",
]
