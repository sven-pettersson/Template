"""code/libs/rag_eval.py: the metric functions (no network)."""

import pytest

from rag_eval import first_relevant_rank, hit_at_k, keyword_score, pages_of, reciprocal_rank, summarize, summary_row


def hit(text="", page=None, pages=None):
    meta = {}
    if page is not None:
        meta["page"] = page
    if pages is not None:
        meta["pages"] = pages
    return {"text": text, "metadata": meta}


def test_pages_of_prefers_the_ai_page_list():
    assert pages_of(hit(page=3, pages=[3, 4])) == {3, 4}
    assert pages_of(hit(page=2)) == {2}
    assert pages_of(hit()) == set()


def test_evidence_decides_relevance_ignoring_case_and_whitespace():
    item = {"evidence": ["spent the least money"], "expected_pages": [4]}
    hits = [hit("Other text", page=4), hit("The player who Spent the least\nmoney goes first", page=4)]
    assert first_relevant_rank(hits, item) == 2  # page 4 alone is not enough
    assert first_relevant_rank(hits[:1], item) is None


def test_pages_decide_relevance_without_evidence():
    item = {"expected_pages": [5]}
    assert first_relevant_rank([hit(page=4), hit(pages=[4, 5])], item) == 2


def test_rank_metrics():
    assert (hit_at_k(1, 1), hit_at_k(3, 1), hit_at_k(3, 3), hit_at_k(None, 5)) == (True, False, True, False)
    assert (reciprocal_rank(1), reciprocal_rank(4), reciprocal_rank(None)) == (1.0, 0.25, 0.0)


def test_keyword_score_with_alternatives():
    assert keyword_score("Take a loan of 30 and lose INCOME.", ["30", "income"]) == 1.0
    assert keyword_score("You need beer.", ["öl|beer", "handlare|merchant"]) == 0.5
    assert keyword_score("anything", []) == 1.0


def test_summarize_and_row():
    results = [{"rank": 1, "keywords": 1.0}, {"rank": 4, "keywords": 0.5}, {"rank": None, "keywords": None}]
    summary = summarize(results)
    assert summary["hit@1"] == pytest.approx(1 / 3)
    assert summary["hit@5"] == pytest.approx(2 / 3)
    assert summary["mrr"] == pytest.approx((1 + 0.25) / 3)
    assert summary["answer_keywords"] == pytest.approx(0.75)  # only answered questions
    assert summary_row("A", summary) == "| A | 33% | 33% | 67% | 0.42 | 75% |"
    assert summarize([]) == {}


def test_summary_row_without_answers():
    assert summary_row("B", summarize([{"rank": 2, "keywords": None}])).endswith("| 0.50 | – |")
