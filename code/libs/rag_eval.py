"""Measure how well document search and RAG answers work (stdlib only).

Runs against the running API with real models, so it is not a pytest. The
question bank gives, per question, exact evidence phrases from the source (a
hit counts only if its chunk text contains one; without evidence, the
expected pages count) and keywords a good answer contains. Results are
retrieval metrics (hit@k, MRR) and the share of keywords found in the answers.

    python code/libs/rag_eval.py --dataset code/settings/eval/brass-birmingham.json \
        --document 314 --config "A: fixed, vector" [--index fixed|rulebook] \
        [--mode vector|text|hybrid] [--answers local] [--out results.md]

--index re-indexes the document first (rulebook calls the external AI: costs money).
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request

KS = (1, 3, 5)


# ---------- metrics (pure) ----------

def pages_of(hit: dict) -> set[int]:
    """Pages a search hit covers: metadata.pages (AI chunks) or metadata.page."""
    meta = hit.get("metadata") or {}
    if meta.get("pages"):
        return {int(p) for p in meta["pages"]}
    return {int(meta["page"])} if meta.get("page") is not None else set()


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def is_relevant(hit: dict, item: dict) -> bool:
    """The hit's text contains an evidence phrase, or (without evidence) is on an expected page."""
    if item.get("evidence"):
        text = _normalize(hit.get("text", ""))
        return any(_normalize(phrase) in text for phrase in item["evidence"])
    return bool(pages_of(hit) & set(item.get("expected_pages", [])))


def first_relevant_rank(hits: list[dict], item: dict) -> int | None:
    """1-based rank of the first relevant hit, or None."""
    for rank, hit in enumerate(hits, start=1):
        if is_relevant(hit, item):
            return rank
    return None


def hit_at_k(rank: int | None, k: int) -> bool:
    return rank is not None and rank <= k


def reciprocal_rank(rank: int | None) -> float:
    return 1 / rank if rank else 0.0


def keyword_score(answer: str, keywords: list[str]) -> float:
    """Share of keywords found in the answer (case-insensitive). 'a|b' = a or b."""
    if not keywords:
        return 1.0
    text = answer.lower()
    found = sum(any(alt.strip().lower() in text for alt in kw.split("|")) for kw in keywords)
    return found / len(keywords)


def summarize(results: list[dict]) -> dict:
    """Averages over the questions: hit@k, MRR and (if answered) keyword score."""
    n = len(results)
    if n == 0:
        return {}
    summary = {f"hit@{k}": sum(hit_at_k(r["rank"], k) for r in results) / n for k in KS}
    summary["mrr"] = sum(reciprocal_rank(r["rank"]) for r in results) / n
    answered = [r["keywords"] for r in results if r.get("keywords") is not None]
    summary["answer_keywords"] = sum(answered) / len(answered) if answered else None
    return summary


def summary_row(config: str, summary: dict) -> str:
    answer = summary.get("answer_keywords")
    cells = [f"{summary[f'hit@{k}']:.0%}" for k in KS] + [f"{summary['mrr']:.2f}",
                                                         "–" if answer is None else f"{answer:.0%}"]
    return f"| {config} | " + " | ".join(cells) + " |"


SUMMARY_HEADER = "| Konfiguration | hit@1 | hit@3 | hit@5 | MRR | Nyckelord i svar |\n|---|---|---|---|---|---|"


# ---------- API calls ----------

class APIError(Exception):
    pass


def post(base_url: str, path: str, body: dict | None = None, timeout: float = 600) -> dict:
    data = json.dumps(body or {}).encode()
    request = urllib.request.Request(base_url + path, data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise APIError(f"{path}: HTTP {error.code}: {error.read().decode(errors='replace')}") from error


def ask_with_retry(base: str, body: dict, attempts: int = 2) -> dict:
    """A local model can crash now and then: try again once, then give up on this question."""
    for attempt in range(attempts):
        try:
            return post(base, "/api/documents/ask", body)
        except APIError as error:
            if attempt == attempts - 1:
                return {"answer": "", "error": str(error)}
            time.sleep(5)


def run(args) -> int:
    dataset = json.load(open(args.dataset, encoding="utf-8"))
    base = args.base_url.rstrip("/")
    if args.index:
        result = post(base, f"/api/documents/{args.document}/index?chunking={args.index}", timeout=1800)
        print(f"Indexerat med {args.index}: {result}", file=sys.stderr)

    results = []
    for item in dataset["questions"]:
        body = {"query": item["question"], "limit": 5, "document_ids": [args.document]}
        if args.mode:
            body["mode"] = args.mode
        hits = post(base, "/api/documents/search", body)
        row = {"question": item["question"], "rank": first_relevant_rank(hits, item),
               "pages": [sorted(pages_of(h)) for h in hits], "keywords": None}
        if args.answers:
            ask = {"question": item["question"], "limit": 5, "document_ids": [args.document],
                   "target": args.answers}
            if args.mode:
                ask["search_mode"] = args.mode
            started = time.monotonic()
            answer = ask_with_retry(base, ask)
            row["seconds"] = time.monotonic() - started
            row["answer"] = answer["answer"]
            row["error"] = answer.get("error")
            row["keywords"] = keyword_score(answer["answer"], item["keywords"])
        results.append(row)
        print(f"rank={row['rank']} kw={row['keywords']} {item['question']}", file=sys.stderr)

    summary = summarize(results)
    lines = [f"\n### {args.config}\n", SUMMARY_HEADER, summary_row(args.config, summary), "",
             "| Fråga | Rang | Sidor i träffarna | Nyckelord |", "|---|---|---|---|"]
    for r in results:
        kw = "–" if r["keywords"] is None else f"{r['keywords']:.0%}"
        kw += " (fel)" if r.get("error") else ""
        lines.append(f"| {r['question']} | {r['rank'] or '–'} | {r['pages']} | {kw} |")
    report = "\n".join(lines) + "\n"
    print(report)
    if args.out:
        with open(args.out, "a", encoding="utf-8") as out:
            out.write(report)
        with open(args.out + ".jsonl", "a", encoding="utf-8") as raw:
            raw.write(json.dumps({"config": args.config, "summary": summary, "results": results},
                                 ensure_ascii=False) + "\n")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--document", type=int, required=True)
    parser.add_argument("--config", required=True, help="name of this configuration in the report")
    parser.add_argument("--index", choices=["fixed", "rulebook"], help="re-index the document first")
    parser.add_argument("--mode", choices=["vector", "text", "hybrid"], help="search mode (default: the API's)")
    parser.add_argument("--answers", metavar="TARGET", help="also ask with this chat target, e.g. local")
    parser.add_argument("--out", help="append the report to this markdown file (+ .jsonl)")
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
