"""
week8-multiagent/retrieval_worker.py

Factory for a RetrievalWorker that searches RAGDocumentStore for
information relevant to a research question.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "week7-rag"))

from document_store import RAGDocumentStore
from base_worker import WorkerDefinition

_SEARCH_TOOL_DEFINITION = {
    "name": "search_documents",
    "description": (
        "Search ingested project documents for information relevant to a query. "
        "Returns the top matching passages with their source document names."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The search query"}
        },
        "required": ["query"],
    },
}


def create_retrieval_worker(document_store: RAGDocumentStore) -> WorkerDefinition:
    """
    Build a WorkerDefinition for the RetrievalWorker.

    Args:
        document_store: An initialised RAGDocumentStore to search against.

    Returns:
        WorkerDefinition configured for document retrieval with Haiku.
    """

    def _search_fn(query: str) -> str:
        """Search the document store and format results for the worker."""
        chunks, distances = document_store.search(query, k=5)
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

    return WorkerDefinition(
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
        tools=[_SEARCH_TOOL_DEFINITION],
        tool_functions={"search_documents": _search_fn},
        model="claude-haiku-4-5-20251001",
        max_steps=4,
    )
