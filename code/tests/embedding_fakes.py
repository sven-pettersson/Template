"""A fake AI router with deterministic embeddings (no real AI calls).

Each keyword gets its own axis, so a query about "apple" is closest to the
chunk that mentions apples. Vectors have DOCUMENT_EMBEDDING_DIM values.
"""

from app.ai.types import EmbeddingResult
from app.db import DOCUMENT_EMBEDDING_DIM

KEYWORDS = ("apple", "car", "ocean", "music")


def fake_vector(text: str, dim: int = DOCUMENT_EMBEDDING_DIM) -> list[float]:
    vector = [0.0] * dim
    vector[-1] = 0.05  # never a zero vector (cosine distance needs a length)
    for axis, word in enumerate(KEYWORDS):
        if word in text.lower():
            vector[axis] = 1.0
    return vector


class FakeEmbedRouter:
    def __init__(self, model="fake-embed", dim=DOCUMENT_EMBEDDING_DIM, error=None, vectors_per_text=1):
        self.model, self.dim, self.error, self.vectors_per_text = model, dim, error, vectors_per_text
        self.calls = []

    def embed(self, texts, target=None, model=None, gpu=None):
        self.calls.append((list(texts), target, model))
        if self.error:
            raise self.error
        vectors = [fake_vector(t, self.dim) for t in texts for _ in range(self.vectors_per_text)]
        return EmbeddingResult(vectors=vectors, target=target or "local", provider="fake",
                               model=model or self.model)
