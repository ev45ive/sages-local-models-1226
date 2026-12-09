"""Zamiana strumienia ChatEvent na SSE (format: docs/rag-api-contract.md)."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator

from sse_starlette import EventSourceResponse, ServerSentEvent

from rag.contracts import ChatEvent, ErrorEvent

log = logging.getLogger("rag.api.chat")

PING_SECONDS = 15


def _sse(event: ChatEvent) -> ServerSentEvent:
    return ServerSentEvent(data=event.model_dump_json(), event=event.type)


async def _events(stream: AsyncIterator[ChatEvent], thread_id: str) -> AsyncIterator[ServerSentEvent]:
    started = time.perf_counter()
    count = 0
    outcome = "done"
    try:
        async for event in stream:
            count += 1
            if event.type == "error":
                outcome = "error"
            yield _sse(event)
    except asyncio.CancelledError:
        # Klient zamknął połączenie: sse-starlette anuluje zadanie; generowanie ma się zatrzymać.
        outcome = "disconnected"
        raise
    except Exception as exc:  # noqa: BLE001 - błąd w połowie streamu -> zdarzenie error, nie 500
        outcome = "error"
        log.exception("Błąd streamu czatu (wątek %s)", thread_id)
        count += 1
        yield _sse(ErrorEvent(message=f"Błąd serwera: {exc}"))
    finally:
        aclose = getattr(stream, "aclose", None)
        if aclose is not None:
            try:
                await aclose()
            except Exception:  # noqa: BLE001 - sprzątanie nie może przykryć właściwego wyniku
                log.exception("Błąd zamykania streamu (wątek %s)", thread_id)
        log.info(
            "chat thread=%s outcome=%s events=%d time=%.2fs",
            thread_id,
            outcome,
            count,
            time.perf_counter() - started,
        )


def chat_event_response(stream: AsyncIterator[ChatEvent], thread_id: str) -> EventSourceResponse:
    return EventSourceResponse(
        _events(stream, thread_id),
        ping=PING_SECONDS,
        ping_message_factory=lambda: ServerSentEvent(comment="ping"),
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
