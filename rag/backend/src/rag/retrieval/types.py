"""Wspólne typy etapów wyszukiwania."""

from dataclasses import dataclass, field
from uuid import UUID


@dataclass(frozen=True)
class Filters:
    """Filtry po metadanych. Wartości w obrębie pola łączone przez OR, pola przez AND."""

    sources: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not (self.sources or self.categories)

    def where(self, alias: str = "c") -> tuple[str, dict]:
        """Fragment WHERE i parametry. SQL składany tylko ze stałych; wartości idą jako parametry."""
        parts, params = ["TRUE"], {}
        if self.sources:
            parts.append(f"{alias}.metadata->>'source' = ANY(%(f_sources)s)")
            params["f_sources"] = list(self.sources)
        if self.categories:
            parts.append(f"{alias}.metadata->>'category' = ANY(%(f_categories)s)")
            params["f_categories"] = list(self.categories)
        return " AND ".join(parts), params


@dataclass
class Candidate:
    chunk_id: int
    document_id: UUID
    page: int
    content: str
    metadata: dict
    # Wyniki etapów (None = kandydat nie przeszedł przez dany etap / nie pojawił się w gałęzi).
    vector_rank: int | None = None
    vector_distance: float | None = None
    trigram_rank: int | None = None
    trigram_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None

    @property
    def source(self) -> str:
        return self.metadata.get("source", "")


@dataclass
class RetrievalResult:
    candidates: list[Candidate]
    timings_ms: dict[str, float] = field(default_factory=dict)
