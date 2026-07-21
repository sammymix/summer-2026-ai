"""
week7-rag/agentic_rag.py

Agentic RAG pipeline that iteratively retrieves and evaluates context
before generating a final answer.  Uses a Sonnet planner, Haiku sufficiency
evaluator, and hybrid or vector-only search depending on configuration.
"""

import json
import logging
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup — make week2-streaming/modules and week7-rag importable
# ---------------------------------------------------------------------------
_WEEK2_MODULES = str(Path(__file__).parent.parent / "week2-streaming" / "modules")
_WEEK7_PATH = str(Path(__file__).parent)

# week7 path must be at index 0 so its modules (e.g. document_store) take
# priority over any same-named module already on sys.path (e.g. from week2).
if _WEEK7_PATH in sys.path:
    sys.path.remove(_WEEK7_PATH)
sys.path.insert(0, _WEEK7_PATH)

if _WEEK2_MODULES not in sys.path:
    sys.path.append(_WEEK2_MODULES)  # lowest priority — must not shadow week7

from api_client import APIClient  # noqa: E402
from document_store import DocumentChunk, RAGDocumentStore  # noqa: E402
from hybrid_search import HybridSearcher  # noqa: E402

logger = logging.getLogger(__name__)

_HAIKU_MODEL = "claude-haiku-4-5-20251001"


# ---------------------------------------------------------------------------
# Module-level helper
# ---------------------------------------------------------------------------


def deduplicate(chunks: list[DocumentChunk]) -> list[DocumentChunk]:
    """
    Remove chunks with duplicate chunk_id, keeping the first occurrence.

    Args:
        chunks: List of DocumentChunk objects, possibly containing duplicates.

    Returns:
        New list with each chunk_id appearing at most once, in original order.
    """
    seen: set[str] = set()
    result: list[DocumentChunk] = []
    for chunk in chunks:
        if chunk.chunk_id not in seen:
            seen.add(chunk.chunk_id)
            result.append(chunk)
    return result


# ---------------------------------------------------------------------------
# AgenticRAG
# ---------------------------------------------------------------------------


