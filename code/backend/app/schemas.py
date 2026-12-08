"""Request and response models used by the API (and shown in Swagger)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.db import EMBEDDING_DIM


def _check_dim(value: list[float] | None) -> list[float] | None:
    if value is not None and len(value) != EMBEDDING_DIM:
        raise ValueError(
            f"embedding must have {EMBEDDING_DIM} values, got {len(value)}"
        )
    if value is not None and not any(value):
        # Cosine distance is undefined for a zero vector.
        raise ValueError("embedding must not be all zeros")
    return value


class ItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    embedding: list[float] | None = Field(
        default=None, description=f"Optional vector with {EMBEDDING_DIM} values"
    )

    _validate_embedding = field_validator("embedding")(_check_dim)


class ItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    embedding: list[float] | None

    @field_validator("embedding", mode="before")
    @classmethod
    def _to_list(cls, value):
        # pgvector returns a numpy array; convert it to a plain list.
        return None if value is None else [float(x) for x in value]


class SearchRequest(BaseModel):
    embedding: list[float] = Field(
        description=f"Query vector with {EMBEDDING_DIM} values"
    )
    limit: int = Field(default=5, ge=1, le=100)

    _validate_embedding = field_validator("embedding")(_check_dim)


class SearchResult(ItemRead):
    distance: float = Field(description="Cosine distance, 0 = same direction")


# ---------- auth, users and config ----------

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class LoginRequest(BaseModel):
    email: str = Field(max_length=254, examples=["admin@example.com"])
    password: str = Field(max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


class UserCreate(BaseModel):
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN, examples=["user@example.com"])
    password: str = Field(min_length=8, max_length=200)
    is_admin: bool = False

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    is_admin: bool
    is_root: bool
    created_at: datetime


class ConfigRead(BaseModel):
    app_env: str
    editable: bool = Field(description="True only in local and test: the config page exists")
    auth_enabled: bool
    user_management_enabled: bool
    session_ttl_minutes: int


class ConfigUpdate(BaseModel):
    auth_enabled: bool
    user_management_enabled: bool

    @model_validator(mode="after")
    def _users_need_auth(self):
        if self.user_management_enabled and not self.auth_enabled:
            raise ValueError("user management requires login to be enabled")
        return self


# ---------- pdf ----------


class PdfTextRead(BaseModel):
    filename: str
    page_count: int
    pages: list[str] = Field(description="Text per page; empty for pages without a text layer")
    text: str = Field(description="All pages joined with a blank line")
    has_text: bool = Field(description="False when no page has text, e.g. a scanned PDF")


# ---------- documents ----------


class SectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    kind: str
    label: str | None
    text: str
    metadata: dict = Field(validation_alias="meta")
    char_count: int


class DocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_type: str
    title: str
    filename: str | None
    mime_type: str
    size_bytes: int
    sha256: str
    metadata: dict = Field(validation_alias="meta")
    created_by: int | None
    created_at: datetime
    section_count: int = 0
    chunk_count: int = 0
    embedded_count: int = 0  # chunks that have an embedding


class DocumentRead(DocumentSummary):
    sections: list[SectionRead]
    # Only set by upload: why embedding failed (the chunks are stored anyway).
    embedding_error: str | None = None


class IndexRead(BaseModel):
    document_id: int
    chunk_count: int
    embedded_count: int
    embedding_model: str | None
    embedding_error: str | None
    chunking: str  # strategy actually used: fixed or rulebook
    chunking_model: str | None = None  # AI model that chose the chunks
    chunking_warning: str | None = None  # why AI chunking fell back to fixed


SearchMode = Literal["vector", "text", "hybrid"]


class DocumentSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=50)
    document_ids: list[int] | None = Field(default=None, max_length=1000)
    # Must be the same target/model that embedded the documents (default AI_EMBED_TARGET).
    target: str | None = None
    model: str | None = None
    # hybrid = vector + full-text search merged (best in general); vector or text alone.
    mode: SearchMode = "hybrid"

    @field_validator("query")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query must not be blank")
        return value


class DocumentSearchHit(BaseModel):
    chunk_id: int
    document_id: int
    document_title: str
    section_id: int
    section_label: str | None
    metadata: dict  # AI chunks: title, rule_id, kind, summary, keywords, pages
    context: str = ""  # what was embedded before the text (document, page, AI summary)
    text: str
    distance: float  # cosine distance, 0 = same direction
    score: float  # 1 - distance
    rank: float  # fused rank (Reciprocal Rank Fusion), the sort order


class DocumentAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=20)  # number of chunks given as sources
    document_ids: list[int] | None = Field(default=None, max_length=1000)
    # Chat model that writes the answer (default AI_DEFAULT_TARGET).
    target: str | None = None
    model: str | None = None
    # Embedding model for the search: must be the one that embedded the documents.
    embed_target: str | None = None
    embed_model: str | None = None
    search_mode: SearchMode = "hybrid"

    @field_validator("question")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("question must not be blank")
        return value


class DocumentAnswer(BaseModel):
    answer: str
    sources: list[DocumentSearchHit]  # [1] in the answer is sources[0]
    model: str | None  # null when no source was found and no model was asked
    target: str | None


# ---------- AI ----------

MAX_AI_CHARS = 200_000


class AIChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class AIChatRequest(BaseModel):
    """Either `prompt` (one user message) or `messages` (a conversation)."""

    prompt: str | None = Field(default=None, min_length=1, examples=["Summarize RAG in one sentence."])
    messages: list[AIChatMessage] | None = Field(default=None, min_length=1, max_length=100)
    system: str | None = None
    target: str | None = Field(default=None, description="external, local, ... (default: AI_DEFAULT_TARGET)")
    model: str | None = Field(default=None, max_length=200, description="Default: AI_<TARGET>_MODEL")
    gpu: Literal["auto", "on", "off"] | None = Field(default=None, description="Local models only")
    max_tokens: int = Field(default=16000, ge=1, le=32000)

    @model_validator(mode="after")
    def _prompt_or_messages(self):
        if (self.prompt is None) == (self.messages is None):
            raise ValueError("give exactly one of prompt or messages")
        total = len(self.prompt or "") + len(self.system or "") + sum(len(m.content) for m in self.messages or [])
        if total > MAX_AI_CHARS:
            raise ValueError(f"the request is longer than {MAX_AI_CHARS} characters")
        return self


class AIChatResponse(BaseModel):
    text: str
    target: str
    provider: str
    model: str
    stop_reason: str | None
    input_tokens: int | None
    output_tokens: int | None


class AITargetRead(BaseModel):
    name: str
    provider: str
    model: str
    embed_model: str | None
    configured: bool
    missing: list[str]
    capabilities: list[str]
    runs_locally: bool
    gpu: str | None
    default: bool
    embed_default: bool
