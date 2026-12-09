"""Smoke test grafu na prawdziwej infrastrukturze (Ollama + Postgres + zaindeksowane PDF-y).

uv run python -m rag.graph.smoke
"""

import asyncio
import sys
import time
import uuid
from contextlib import aclosing

from rag.contracts import FiltersIn, SourcesEvent, TokenEvent
from rag.graph.prompts import NO_ANSWER
from rag.graph.service import ChatService

QUESTION_TIMEOUT_S = 180


async def ask(svc: ChatService, thread_id: str, question: str, filters: FiltersIn | None = None) -> str:
    print(f"\n>>> {question}" + (f"  (filtry UI: {filters.model_dump()})" if filters else ""))
    started = time.perf_counter()
    first_token: float | None = None
    answer: list[str] = []
    stream = svc.stream(thread_id, question, filters or FiltersIn())
    # aclosing: przy timeoucie strumień jest zamykany od razu, więc żądanie do Ollamy też.
    async with asyncio.timeout(QUESTION_TIMEOUT_S), aclosing(stream):
        async for event in stream:
            if isinstance(event, TokenEvent):
                if first_token is None:
                    first_token = time.perf_counter() - started
                answer.append(event.text)
            elif isinstance(event, SourcesEvent):
                refs = [f"[{s.n}] {s.source}#{s.page} ({s.score:.3f})" for s in event.sources]
                print(f"  sources: {refs or '[]'}  applied={event.applied_filters.model_dump()}")
            else:
                print(f"  {event.model_dump()}")
    text = "".join(answer)
    ttft = f"{first_token:.1f}" if first_token is not None else "-"
    print(f"  odpowiedź ({ttft} s do 1. tokenu, {time.perf_counter() - started:.1f} s łącznie):\n  {text}")
    return text


async def main() -> int:
    thread = str(uuid.uuid4())
    thread_filtered = str(uuid.uuid4())
    t0 = time.perf_counter()
    async with ChatService.create() as svc:
        print(f"ChatService gotowy w {time.perf_counter() - t0:.1f} s, wątek {thread}")
        await ask(svc, thread, "Jak uruchomić Ollamę w Dockerze?")  # (1)
        await ask(svc, thread, "A jak ograniczyć do niego dostęp z sieci?")  # (2) pytanie uzupełniające
        await ask(svc, thread, "Kto wygrał mundial 2022?")  # (3) spoza dokumentów
        await ask(svc, thread_filtered, "Ile kosztuje bilet?", FiltersIn(categories=["szkolenie"]))  # (4)
        await ask(svc, thread_filtered, "Ile kosztuje bilet według cennika?")  # self-query: wymienia 'cennik'

    async with ChatService.create() as svc2:  # (5) nowa instancja = odczyt z checkpointów
        messages = await svc2.get_messages(thread)
        print(f"\nHistoria z nowej instancji: {len(messages)} wiadomości")
        for m in messages:
            print(f"  {m.role:<9} {m.id}  źródeł={len(m.sources)}  {m.content[:70]!r}")
        assert [m.role for m in messages] == ["user", "assistant"] * 3, "zła historia"
        assert messages[1].sources, "brak źródeł w historii"
        assert not messages[5].sources, "pytanie spoza dokumentów nie powinno mieć źródeł"
        assert messages[5].content == NO_ANSWER, "pytanie spoza dokumentów: oczekiwano NO_ANSWER"

        for t in (thread, thread_filtered):  # (6)
            await svc2.delete_thread(t)
        assert await svc2.get_messages(thread) == [], "wątek nie został usunięty"
        print("delete_thread: OK")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    sys.exit(asyncio.run(main(), loop_factory=loop_factory))
