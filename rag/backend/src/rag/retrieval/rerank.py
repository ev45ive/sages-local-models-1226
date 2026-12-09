"""Reranker (cross-encoder) uruchamiany w procesie. Model ładowany leniwie, raz na proces."""

import threading
from dataclasses import replace

from rag.retrieval.types import Candidate


class Reranker:
    def __init__(self, model_name: str, device: str = "cpu", max_length: int = 512) -> None:
        self.model_name = model_name
        self.device = device
        self.max_length = max_length
        self._model = None
        self._lock = threading.Lock()

    def load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    # Import tutaj: torch ładuje się kilka sekund, niepotrzebnie dla ingestu.
                    from sentence_transformers import CrossEncoder

                    # Dla modeli z jednym wyjściem CrossEncoder stosuje sigmoid -> wynik 0..1.
                    self._model = CrossEncoder(
                        self.model_name, device=self.device, max_length=self.max_length
                    )
        return self._model

    def rerank(
        self,
        query: str,
        candidates: list[Candidate],
        top_k: int,
        min_score: float | None = None,
    ) -> list[Candidate]:
        if not candidates:
            return []
        scores = self.load().predict([(query, c.content) for c in candidates], batch_size=16)
        ranked = [replace(c, rerank_score=float(s)) for c, s in zip(candidates, scores, strict=True)]
        ranked.sort(key=lambda c: c.rerank_score, reverse=True)
        if min_score is not None:
            ranked = [c for c in ranked if c.rerank_score >= min_score]
        return ranked[:top_k]
