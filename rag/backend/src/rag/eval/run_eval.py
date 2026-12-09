"""rag-eval: metryki retrievalu dla wariantów wyszukiwania (FR-18, FR-19).

    uv run rag-eval                          # wszystkie warianty, ../eval/questions.jsonl
    uv run rag-eval --modes hybrid rerank    # wybrane warianty
    uv run rag-eval --misses                 # pokaż pytania bez trafienia w top-K

Trafienie = kandydat z tego samego pliku (source) i jednej z oczekiwanych stron.
Pytania z "filters" w JSONL są wyszukiwane z tymi filtrami.
"""

import argparse
import json
import statistics
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from rag.config import get_settings
from rag.db import get_pool
from rag.retrieval.retriever import MODES, HybridRetriever
from rag.retrieval.types import Candidate, Filters


@dataclass
class Question:
    id: str
    question: str
    expected: list[dict]
    type: str = "semantic"
    filters: dict = field(default_factory=dict)

    def is_relevant(self, c: Candidate) -> bool:
        return any(c.source == e["source"] and c.page in e["pages"] for e in self.expected)


def load_questions(path: Path) -> list[Question]:
    with path.open(encoding="utf-8") as f:
        return [Question(**json.loads(line)) for line in f if line.strip()]


def first_relevant_rank(q: Question, candidates: list[Candidate]) -> int | None:
    return next((i for i, c in enumerate(candidates, start=1) if q.is_relevant(c)), None)


def percentile(values: list[float], p: float) -> float:
    if len(values) < 2:
        return values[0] if values else 0.0
    return statistics.quantiles(values, n=100, method="inclusive")[int(p) - 1]


def summarize(ranks: list[int | None], latencies: list[float], k: int, hit_k: int) -> dict:
    n = len(ranks)
    return {
        "hit@1": sum(1 for r in ranks if r == 1) / n,
        f"hit@{hit_k}": sum(1 for r in ranks if r is not None and r <= hit_k) / n,
        f"hit@{k}": sum(1 for r in ranks if r is not None) / n,
        f"mrr@{k}": sum(1 / r for r in ranks if r is not None) / n,
        "p50_ms": round(percentile(latencies, 50), 1),
        "p95_ms": round(percentile(latencies, 95), 1),
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    settings = get_settings()
    parser = argparse.ArgumentParser(prog="rag-eval", description="Ewaluacja retrievalu.")
    parser.add_argument("--questions", type=Path, default=Path("../eval/questions.jsonl"))
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    parser.add_argument("--k", type=int, default=10, help="długość listy wyników (MRR@k, hit@k)")
    parser.add_argument("--out", type=Path, default=Path("../eval/results"))
    parser.add_argument("--misses", action="store_true", help="wypisz pytania bez trafienia")
    args = parser.parse_args(argv)

    questions = load_questions(args.questions)
    hit_k = settings.final_k
    retriever = HybridRetriever(settings)

    if "rerank" in args.modes:
        print(f"Ładowanie rerankera {settings.rerank_model} ({settings.rerank_device})...")
        retriever.reranker.load()
    retriever.search("rozgrzewka", mode="vector")  # pierwsze wywołanie Ollamy ładuje model

    results: dict[str, dict] = {}
    per_question: dict[str, dict] = {q.id: {"question": q.question, "type": q.type} for q in questions}
    try:
        for mode in args.modes:
            ranks, latencies = [], []
            for q in questions:
                filters = Filters(
                    sources=tuple(q.filters.get("sources", ())),
                    categories=tuple(q.filters.get("categories", ())),
                )
                res = retriever.search(q.question, filters, mode=mode, top_k=args.k)
                rank = first_relevant_rank(q, res.candidates)
                ranks.append(rank)
                latencies.append(sum(res.timings_ms.values()))
                top = res.candidates[0] if res.candidates else None
                per_question[q.id][mode] = {
                    "rank": rank,
                    "top1": f"{top.source}#{top.page}" if top else None,
                    "timings_ms": res.timings_ms,
                }
            results[mode] = summarize(ranks, latencies, args.k, hit_k)
            by_type = {}
            for t in sorted({q.type for q in questions}):
                idx = [i for i, q in enumerate(questions) if q.type == t]
                by_type[t] = summarize([ranks[i] for i in idx], [latencies[i] for i in idx], args.k, hit_k)
            results[mode]["by_type"] = by_type
    finally:
        get_pool().close()

    # Tabela
    metric_keys = [k for k in next(iter(results.values())) if k != "by_type"]
    header = f"{'wariant':<10}" + "".join(f"{m:>10}" for m in metric_keys)
    print(f"\n{len(questions)} pytań, lista top-{args.k}\n")
    print(header)
    print("-" * len(header))
    for mode, r in results.items():
        cells = "".join(f"{r[m]:>10.0f}" if m.endswith("_ms") else f"{r[m]:>10.2f}" for m in metric_keys)
        print(f"{mode:<10}{cells}")
    print("\nMRR wg typu pytania:")
    for mode, r in results.items():
        cells = "  ".join(f"{t}={v[f'mrr@{args.k}']:.2f}" for t, v in r["by_type"].items())
        print(f"  {mode:<10}{cells}")

    if args.misses:
        print(f"\nBez trafienia w top-{hit_k}:")
        for qid, data in per_question.items():
            missed = [m for m in args.modes if (data[m]["rank"] or 999) > hit_k]
            if missed:
                ranks_txt = ", ".join(f"{m}={data[m]['rank']}" for m in args.modes)
                print(f"  {qid} [{data['type']}] {data['question']}\n      {ranks_txt}")

    args.out.mkdir(parents=True, exist_ok=True)
    out_file = args.out / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    snapshot = settings.model_dump(
        include={
            "embed_model", "chunk_size", "chunk_overlap", "retrieve_k_vector", "retrieve_k_trigram",
            "hnsw_ef_search", "trigram_threshold", "rrf_k", "rerank_candidates", "rerank_model",
        }
    )  # fmt: skip
    out_file.write_text(
        json.dumps(
            {"settings": snapshot, "k": args.k, "results": results, "questions": per_question},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nZapisano {out_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