class AgenticRAG:
    """
    Iterative retrieval-augmented generation pipeline.

    Uses a Sonnet planner to decompose the question into search queries,
    executes retrieval (hybrid or vector-only), evaluates sufficiency with
    Haiku after each retrieval round, reformulates queries as needed, then
    generates a final cited answer with Sonnet.
    """

    def __init__(
        self,
        document_store: RAGDocumentStore,
        use_hybrid: bool = True,
        max_retrieval_steps: int = 4,
        model: str = "claude-sonnet-4-5",
    ) -> None:
        """
        Initialise the agentic RAG pipeline.

        Args:
            document_store: An already-initialised RAGDocumentStore instance.
            use_hybrid: When True, wrap the store in a HybridSearcher
                (BM25 + vector + RRF).  When False, use vector search only.
            max_retrieval_steps: Maximum number of sufficiency-evaluation and
                query-reformulation cycles after the initial retrieval pass.
            model: Claude model identifier used for planning and generation.
        """
        self._document_store = document_store
        self._use_hybrid = use_hybrid
        self._max_retrieval_steps = max_retrieval_steps

        if use_hybrid:
            self._hybrid_searcher: HybridSearcher | None = HybridSearcher(document_store)
        else:
            self._hybrid_searcher = None

        self._client = APIClient(model=model)
        self._haiku_client = APIClient(model=_HAIKU_MODEL)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _search(self, query: str, k: int = 5) -> list[DocumentChunk]:
        """
        Run a single search against the configured retrieval backend.

        Args:
            query: Free-text search query.
            k: Number of chunks to return.

        Returns:
            List of up to *k* DocumentChunk objects, most relevant first.
        """
        if self._use_hybrid and self._hybrid_searcher is not None:
            return self._hybrid_searcher.search(query, k=k)
        chunks, _distances = self._document_store.search(query, k=k)
        return chunks

    def _evaluate_sufficiency(
        self,
        question: str,
        context: str,
        step_num: int,
        verbose: bool = True,
    ) -> tuple[bool, str]:
        """
        Ask Haiku whether the accumulated context is sufficient to answer
        the question, and if not, what query to try next.

        Args:
            question: The original user question.
            context: All retrieved context accumulated so far (may be
                truncated before being sent to the model).
            step_num: Current evaluation step number (1-based), used in
                the printed diagnostic line.
            verbose: When True, print the eval diagnostic line.

        Returns:
            Tuple of (sufficient, suggested_query) where sufficient is True
            when the context is adequate and suggested_query is the next
            search query to try (or "" when sufficient or no suggestion).
        """
        prompt = (
            f"You are evaluating whether retrieved context is sufficient "
            f"to answer a question.\n\n"
            f"Question: {question}\n\n"
            f"Retrieved context so far:\n{context[:2000]}\n\n"
            f"Is this context sufficient to give a complete, accurate answer?\n\n"
            f"Return ONLY raw JSON. No code fences. Start with {{.\n"
            f"{{\n"
            f'  "sufficient": true or false,\n'
            f'  "missing": "what information is still needed, or empty string if sufficient",\n'
            f'  "suggested_query": "a better search query to find missing info, or empty string"\n'
            f"}}"
        )

        try:
            text, _usage = self._haiku_client.complete(
                system="You are a precise evaluator. Return ONLY raw JSON.",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=256,
                use_cache=False,
            )
            parsed = json.loads(text.strip())
            sufficient: bool = bool(parsed.get("sufficient", True))
            missing: str = str(parsed.get("missing", ""))
            suggested_query: str = str(parsed.get("suggested_query", ""))
        except Exception as exc:
            logger.warning(
                "_evaluate_sufficiency failed: %s — assuming sufficient", exc
            )
            sufficient = True
            missing = ""
            suggested_query = ""

        if verbose:
            print(
                f"[EVAL step {step_num}] sufficient={sufficient} "
                f"missing={missing[:60]}"
            )
        return sufficient, suggested_query

    def _generate_answer(
        self,
        question: str,
        all_chunks: list[DocumentChunk],
    ) -> str:
        """
        Generate the final answer from deduplicated retrieved chunks.

        Args:
            question: The original user question.
            all_chunks: All retrieved chunks (deduplication applied internally).

        Returns:
            The generated answer text.
        """
        final_chunks = deduplicate(all_chunks)
        context = self._document_store.format_context(final_chunks, max_chars=6000)

        system = (
            "You are a precise research assistant. Answer ONLY from the "
            "provided document context. If the context does not contain the "
            "answer, say so explicitly. Cite the source document for each claim."
        )
        user = f"Context:\n{context}\n\nQuestion: {question}"

        answer, _usage = self._client.complete(
            system=system,
            messages=[{"role": "user", "content": user}],
            max_tokens=1024,
            use_cache=False,
        )
        return answer

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def query(
        self,
        question: str,
        verbose: bool = True,
    ) -> dict:
        """
        Answer *question* using iterative retrieval and sufficiency evaluation.

        Pipeline:
        1. Sonnet decomposes the question into 1–3 distinct search queries.
        2. All initial queries are executed and chunks are accumulated.
        3. A Haiku evaluator decides whether the context is sufficient.
        4. If not, the evaluator suggests a reformulated query which is
           executed and the loop continues (up to max_retrieval_steps).
        5. Sonnet generates a final cited answer from all retrieved chunks.

        Args:
            question: The user's research question.
            verbose: When True, print diagnostic lines for each step.

        Returns:
            Dict with keys:
              "answer"           — the generated answer string
              "queries_used"     — list of all search queries executed
              "chunks_retrieved" — number of unique chunks used
              "retrieval_steps"  — number of sufficiency-eval cycles run
              "sources"          — list of unique source document names
        """
        all_chunks: list[DocumentChunk] = []
        all_queries: list[str] = []
        step = 0

        # ── Step 0: decompose question into initial search queries ────────────
        plan_prompt = (
            f"Given this question, what search queries would retrieve "
            f"the most relevant information from a document collection?\n\n"
            f"Question: {question}\n\n"
            f"Return ONLY raw JSON. No code fences. Start with [.\n"
            f'["query 1", "query 2"]\n\n'
            f"1-3 queries maximum. Make them specific and distinct."
        )

        try:
            plan_text, _usage = self._client.complete(
                system="You are a search query planner. Return ONLY a raw JSON array.",
                messages=[{"role": "user", "content": plan_prompt}],
                max_tokens=256,
                use_cache=False,
            )
            initial_queries: list[str] = json.loads(plan_text.strip())
            if not isinstance(initial_queries, list):
                raise ValueError("Expected a JSON array")
        except Exception as exc:
            logger.warning(
                "query planning failed: %s — falling back to original question", exc
            )
            initial_queries = [question]

        if verbose:
            print(f"[PLAN] Generated {len(initial_queries)} search queries:")
            print(f"       {initial_queries}")

        # ── Execute initial queries ───────────────────────────────────────────
        for initial_query in initial_queries:
            chunks = self._search(initial_query, k=5)
            all_chunks.extend(chunks)
            all_queries.append(initial_query)

            if verbose:
                print(f"[SEARCH] '{initial_query}' → {len(chunks)} chunks")

        # ── Iterative sufficiency loop ────────────────────────────────────────
        while step < self._max_retrieval_steps:
            step += 1

            context = self._document_store.format_context(
                deduplicate(all_chunks), max_chars=4000
            )

            sufficient, suggested_query = self._evaluate_sufficiency(
                question, context, step, verbose=verbose
            )

            if sufficient:
                if verbose:
                    print(f"[DONE] Sufficient context after {step} eval steps")
                break

            if not suggested_query:
                if verbose:
                    print("[DONE] No suggested query — proceeding with available context")
                break

            if suggested_query in all_queries:
                if verbose:
                    print(f"[DONE] Suggested query already tried: '{suggested_query}'")
                break

            if verbose:
                print(f"[SEARCH] Reformulated: '{suggested_query}'")

            new_chunks = self._search(suggested_query, k=5)
            all_chunks.extend(new_chunks)
            all_queries.append(suggested_query)

        # ── Generate final answer ─────────────────────────────────────────────
        answer = self._generate_answer(question, all_chunks)

        final_chunks = deduplicate(all_chunks)
        sources = list({c.document_name for c in final_chunks})

        return {
            "answer": answer,
            "queries_used": all_queries,
            "chunks_retrieved": len(final_chunks),
            "retrieval_steps": step,
            "sources": sources,
        }


# ---------------------------------------------------------------------------
# Demo entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)

    _WEEK6_MEMORY = str(Path(__file__).parent.parent / "week6-memory")
    if _WEEK6_MEMORY not in sys.path:
        sys.path.insert(0, _WEEK6_MEMORY)

    docs_dir = Path(__file__).parent / "documents"

    store = RAGDocumentStore(persist_directory="data/agentic_rag_demo")
    store.clear()

    print("Loading documents...")
    for doc_path in sorted(docs_dir.glob("*.txt")):
        store.add_document(doc_path.read_text(encoding="utf-8"), doc_path.name)
        print(f"  + {doc_path.name}")

    rag = AgenticRAG(store, use_hybrid=True, max_retrieval_steps=3)

    questions = [
        "What AI concepts are covered in the learning materials?",
        "What is the technology stack used in this project?",
    ]

    for question in questions:
        print(f"\n{'='*60}")
        print(f"Q: {question}")
        print("=" * 60)
        result = rag.query(question, verbose=True)
        print(f"\nAnswer:\n{result['answer']}")
        print(f"\nSources: {result['sources']}")
        print(f"Chunks used: {result['chunks_retrieved']}  |  Steps: {result['retrieval_steps']}")
