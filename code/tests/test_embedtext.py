"""app.embedtext: model prefixes and context before the embedded text."""

import pytest

from app.embedtext import document_text, prefixes, query_text


@pytest.mark.parametrize("model", ["nomic-embed-text", "nomic-embed-text:latest", "library/Nomic-Embed-Text:v1.5"])
def test_nomic_gets_task_prefixes(model):
    assert prefixes(model) == ("search_document: ", "search_query: ")
    assert query_text("coal?", model) == "search_query: coal?"
    assert document_text("Rules – Page 3", "Coal is required.", model) == (
        "search_document: Rules – Page 3\n\nCoal is required.")


@pytest.mark.parametrize("model", ["text-embedding-3-small", "", None])
def test_other_models_get_no_prefix(model):
    assert query_text("coal?", model) == "coal?"
    assert document_text("", "Coal is required.", model) == "Coal is required."
