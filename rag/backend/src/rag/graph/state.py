"""Stan grafu czatu. Trzymany w checkpointach Postgresa, więc tylko typy serializowalne (dict/list/str)."""

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class FilterDict(TypedDict):
    sources: list[str]
    categories: list[str]


class GraphState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]  # cała historia wątku
    # Pola poniżej dotyczą bieżącej tury; nadpisywane na wejściu każdego runu.
    question: str
    standalone_question: str
    ui_filters: FilterDict
    llm_filters: FilterDict | None
    applied_filters: FilterDict
    candidates: list[dict]  # Candidate jako dict (asdict), przed rerankiem
    sources: list[dict]  # Source.model_dump(), numerowane [1]..[n]
