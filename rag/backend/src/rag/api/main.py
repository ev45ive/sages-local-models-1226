"""Aplikacja FastAPI i punkt wejścia `rag-api`.

uv run rag-api                 # z prawdziwym grafem (rag.graph.service.ChatService)
uv run rag-api --fake          # bez LLM: FakeChatService (to samo co RAG_FAKE_CHAT=1)
uv run rag-api --port 8001
"""

import argparse
import asyncio
import logging
import os
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from rag.api import db
from rag.api.routes import chat, documents, health, threads
from rag.config import Settings, get_settings
from rag.contracts import ChatServiceProtocol

log = logging.getLogger("rag.api")

ChatFactory = Callable[[Settings], AbstractAsyncContextManager[ChatServiceProtocol]]


def fake_chat_enabled() -> bool:
    return os.environ.get("RAG_FAKE_CHAT", "").strip().lower() in {"1", "true", "yes"}


def default_chat_factory(settings: Settings) -> AbstractAsyncContextManager[ChatServiceProtocol]:
    if fake_chat_enabled():
        from rag.api.fake_chat import FakeChatService

        log.warning("RAG_FAKE_CHAT=1: czat w trybie testowym (FakeChatService, bez LLM).")
        return FakeChatService.create(settings)

    # Import leniwy: graf ładuje LangGraph/LangChain i retriever; nie jest potrzebny w trybie fake.
    from rag.graph.service import ChatService

    return ChatService.create(settings)


def create_app(chat_factory: ChatFactory | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    factory = chat_factory or default_chat_factory

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            pool = db.make_pool(settings)
            await pool.open(wait=True, timeout=10)
            stack.push_async_callback(pool.close)
            app.state.settings = settings
            app.state.pool = pool
            app.state.chat = await stack.enter_async_context(factory(settings))
            log.info("API gotowe (czat: %s)", type(app.state.chat).__name__)
            yield

    app = FastAPI(title="RAG API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for module in (health, documents, threads, chat):
        app.include_router(module.router, prefix="/api")
    return app


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(prog="rag-api", description="API czatu RAG (FastAPI + SSE).")
    parser.add_argument("--host", default=settings.api_host)
    parser.add_argument("--port", type=int, default=settings.api_port)
    parser.add_argument("--fake", action="store_true", help="FakeChatService zamiast grafu (bez LLM)")
    args = parser.parse_args(argv)
    if args.fake:
        os.environ["RAG_FAKE_CHAT"] = "1"

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = uvicorn.Config(create_app(settings=settings), host=args.host, port=args.port, log_level="info")
    server = uvicorn.Server(config)

    if sys.platform == "win32":
        # psycopg w trybie async nie działa na ProactorEventLoop (domyślna pętla na Windows).
        # Server.serve() nie tworzy własnej pętli, więc ta z loop_factory zostaje.
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        server.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
