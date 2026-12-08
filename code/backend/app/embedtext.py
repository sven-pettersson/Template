"""The exact text that is embedded: model-specific prefixes plus the chunk's context.

Some embedding models are trained with task prefixes and give better matches
with them. nomic-embed-text expects "search_document: " before stored text and
"search_query: " before a query. Models not listed here get no prefix.
"""

# Model name without tag or namespace -> (document prefix, query prefix).
EMBED_PREFIXES = {
    "nomic-embed-text": ("search_document: ", "search_query: "),
}


def _base_name(model: str | None) -> str:
    return (model or "").split("/")[-1].split(":")[0].strip().lower()


def prefixes(model: str | None) -> tuple[str, str]:
    return EMBED_PREFIXES.get(_base_name(model), ("", ""))


def document_text(context: str, text: str, model: str | None) -> str:
    """Prefix, then the context (document, page, AI title/summary), then the text."""
    body = f"{context}\n\n{text}" if context else text
    return prefixes(model)[0] + body


def query_text(query: str, model: str | None) -> str:
    return prefixes(model)[1] + query
