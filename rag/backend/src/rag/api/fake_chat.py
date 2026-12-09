"""FakeChatService: implementacja ChatServiceProtocol bez LLM i bez checkpointów.

Do testów API i pracy nad frontendem bez Ollamy: `RAG_FAKE_CHAT=1 uv run rag-api` (albo `rag-api --fake`).
Historia trzymana w pamięci procesu. Specjalne wiadomości:
  "#error" -> ErrorEvent w trakcie retrievalu,  "#raise" -> wyjątek w trakcie generowania,
  "#empty" -> brak źródeł.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from rag.config import Settings
from rag.contracts import (
    ChatEvent,
    ChatMessage,
    DoneEvent,
    ErrorEvent,
    FiltersIn,
    Source,
    SourcesEvent,
    StatusEvent,
    TokenEvent,
)

_FAKE_SOURCES = [
    Source(
        n=1,
        chunk_id=1,
        document_id="00000000-0000-0000-0000-000000000001",
        source="szkolenie/slajdy.pdf",
        filename="slajdy.pdf",
        category="szkolenie",
        title="Lokalny i hybrydowy asystent AI",
        page=11,
        snippet="Ten sam serwer w Docker Compose: services: ollama: image: ollama/ollama:latest ...",
        score=0.0328,
    ),
    Source(
        n=2,
        chunk_id=2,
        document_id="00000000-0000-0000-0000-000000000002",
        source="cennik.pdf",
        filename="cennik.pdf",
        category=None,
        title=None,
        page=1,
        snippet="Cena biletu miesiecznego wynosi teraz 120 zl.",
        score=0.0161,
    ),
]


class FakeChatService:
    def __init__(self, token_delay: float = 0.03) -> None:
        self.token_delay = token_delay
        self._history: dict[str, list[ChatMessage]] = {}

    @classmethod
    @asynccontextmanager
    async def create(cls, settings: Settings | None = None) -> AsyncIterator["FakeChatService"]:
        yield cls()

    async def stream(self, thread_id: str, message: str, filters: FiltersIn) -> AsyncIterator[ChatEvent]:
        history = self._history.setdefault(thread_id, [])
        history.append(ChatMessage(id=f"user-{uuid.uuid4()}", role="user", content=message))

        yield StatusEvent(stage="condense")
        yield StatusEvent(stage="retrieve")
        await asyncio.sleep(self.token_delay)
        if "#error" in message:
            yield ErrorEvent(message="Symulowany błąd wyszukiwania (#error).", stage="retrieve")
            return

        sources = [] if "#empty" in message else list(_FAKE_SOURCES)
        yield SourcesEvent(sources=sources, applied_filters=filters)
        yield StatusEvent(stage="generate")

        if sources:
            answer = (
                f"[Tryb testowy] Odpowiedź na pytanie: „{message}”. "
                "Ollamę można uruchomić w Docker Compose [1], a bilet miesięczny kosztuje 120 zł [2]."
            )
        else:
            answer = "[Tryb testowy] Nie znalazłem tej informacji w dokumentach."
        words = answer.split(" ")
        for i, word in enumerate(words):
            if "#raise" in message and i == 3:
                raise RuntimeError("Symulowany wyjątek w trakcie generowania (#raise).")
            await asyncio.sleep(self.token_delay)
            yield TokenEvent(text=word if i == len(words) - 1 else word + " ")

        message_id = f"run-{uuid.uuid4()}"
        history.append(ChatMessage(id=message_id, role="assistant", content=answer, sources=sources))
        yield DoneEvent(message_id=message_id)

    async def get_messages(self, thread_id: str) -> list[ChatMessage]:
        return list(self._history.get(thread_id, []))

    async def delete_thread(self, thread_id: str) -> None:
        self._history.pop(thread_id, None)
