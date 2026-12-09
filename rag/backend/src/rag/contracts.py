"""Wspólny kontrakt między grafem czatu (etap 3), API (etap 4) i frontendem (etap 5).

Kształt JSON tych modeli = kontrakt HTTP/SSE z docs/rag-api-contract.md.
Zmiana tutaj wymaga zmiany w dokumencie kontraktu i w typach frontendu (rag/frontend/src/api/types.ts).
"""

from collections.abc import AsyncIterator
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, Field

from rag.retrieval.types import Filters

Stage = Literal["condense", "self_query", "retrieve", "rerank", "generate"]


class FiltersIn(BaseModel):
    """Filtry z UI. Puste listy = bez filtra."""

    sources: list[str] = []
    categories: list[str] = []

    def to_filters(self) -> Filters:
        return Filters(sources=tuple(self.sources), categories=tuple(self.categories))


class Source(BaseModel):
    """Fragment użyty w odpowiedzi; `n` odpowiada odnośnikowi [n] w tekście."""

    n: int
    chunk_id: int
    document_id: str
    source: str  # ścieżka względna, np. "szkolenie/slajdy.pdf"
    filename: str
    category: str | None
    title: str | None
    page: int  # od 1
    snippet: str  # pełna treść fragmentu (UI może przyciąć)
    score: float | None  # rerank_score albo rrf_score, zależnie od trybu


# --- Zdarzenia streamu (pole `type` = nazwa zdarzenia SSE) -------------------------------


class StatusEvent(BaseModel):
    type: Literal["status"] = "status"
    stage: Stage


class SourcesEvent(BaseModel):
    type: Literal["sources"] = "sources"
    sources: list[Source]
    # Filtry faktycznie użyte w wyszukiwaniu (UI ∩ self-query), do pokazania w UI.
    applied_filters: FiltersIn = FiltersIn()


class TokenEvent(BaseModel):
    type: Literal["token"] = "token"
    text: str


class DoneEvent(BaseModel):
    type: Literal["done"] = "done"
    message_id: str


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    message: str
    stage: Stage | None = None


ChatEvent = Annotated[
    StatusEvent | SourcesEvent | TokenEvent | DoneEvent | ErrorEvent, Field(discriminator="type")
]


# --- Historia wątku ---------------------------------------------------------------------


class ChatMessage(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    sources: list[Source] = []  # tylko dla assistant


# --- Interfejs serwisu czatu (implementacja: rag.graph.service.ChatService) ---------------


class ChatServiceProtocol(Protocol):
    def stream(self, thread_id: str, message: str, filters: FiltersIn) -> AsyncIterator[ChatEvent]:
        """Async generator (`async def ... yield`): graf dla nowej wiadomości użytkownika w wątku.

        Kolejność zdarzeń: status* -> sources -> status(generate) -> token* -> done.
        Przy błędzie: ErrorEvent jako ostatnie zdarzenie (bez wyjątku na zewnątrz).
        Anulowanie iteratora (rozłączenie klienta) przerywa generowanie.
        """
        ...

    async def get_messages(self, thread_id: str) -> list[ChatMessage]:
        """Historia wątku z checkpointu (user + assistant, ze źródłami). Pusta lista dla nowego wątku."""
        ...

    async def delete_thread(self, thread_id: str) -> None:
        """Usuwa checkpointy wątku. Tabelą `threads` zarządza API."""
        ...
