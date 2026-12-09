"""Budowa grafu: condense -> self_query -> retrieve -> [rerank] -> generate."""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from rag.graph.nodes import GraphDeps, make_nodes
from rag.graph.state import GraphState


def build_graph(deps: GraphDeps, checkpointer: BaseCheckpointSaver | None = None) -> CompiledStateGraph:
    nodes = make_nodes(deps)
    use_rerank = deps.settings.chat_retrieval_mode == "rerank"

    builder = StateGraph(GraphState)
    for name in ("condense", "self_query", "retrieve", "generate"):
        builder.add_node(name, nodes[name])
    builder.add_edge(START, "condense")
    builder.add_edge("condense", "self_query")
    builder.add_edge("self_query", "retrieve")
    if use_rerank:
        builder.add_node("rerank", nodes["rerank"])
        builder.add_edge("retrieve", "rerank")
        builder.add_edge("rerank", "generate")
    else:
        builder.add_edge("retrieve", "generate")
    builder.add_edge("generate", END)
    return builder.compile(checkpointer=checkpointer, name="rag-chat")
