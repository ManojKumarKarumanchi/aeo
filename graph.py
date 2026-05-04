"""
graph.py — LangGraph orchestration for parallel LLM querying.

Architecture:
  START → [gpt_node, claude_node, gemini_node] (parallel fan-out)
         → END  (results merged via Annotated list reducer)

Each node is independent; LangGraph executes them concurrently in a
thread pool when using .invoke() or truly async with .ainvoke().

State uses Annotated[list, operator.add] so each node's partial result
is merged automatically by the framework without a separate merge node.
"""

from __future__ import annotations

import logging
import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from agents import get_agents

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Graph state
# ---------------------------------------------------------------------------

class AgentResult(TypedDict):
    """Partial result produced by one agent node."""
    model: str
    results: list[dict]


class OrchestratorState(TypedDict):
    """
    Shared mutable state across nodes.

    agent_results uses Annotated + operator.add so each node appends its
    AgentResult entry; LangGraph merges them automatically.
    """
    query: str
    agent_results: Annotated[list[AgentResult], operator.add]


# ---------------------------------------------------------------------------
# Node factories
# ---------------------------------------------------------------------------

def _make_node(model_name: str):
    """
    Return a node function for the given model name.

    The node is a closure capturing `model_name` and `agents` so it
    can be registered once and reused across multiple graph invocations.
    """
    agents = get_agents()

    def node(state: OrchestratorState) -> dict:
        query = state["query"]
        logger.info("Agent '%s' starting for query: %s", model_name, query)
        try:
            results = agents[model_name](query)
            logger.info("Agent '%s' returned %d results", model_name, len(results))
        except Exception as e:
            logger.error("Agent '%s' raised unhandled exception: %s", model_name, e)
            results = []

        return {"agent_results": [AgentResult(model=model_name, results=results)]}

    node.__name__ = f"{model_name}_node"
    return node


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_graph() -> StateGraph:
    """
    Construct the LangGraph StateGraph with parallel agent nodes.

    Topology:
      START → gpt_node      ↘
      START → claude_node    → END   (all four fan out from START, merge at END)
      START → gemini_node   ↗
      START → duckduckgo_node ↗
    """
    builder = StateGraph(OrchestratorState)

    model_names = ["gpt", "claude", "gemini", "duckduckgo"]

    for name in model_names:
        builder.add_node(name, _make_node(name))
        builder.add_edge(START, name)
        builder.add_edge(name, END)

    return builder.compile()


# Singleton compiled graph — avoids recompiling on every request
_graph = None


def get_graph():
    """Return (and lazily compile) the singleton graph."""
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_orchestrator(query: str) -> dict[str, list[dict]]:
    """
    Execute the parallel orchestrator and return a dict keyed by model name.

    Parameters
    ----------
    query : str
        The search query to send to all agents.

    Returns
    -------
    dict[str, list[dict]]
        e.g. {"gpt": [...], "claude": [...], "gemini": [...]}
    """
    graph = get_graph()
    initial_state: OrchestratorState = {
        "query": query,
        "agent_results": [],
    }

    final_state = graph.invoke(initial_state)
    agent_results: list[AgentResult] = final_state.get("agent_results", [])

    # Flatten list of AgentResult into {model_name: results}
    output: dict[str, list[dict]] = {"gpt": [], "claude": [], "gemini": [], "duckduckgo": []}
    for ar in agent_results:
        output[ar["model"]] = ar["results"]

    return output
