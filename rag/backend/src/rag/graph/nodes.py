"""Węzły grafu czatu (docs/rag-architecture.md, sekcja 8).

Węzły emitują zdarzenia kontraktu (rag.contracts) przez `get_stream_writer()`;
ChatService czyta je z `graph.astream(stream_mode="custom")`. Tokeny pochodzą wyłącznie
z węzła `generate`, więc wywołania LLM w condense/self_query nie trafiają do strumienia.
"""

import asyncio
import logging
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from langgraph.config import get_stream_writer
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel

from rag.config import Settings
from rag.contracts import FiltersIn, Source, SourcesEvent, Stage, StatusEvent, TokenEvent
from rag.graph import prompts
from rag.graph.state import FilterDict, GraphState
from rag.retrieval.retriever import HybridRetriever
from rag.retrieval.types import Candidate, Filters

log = logging.getLogger(__name__)

# Bramka trafności: jeśli najlepszy fragment z gałęzi wektorowej ma podobieństwo cosinusowe poniżej
# progu, traktujemy pytanie jako spoza dokumentów (brak źródeł, bez wołania LLM).
# Pomiar bge-m3 na slajdach: pytania spoza dokumentów <= 0.38, najsłabsze trafne pytanie z ewaluacji 0.49.
MIN_TOP_SIMILARITY = 0.42

ALLOWED_VALUES_TTL_S = 60.0


@dataclass
class GraphDeps:
    settings: Settings
    llm: ChatOllama  # generate (num_predict=GENERATE_MAX_TOKENS)
    aux_llm: ChatOllama  # condense / self_query: krótkie wyjście, temperature=0
    retriever: HybridRetriever
    pool: AsyncConnectionPool  # do odczytu dozwolonych wartości filtrów z tabeli documents
    _allowed_cache: tuple[float, dict] | None = field(default=None, repr=False)

    async def allowed_values(self) -> dict[str, list[str]]:
        """Dozwolone source/category (cache na ALLOWED_VALUES_TTL_S, bo zmieniają się tylko przy ingeście)."""
        now = time.monotonic()
        if self._allowed_cache and now - self._allowed_cache[0] < ALLOWED_VALUES_TTL_S:
            return self._allowed_cache[1]
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT source_path, category FROM documents ORDER BY source_path")
            rows = await cur.fetchall()
        values = {
            "sources": [r["source_path"] for r in rows],
            "categories": sorted({r["category"] for r in rows if r["category"]}),
        }
        self._allowed_cache = (now, values)
        return values


# --- pomocnicze --------------------------------------------------------------------------


def _emit(event) -> None:
    get_stream_writer()(event)


def _status(stage: Stage) -> None:
    _emit(StatusEvent(stage=stage))


def _empty_filters() -> FilterDict:
    return {"sources": [], "categories": []}


def _history(messages: list[BaseMessage], limit: int) -> list[BaseMessage]:
    """Wiadomości sprzed bieżącego pytania (ostatnie `limit`), tylko user/assistant."""
    past = [m for m in messages[:-1] if isinstance(m, HumanMessage | AIMessage)]
    return past[-limit:] if limit else []


_TOKEN = re.compile(r"[\w]+", re.UNICODE)

# Słowa sygnalizujące odniesienie do wcześniejszej rozmowy (zaimki, partykuły kontynuacji).
_FOLLOWUP_WORDS = frozenset(
    """
    to tego temu tym ten ta te tej tę go niego nim niej nią jego jej ich nich im nimi
    tam tu tutaj wtedy on ona ono oni one również też także jeszcze więcej dalej poprzedni poprzednio
    powyżej wspomniany wspomniane ostatni
    """.split()
)
_FOLLOWUP_START = ("a ", "i ", "ale ", "oraz ", "czyli ", "więc ", "no ")


def looks_like_followup(question: str) -> bool:
    """Czy pytanie wymaga historii, żeby je zrozumieć? Heurystyka zamiast LLM.

    Przepisywanie każdego pytania małym modelem miesza nowe tematy ze starymi
    („Kto wygrał mundial?” -> „Kto wygrał mundial w kontekście Ollamy?”), co psuje wyszukiwanie.
    """
    q = question.strip().lower()
    words = _TOKEN.findall(q)
    return len(words) <= 3 or q.startswith(_FOLLOWUP_START) or any(w in _FOLLOWUP_WORDS for w in words)


def _format_history(messages: list[BaseMessage]) -> str:
    lines = []
    for m in messages:
        role = "Użytkownik" if isinstance(m, HumanMessage) else "Asystent"
        lines.append(f"{role}: {m.content}")
    return "\n".join(lines)


