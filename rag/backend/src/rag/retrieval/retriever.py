"""Złożenie etapów: wektor + trigramy -> RRF -> reranker (docs/rag-architecture.md, sekcja 7).

`HybridRetriever.search(mode=...)` pozwala uruchomić każdy wariant osobno (ewaluacja),
a `RagRetriever` opakowuje całość jako `BaseRetriever` z LangChain (graf czatu, etap 3).
"""

import time
from contextlib import contextmanager
from typing import Literal

import numpy as np
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.retrievers import BaseRetriever
from langchain_ollama import OllamaEmbeddings
from psycopg_pool import ConnectionPool
from pydantic import ConfigDict

from rag.config import Settings, get_settings
from rag.db import get_pool
from rag.retrieval.hybrid import rrf_fuse
from rag.retrieval.rerank import Reranker
from rag.retrieval.trigram import trigram_search
from rag.retrieval.types import Candidate, Filters, RetrievalResult
from rag.retrieval.vector import vector_search

Mode = Literal["vector", "trigram", "hybrid", "rerank"]
MODES: tuple[Mode, ...] = ("vector", "trigram", "hybrid", "rerank")


@contextmanager
def _timed(timings: dict[str, float], name: str):
    started = time.perf_counter()
    try:
        yield
    finally:
        timings[name] = round((time.perf_counter() - started) * 1000, 1)


class HybridRetriever:
    def __init__(
        self,
        settings: Settings | None = None,
        pool: ConnectionPool | None = None,
        embeddings: Embeddings | None = None,
        reranker: Reranker | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        s = self.settings
        self.pool = pool or get_pool()
        self.embeddings = embeddings or OllamaEmbeddings(model=s.embed_model, base_url=s.ollama_base_url)
        self.reranker = reranker or Reranker(s.rerank_model, s.rerank_device, s.rerank_max_length)

    def search(
        self,
        query: str,
        filters: Filters | None = None,
        mode: Mode = "rerank",
        top_k: int | None = None,
        min_score: float | None = None,
    ) -> RetrievalResult:
        """Zwraca top_k kandydatów (domyślnie FINAL_K) wybraną metodą."""
        s = self.settings
        filters = filters or Filters()
        top_k = top_k or s.final_k
        timings: dict[str, float] = {}

        vec: list[Candidate] = []
        tri: list[Candidate] = []
        with self.pool.connection() as conn:
            if mode != "trigram":
                with _timed(timings, "embed"):
                    q = np.asarray(self.embeddings.embed_query(query), dtype=np.float32)
                k = top_k if mode == "vector" else s.retrieve_k_vector
                with _timed(timings, "vector"):
                    vec = vector_search(conn, q, filters, k, s.hnsw_ef_search)
            if mode != "vector":
                k = top_k if mode == "trigram" else s.retrieve_k_trigram
                with _timed(timings, "trigram"):
                    tri = trigram_search(conn, query, filters, k, s.trigram_threshold)

        if mode == "vector":
            return RetrievalResult(vec, timings)
        if mode == "trigram":
            return RetrievalResult(tri, timings)

        limit = top_k if mode == "hybrid" else max(s.rerank_candidates, top_k)
        fused = rrf_fuse(vec, tri, s.rrf_k, limit)
        if mode == "hybrid":
            return RetrievalResult(fused, timings)

        with _timed(timings, "rerank"):
            ranked = self.reranker.rerank(query, fused, top_k, min_score)
        return RetrievalResult(ranked, timings)


def candidate_to_document(c: Candidate) -> Document:
    return Document(
        page_content=c.content,
        metadata={
            **c.metadata,
            "chunk_id": c.chunk_id,
            "document_id": str(c.document_id),
            "page": c.page,
            "vector_rank": c.vector_rank,
            "trigram_rank": c.trigram_rank,
            "rrf_score": c.rrf_score,
            "rerank_score": c.rerank_score,
        },
    )


class RagRetriever(BaseRetriever):
    """Adapter LangChain: `retriever.invoke("pytanie")` -> list[Document]."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    hybrid: HybridRetriever
    filters: Filters = Filters()
    mode: Mode = "rerank"
    top_k: int | None = None

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        s = self.hybrid.settings
        result = self.hybrid.search(query, self.filters, self.mode, self.top_k, min_score=s.rerank_min_score)
        return [candidate_to_document(c) for c in result.candidates]
