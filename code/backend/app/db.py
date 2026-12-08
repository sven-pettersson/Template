"""Database connection, session handling and schema setup."""

import logging
import os
from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://app:app@localhost:5432/app"
)
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "3"))  # items (example data)
# Vector size of document_chunks.embedding. Must match the embedding model
# (768 for nomic-embed-text). Changing it requires recreating document_chunks.
DOCUMENT_EMBEDDING_DIM = int(os.getenv("DOCUMENT_EMBEDDING_DIM", "768"))

log = logging.getLogger(__name__)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    """Enable pgvector and create missing tables."""
    # Import models so they are registered on Base.metadata.
    from app import models  # noqa: F401

    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    _warn_on_dimension_mismatch()


def _warn_on_dimension_mismatch() -> None:
    """create_all never alters an existing table, so say so if the size changed."""
    with engine.connect() as connection:
        column_type = connection.scalar(text(
            "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
            "WHERE attrelid = to_regclass('document_chunks') AND attname = 'embedding'"
        ))
    expected = f"vector({DOCUMENT_EMBEDDING_DIM})"
    if column_type and column_type != expected:
        log.warning(
            "document_chunks.embedding is %s but DOCUMENT_EMBEDDING_DIM=%s. "
            "Drop the table (DROP TABLE document_chunks) or run /db-reset, then reindex.",
            column_type, DOCUMENT_EMBEDDING_DIM,
        )


def get_db() -> Iterator[Session]:
    """FastAPI dependency that yields one session per request."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
