"""
week8-multiagent/fact_check_worker.py

Factory for a FactCheckWorker that verifies specific claims against
source documents via RAGDocumentStore search.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "week7-rag"))

from document_store import RAGDocumentStore
from base_worker import WorkerDefinition

_SYSTEM_PROMPT = (
    "You are a fact-checking specialist. Your job is to verify "
    "whether specific claims are supported by source documents.\n\n"
    "For each claim you receive:\n"
    "1. Search for evidence supporting or contradicting it\n"
    "2. Assess confidence: does the document explicitly state this?\n"
    "3. Return a clear verdict: VERIFIED, UNVERIFIED, or CONTRADICTED\n\n"
    "Be conservative — only mark VERIFIED if the document explicitly "
    "states the fact, not if it merely implies it."
)

_SEARCH_TOOL_DEFINITION = {
    "name": "search_documents",
    "description": (
        "Search ingested project documents for evidence supporting or "
        "contradicting a claim. Returns the top matching passages with "
        "their source document names."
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

# Appended to system_prompt so Claude sees the fact-check result schema
# before the generic _RESULT_FORMAT_SUFFIX that BaseWorker appends.
_RESULT_FORMAT_OVERRIDE = """

When you have searched and evaluated the evidence, return your verdict
in this EXACT format:
<thought>I have assessed the evidence and reached a verdict because...</thought>
<result>
{
  "status": "success",
  "result": {
    "claim": "<the exact claim you were asked to verify>",
    "verdict": "VERIFIED | UNVERIFIED | CONTRADICTED",
    "evidence": "<the relevant passage from the document, or 'No relevant passage found'>",
    "source": "<document name, or 'N/A'>",
    "confidence": "high | medium | low"
  },
  "confidence": "<same value as result.confidence>",
  "sources": ["<document name, or empty list>"]
}
</result>"""


def create_fact_check_worker(document_store: RAGDocumentStore) -> WorkerDefinition:
    """
    Build a WorkerDefinition for the FactCheckWorker.

    The returned definition is ready to pass directly to OrchestratorAgent
    or to BaseWorker.

    Args:
        document_store: An initialised RAGDocumentStore to search against.

    Returns:
        WorkerDefinition configured for fact-checking with Haiku.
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
        name="fact_checker",
        description=(
            "Verifies specific claims against source documents. "
            "Given a claim, searches for evidence that confirms or contradicts it. "
            "Use after retrieval to validate findings before including them in a report."
        ),
        system_prompt=_SYSTEM_PROMPT + _RESULT_FORMAT_OVERRIDE,
        tools=[_SEARCH_TOOL_DEFINITION],
        tool_functions={"search_documents": _search_fn},
        model="claude-haiku-4-5-20251001",
        max_steps=4,
    )
