"""
week8-multiagent/demo_day1.py

End-to-end Day 1 demo: one retrieval worker backed by Week 7's
RAGDocumentStore, coordinated by OrchestratorAgent.

Run from the week8-multiagent/ directory:
  python demo_day1.py
"""

import logging
import sys
from pathlib import Path

# ── path setup ──────────────────────────────────────────────────────────────
_REPO = Path(__file__).parent.parent
sys.path.insert(0, str(_REPO / "week2-streaming"))
sys.path.insert(0, str(_REPO / "week7-rag"))
sys.path.insert(0, str(Path(__file__).parent))

from document_store import RAGDocumentStore
from base_worker import WorkerDefinition
from orchestrator import OrchestratorAgent

logging.basicConfig(level=logging.WARNING)

# ── build the document store ─────────────────────────────────────────────────
_STORE = RAGDocumentStore(
    persist_directory=str(_REPO / "data" / "rag"),
)

# Ingest the project documents if the collection is empty
if _STORE._collection.count() == 0:
    docs_dir = _REPO / "week7-rag" / "documents"
    for txt_file in sorted(docs_dir.glob("*.txt")):
        _STORE.ingest_file(str(txt_file))
    print()

# ── search tool ──────────────────────────────────────────────────────────────
_search_tool_definition = {
    "name": "search_documents",
    "description": (
        "Search ingested project documents for information relevant to a query. "
        "Returns the top matching passages with their source document names."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query",
            }
        },
        "required": ["query"],
    },
}


def _search_fn(query: str) -> str:
    """Wrap RAGDocumentStore.search() and format results for the worker."""
    chunks, distances = _STORE.search(query, k=5)
    if not chunks:
        return f"No results found for query: {query!r}"

    lines: list[str] = [f"Search results for: {query!r}\n"]
    for i, (chunk, dist) in enumerate(zip(chunks, distances), 1):
        similarity = round(1 - dist, 3)
        lines.append(
            f"[{i}] Source: {chunk.document_name}  (similarity={similarity})\n"
            f"{chunk.content.strip()}\n"
        )
    return "\n".join(lines)


# ── worker definition ─────────────────────────────────────────────────────────
retrieval_worker_def = WorkerDefinition(
    name="retrieval",
    description=(
        "Searches ingested documents for relevant information. "
        "Use for any question that requires looking up facts from documents."
    ),
    system_prompt=(
        "You are a document retrieval specialist.\n"
        "Your job is to find the most relevant information from "
        "documents to answer a specific research question.\n\n"
        "Search thoroughly — use multiple queries if needed.\n"
        "Always cite which document each finding came from.\n"
        "If you cannot find relevant information, say so clearly."
    ),
    tools=[_search_tool_definition],
    tool_functions={"search_documents": _search_fn},
    model="claude-haiku-4-5-20251001",
    max_steps=4,
)

# ── orchestrator ──────────────────────────────────────────────────────────────
orchestrator = OrchestratorAgent(
    workers=[retrieval_worker_def],
    model="claude-sonnet-4-5",
    max_orchestration_steps=10,
)

# ── run ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    goal = (
        "What embedding model does this project use, "
        "what are its specifications, and what vector "
        "database stores its output?"
    )

    print("=" * 60)
    print("GOAL:", goal)
    print("=" * 60)

    result = orchestrator.run(goal, verbose=True)

    print("\n" + "=" * 60)
    print("FINAL RESULT")
    print("=" * 60)
    print(f"Answer:     {result.get('answer', 'N/A')}")
    print(f"Confidence: {result.get('confidence', 'N/A')}")
    print(f"Sources:    {result.get('sources', [])}")
    print(f"Workers:    {result.get('workers_used', [])}")
    print(f"Tokens:     {result.get('total_tokens', 0):,}")
    print(f"Steps:      {result.get('orchestration_steps', 0)}")
