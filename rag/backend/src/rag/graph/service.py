"""ChatService: implementacja rag.contracts.ChatServiceProtocol na grafie LangGraph.

Użycie (API, lifespan):

    async with ChatService.create() as svc:
        async for event in svc.stream(thread_id, "pytanie", FiltersIn()):
            ...

Na Windows psycopg async wymaga SelectorEventLoop (nie Proactor).
"""

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from langchain_core.messages import AIMessage, HumanMessage
from langchain_ollama import ChatOllama
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph.state import CompiledStateGraph
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from rag.config import Settings, get_settings
from rag.contracts import ChatEvent, ChatMessage, DoneEvent, ErrorEvent, FiltersIn, Source, StatusEvent
from rag.graph.graph import build_graph
from rag.graph.nodes import GraphDeps
from rag.retrieval.retriever import HybridRetriever

log = logging.getLogger(__name__)


# Limity chronią kolejkę Ollamy: mały model potrafi generować w pętli bez końca,
# a jeden wiszący run blokuje GPU dla wszystkich użytkowników.
GENERATE_MAX_TOKENS = 1024  # odpowiedź
AUX_MAX_TOKENS = 256  # condense / self_query (jedno zdanie albo mały JSON)
# httpx: read = maks. przerwa między kolejnymi kawałkami odpowiedzi (także czekanie w kolejce Ollamy).
OLLAMA_TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=30.0, pool=10.0)


def _chat_ollama(settings: Settings, temperature: float, max_tokens: int) -> ChatOllama:
    return ChatOllama(
        model=settings.chat_model,
        base_url=settings.ollama_base_url,
        num_ctx=settings.chat_num_ctx,
        num_predict=max_tokens,
        temperature=temperature,
        client_kwargs={"timeout": OLLAMA_TIMEOUT},
    )


class ChatService:
    def __init__(self, graph: CompiledStateGraph, checkpointer: AsyncPostgresSaver, deps: GraphDeps) -> None:
        self.graph = graph
        self.checkpointer = checkpointer
        self.deps = deps

    @classmethod
    @asynccontextmanager
    async def create(cls, settings: Settings | None = None) -> AsyncIterator["ChatService"]:
        settings = settings or get_settings()
        # Wymagania AsyncPostgresSaver: autocommit, bez prepared statements, wiersze jako dict.
        async with AsyncConnectionPool(
            settings.database_url,
            min_size=1,
            max_size=10,
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        ) as pool:
            checkpointer = AsyncPostgresSaver(pool)
            await checkpointer.setup()
            llm = _chat_ollama(settings, settings.chat_temperature, GENERATE_MAX_TOKENS)
            aux_llm = _chat_ollama(settings, 0.0, AUX_MAX_TOKENS)
            retriever = HybridRetriever(settings)
            if settings.chat_retrieval_mode == "rerank":
                retriever.reranker.load()  # kilka sekund przy starcie zamiast przy pierwszym pytaniu
            deps = GraphDeps(settings=settings, llm=llm, aux_llm=aux_llm, retriever=retriever, pool=pool)
            yield cls(build_graph(deps, checkpointer), checkpointer, deps)

    @staticmethod
    def _config(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}}

    async def stream(self, thread_id: str, message: str, filters: FiltersIn) -> AsyncIterator[ChatEvent]:
        """Zdarzenia kontraktu; błąd kończy strumień ErrorEvent (bez wyjątku na zewnątrz)."""
        graph_input = {
            "messages": [HumanMessage(message, id=f"msg-{uuid.uuid4()}")],
            "question": message,
            "standalone_question": "",
            "ui_filters": {"sources": list(filters.sources), "categories": list(filters.categories)},
            "llm_filters": None,
            "applied_filters": {"sources": [], "categories": []},
            "candidates": [],
            "sources": [],
        }
        stage = None
        try:
            async for event in self.graph.astream(graph_input, self._config(thread_id), stream_mode="custom"):
                if isinstance(event, StatusEvent):
                    stage = event.stage
                yield event
            state = await self.graph.aget_state(self._config(thread_id))
            last = state.values.get("messages", [])[-1]
            yield DoneEvent(message_id=str(last.id))
        except Exception as exc:  # noqa: BLE001 - kontrakt: błąd jako ostatnie zdarzenie
            log.exception("Błąd grafu w wątku %s (etap %s)", thread_id, stage)
            yield ErrorEvent(message=f"{type(exc).__name__}: {exc}", stage=stage)

    async def get_messages(self, thread_id: str) -> list[ChatMessage]:
        state = await self.graph.aget_state(self._config(thread_id))
        result: list[ChatMessage] = []
        for m in state.values.get("messages", []) if state and state.values else []:
            if isinstance(m, HumanMessage):
                result.append(ChatMessage(id=str(m.id), role="user", content=str(m.content)))
            elif isinstance(m, AIMessage):
                sources = [Source(**s) for s in m.additional_kwargs.get("sources", [])]
                result.append(
                    ChatMessage(id=str(m.id), role="assistant", content=str(m.content), sources=sources)
                )
        return result

    async def delete_thread(self, thread_id: str) -> None:
        await self.checkpointer.adelete_thread(thread_id)
