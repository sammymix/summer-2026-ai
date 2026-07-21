"""
week7-rag/rag_pipeline.py

Connects RAGDocumentStore retrieval to Claude generation.
"""

import logging
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup: week7-rag/ first (own modules), then week2-streaming/modules
# ---------------------------------------------------------------------------
_WEEK7 = str(Path(__file__).parent)
_WEEK2_MODULES = str(Path(__file__).parent.parent / "week2-streaming" / "modules")
# Insert week7 first so its modules shadow any same-named modules in week2
for _p in [_WEEK2_MODULES, _WEEK7]:
    sys.path.insert(0, _p)

from api_client import APIClient  # noqa: E402
from document_store import DocumentChunk, RAGDocumentStore  # noqa: E402

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are a precise research assistant with access \
to document excerpts. Answer questions based ONLY on the \
provided document context.

Rules:
- Only use information from the provided context
- If the context doesn't contain the answer, say so clearly
- Quote relevant passages when helpful
- Cite the source document name for each claim
- Do not use your general knowledge to fill gaps"""


class RAGPipeline:
    """
    Connects RAGDocumentStore retrieval to Claude generation.

    Retrieves relevant chunks for a question, formats them as context,
    and sends the question + context to Claude for grounded answering.
    """

    def __init__(
        self,
        document_store: RAGDocumentStore,
        model: str = "claude-sonnet-4-5",
        k: int = 5,
    ) -> None:
        """
        Initialise the pipeline.

        Args:
            document_store: A populated RAGDocumentStore instance.
            model: Claude model identifier to use for generation.
            k: Number of chunks to retrieve per query.
        """
        self._store = document_store
        self._api = APIClient(model=model)
        self.k = k

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def query(
        self,
        question: str,
        document_filter: str | None = None,
        stream: bool = False,
    ) -> str:
        """
        Retrieve relevant chunks and generate a grounded answer.

        Args:
            question: The user's question.
            document_filter: If set, restrict retrieval to this document_name.
            stream: If True, stream generation (result is still returned as str).

        Returns:
            Claude's answer grounded in the retrieved context, or a
            "no documents" message if retrieval returns nothing.
        """
        chunks, _distances = self._store.search(
            question, k=self.k, document_filter=document_filter
        )

        if not chunks:
            return "I don't have any documents relevant to that question."

        context = self._store.format_context(chunks)
        user = (
            f"Context from documents:\n{context}\n\nQuestion: {question}"
            "\n\nAnswer based only on the context above."
        )

        if stream:
            return self._stream_query(user, chunks)

        response_text, usage = self._api.complete(
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user}],
            max_tokens=1024,
        )

        self._print_usage(chunks, usage)
        return response_text

    def query_with_sources(
        self,
        question: str,
        k: int = 5,
    ) -> dict:
        """
        Retrieve relevant chunks, generate an answer, and return structured output.

        Args:
            question: The user's question.
            k: Number of chunks to retrieve (overrides instance default).

        Returns:
            Dict with keys:
                answer (str), sources (list[dict] with document_name + excerpt),
                chunks_retrieved (int), tokens_used (int).
        """
        chunks, _distances = self._store.search(question, k=k)

        if not chunks:
            return {
                "answer": "I don't have any documents relevant to that question.",
                "sources": [],
                "chunks_retrieved": 0,
                "tokens_used": 0,
            }

        context = self._store.format_context(chunks)
        user = (
            f"Context from documents:\n{context}\n\nQuestion: {question}"
            "\n\nAnswer based only on the context above."
        )

        response_text, usage = self._api.complete(
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user}],
            max_tokens=1024,
        )

        self._print_usage(chunks, usage)

        sources = [
            {"document_name": c.document_name, "excerpt": c.content[:200]}
            for c in chunks
        ]

        return {
            "answer": response_text,
            "sources": sources,
            "chunks_retrieved": len(chunks),
            "tokens_used": usage["total_tokens"],
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _stream_query(self, user: str, chunks: list[DocumentChunk]) -> str:
        """Stream generation and return the full response text."""
        tokens: list[str] = []
        usage: dict = {}

        for item in self._api.stream(
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user}],
            max_tokens=1024,
        ):
            if isinstance(item, dict):
                usage = item
            else:
                tokens.append(item)

        response_text = "".join(tokens)
        if usage:
            self._print_usage(chunks, usage)
        return response_text

    @staticmethod
    def _print_usage(chunks: list[DocumentChunk], usage: dict) -> None:
        """Print a one-line RAG usage summary."""
        unique_docs = sorted({c.document_name for c in chunks})
        total_tokens = usage.get("total_tokens") or (
            usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
        )
        print(
            f"[RAG] {len(chunks)} chunks from {unique_docs} | {total_tokens} tokens"
        )


# ---------------------------------------------------------------------------
# CLI demo
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)

    store = RAGDocumentStore()

    if not store.list_documents():
        for f in ["ai_concepts.txt", "python_notes.txt", "project_notes.txt"]:
            store.ingest_file(f"week7-rag/documents/{f}")

    pipeline = RAGPipeline(store)

    test_questions = [
        "What is retrieval augmented generation?",
        "How do I run pytest tests?",
        "What chunk size is recommended for RAG?",
        "What is the project timezone?",
        "What is quantum computing?",  # not in docs
    ]

    for q in test_questions:
        print(f"\nQ: {q}")
        answer = pipeline.query(q)
        print(f"A: {answer[:300]}")
        print("-" * 40)
