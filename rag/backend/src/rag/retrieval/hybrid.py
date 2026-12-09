"""Reciprocal Rank Fusion: łączy rankingi o różnych skalach, korzystając tylko z pozycji."""

from dataclasses import replace

from rag.retrieval.types import Candidate


def rrf_fuse(vector: list[Candidate], trigram: list[Candidate], k: int, limit: int) -> list[Candidate]:
    merged: dict[int, Candidate] = {}
    for c in vector:
        merged[c.chunk_id] = replace(c)
    for c in trigram:
        if c.chunk_id in merged:
            merged[c.chunk_id].trigram_rank = c.trigram_rank
            merged[c.chunk_id].trigram_score = c.trigram_score
        else:
            merged[c.chunk_id] = replace(c)

    for c in merged.values():
        c.rrf_score = sum(1.0 / (k + rank) for rank in (c.vector_rank, c.trigram_rank) if rank is not None)

    return sorted(merged.values(), key=lambda c: c.rrf_score, reverse=True)[:limit]