def _value_tokens(value: str) -> list[str]:
    """Charakterystyczne słowa nazwy pliku / kategorii: 'szkolenie/raport-2024.pdf' -> ['raport', '2024']."""
    stem = value.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return [t for t in _TOKEN.findall(stem.lower()) if len(t) >= 4 or t.isdigit()]


def _mentioned(value: str, question: str) -> bool:
    """Czy pytanie wprost wymienia wartość? Dopasowanie prefiksowe obsługuje odmianę ('regulaminie')."""
    words = _TOKEN.findall(question.lower())
    tokens = _value_tokens(value)
    return bool(tokens) and any(w.startswith(t) for t in tokens for w in words)


def _intersect(ui: list[str], llm: list[str]) -> list[str]:
    """UI twardy, LLM tylko zawęża. Pusta część wspólna = filtr LLM sprzeczny z UI -> zostaje UI."""
    if not llm:
        return list(ui)
    if not ui:
        return list(llm)
    common = [v for v in llm if v in ui]
    return common or list(ui)


def _candidate_to_dict(c: Candidate) -> dict:
    d = asdict(c)
    d["document_id"] = str(c.document_id)
    return d


def _candidate_from_dict(d: dict) -> Candidate:
    return Candidate(**{**d, "document_id": UUID(d["document_id"])})


def _score(c: Candidate) -> float | None:
    for value in (c.rerank_score, c.rrf_score, c.trigram_score):
        if value is not None:
            return value
    return 1 - c.vector_distance if c.vector_distance is not None else None


def _to_sources(candidates: list[Candidate]) -> list[dict]:
    return [
        Source(
            n=i,
            chunk_id=c.chunk_id,
            document_id=str(c.document_id),
            source=c.metadata.get("source", ""),
            filename=c.metadata.get("filename", ""),
            category=c.metadata.get("category"),
            title=c.metadata.get("title"),
            page=c.page,
            snippet=c.content,
            score=_score(c),
        ).model_dump()
        for i, c in enumerate(candidates, start=1)
    ]


def _relevant(candidates: list[Candidate]) -> bool:
    distances = [c.vector_distance for c in candidates if c.vector_distance is not None]
    if not distances:  # tryb trigram: brak miary semantycznej, ufamy wynikom
        return bool(candidates)
    return 1 - min(distances) >= MIN_TOP_SIMILARITY


def _publish_sources(candidates: list[Candidate], applied: FilterDict) -> dict:
    sources = _to_sources(candidates) if _relevant(candidates) else []
    _emit(SourcesEvent(sources=[Source(**s) for s in sources], applied_filters=FiltersIn(**applied)))
    return {"sources": sources}


# --- węzły -------------------------------------------------------------------------------


