"""Call an AI model. Every request may choose target (external/local/...), model and GPU use."""

import logging
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, status

from app.ai import (
    AIRouter,
    ChatMessage,
    ChatRequest,
    ProviderError,
    TargetNotConfiguredError,
    UnknownTargetError,
    get_ai_router,
)
from app.schemas import AIChatRequest, AIChatResponse, AITargetRead

router = APIRouter(prefix="/api/ai", tags=["ai"])
log = logging.getLogger(__name__)


@router.get("/targets", response_model=list[AITargetRead])
def list_targets(ai: AIRouter = Depends(get_ai_router)):
    """The configured AI targets (no keys)."""
    return ai.targets()


# A plain def: FastAPI runs it in a thread pool, so a slow model does not block the server.
@router.post("/chat", response_model=AIChatResponse)
def chat(payload: AIChatRequest, ai: AIRouter = Depends(get_ai_router)):
    messages = (
        [ChatMessage("user", payload.prompt)]
        if payload.prompt is not None
        else [ChatMessage(m.role, m.content) for m in payload.messages]
    )
    request = ChatRequest(
        messages=messages,
        system=payload.system,
        model=payload.model,
        max_tokens=payload.max_tokens,
        gpu=payload.gpu,
    )
    try:
        result = ai.chat(request, target=payload.target)
    except UnknownTargetError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    except TargetNotConfiguredError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error
    except ProviderError as error:
        log.warning("AI provider error: %s", error, exc_info=error.__cause__)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(error)) from error
    return asdict(result)