def make_nodes(deps: GraphDeps) -> dict:
    s = deps.settings

    async def condense(state: GraphState) -> dict:
        question = state["question"]
        history = _history(state.get("messages", []), s.chat_history_messages)
        if not history or not looks_like_followup(question):
            return {"standalone_question": question}
        _status("condense")
        try:
            reply = await deps.aux_llm.ainvoke(
                [
                    SystemMessage(prompts.CONDENSE_SYSTEM),
                    HumanMessage(
                        prompts.CONDENSE_USER.format(history=_format_history(history), question=question)
                    ),
                ]
            )
            rewritten = str(reply.content).strip().strip('"„”').strip()
        except Exception:  # noqa: BLE001 - przepisanie jest opcjonalne
            log.exception("condense nie powiódł się, używam oryginalnego pytania")
            rewritten = ""
        # Mały model czasem odpowiada zamiast przepisać: odrzuć wynik pusty lub dużo dłuższy od pytania.
        if not rewritten or len(rewritten) > max(3 * len(question), len(question) + 200):
            rewritten = question
        return {"standalone_question": rewritten}

    class FilterSpec(BaseModel):
        sources: list[str] = []
        categories: list[str] = []

    async def self_query(state: GraphState) -> dict:
        question = state.get("standalone_question") or state["question"]
        if not s.self_query_enabled:
            return {"llm_filters": None}
        allowed = await deps.allowed_values()
        # Pytanie nie wymienia żadnego dokumentu ani kategorii -> nie ma czego filtrować.
        # Oszczędzamy wtedy wywołanie LLM (i chronimy przed zbyt chętnym filtrowaniem małego modelu).
        mentioned_sources = [v for v in allowed["sources"] if _mentioned(v, question)]
        mentioned_categories = [v for v in allowed["categories"] if _mentioned(v, question)]
        if not (mentioned_sources or mentioned_categories):
            return {"llm_filters": None}
        _status("self_query")
        try:
            structured = deps.aux_llm.with_structured_output(FilterSpec, method="json_schema")
            spec = await structured.ainvoke(
                [
                    SystemMessage(prompts.SELF_QUERY_SYSTEM),
                    HumanMessage(
                        prompts.SELF_QUERY_USER.format(
                            sources=", ".join(allowed["sources"]),
                            categories=", ".join(allowed["categories"]),
                            question=question,
                        )
                    ),
                ]
            )
        except Exception:  # noqa: BLE001 - błąd self-query = brak filtra
            log.exception("self_query nie powiódł się, wyszukiwanie bez filtra LLM")
            return {"llm_filters": None}
        # Walidacja: tylko dozwolone wartości, które pytanie faktycznie wymienia.
        filters: FilterDict = {
            "sources": [v for v in spec.sources if v in mentioned_sources],
            "categories": [v for v in spec.categories if v in mentioned_categories],
        }
        return {"llm_filters": filters if (filters["sources"] or filters["categories"]) else None}

    async def retrieve(state: GraphState) -> dict:
        _status("retrieve")
        question = state.get("standalone_question") or state["question"]
        ui: FilterDict = state.get("ui_filters") or _empty_filters()
        llm = state.get("llm_filters")
        rerank = s.chat_retrieval_mode == "rerank"
        mode = "hybrid" if rerank else s.chat_retrieval_mode
        top_k = max(s.rerank_candidates, s.final_k) if rerank else s.final_k

        async def search(f: FilterDict) -> list[Candidate]:
            filters = Filters(sources=tuple(f["sources"]), categories=tuple(f["categories"]))
            result = await asyncio.to_thread(deps.retriever.search, question, filters, mode, top_k)
            return result.candidates

        applied = ui
        if llm:
            applied = {
                "sources": _intersect(ui["sources"], llm["sources"]),
                "categories": _intersect(ui["categories"], llm["categories"]),
            }
        candidates = await search(applied)
        if not candidates and applied != ui:  # filtr LLM wyzerował wyniki -> ponów z samym filtrem UI
            applied = ui
            candidates = await search(ui)

        update: dict = {"applied_filters": applied}
        if rerank:
            update["candidates"] = [_candidate_to_dict(c) for c in candidates]
        else:
            update |= _publish_sources(candidates, applied)
        return update

    async def rerank(state: GraphState) -> dict:
        _status("rerank")
        question = state.get("standalone_question") or state["question"]
        candidates = [_candidate_from_dict(d) for d in state.get("candidates", [])]
        ranked = await asyncio.to_thread(
            deps.retriever.reranker.rerank, question, candidates, s.final_k, s.rerank_min_score
        )
        return {"candidates": []} | _publish_sources(ranked, state.get("applied_filters") or _empty_filters())

    async def generate(state: GraphState) -> dict:
        _status("generate")
        writer = get_stream_writer()
        sources = state.get("sources") or []
        message_id = f"msg-{uuid.uuid4()}"

        if not sources:
            writer(TokenEvent(text=prompts.NO_ANSWER))
            return {
                "messages": [AIMessage(prompts.NO_ANSWER, id=message_id, additional_kwargs={"sources": []})]
            }

        context = "\n\n".join(
            f"[{src['n']}] {src['filename']}, str. {src['page']}\n{src['snippet']}" for src in sources
        )
        question = state["question"]
        standalone = state.get("standalone_question") or question
        if standalone != question:
            question = f"{question}\n(Doprecyzowane pytanie: {standalone})"
        messages = [
            SystemMessage(prompts.GENERATE_SYSTEM),
            # Kopie bez additional_kwargs (źródła poprzednich odpowiedzi nie są potrzebne modelowi).
            *(
                type(m)(content=m.content)
                for m in _history(state.get("messages", []), s.chat_history_messages)
            ),
            HumanMessage(prompts.GENERATE_USER.format(context=context, question=question)),
        ]
        parts: list[str] = []
        async for chunk in deps.llm.astream(messages):
            text = chunk.text if isinstance(chunk.text, str) else str(chunk.content)
            if text:
                parts.append(text)
                writer(TokenEvent(text=text))
        answer = "".join(parts).strip() or prompts.NO_ANSWER
        return {"messages": [AIMessage(answer, id=message_id, additional_kwargs={"sources": sources})]}

    return {
        "condense": condense,
        "self_query": self_query,
        "retrieve": retrieve,
        "rerank": rerank,
        "generate": generate,
    }
