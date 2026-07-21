"""
week7-rag/retrieval_pipeline.py

Full retrieval pipeline combining HybridSearcher (vector + BM25) with
LLM-based re-ranking (Reranker) and Claude generation (RAGPipeline).
"""

import logging
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup: week7-rag/ for local modules, week2-streaming/modules for APIClient
# ---------------------------------------------------------------------------
_WEEK7 = str(Path(__file__).parent)
_WEEK2_MODULES = str(Path(__file__).parent.parent / "week2-streaming" / "modules")
if _WEEK2_MODULES not in sys.path:
    sys.path.insert(0, _WEEK2_MODULES)
# Ensure week7-rag is at front so its document_store wins over week2's
if _WEEK7 in sys.path:
    sys.path.remove(_WEEK7)
sys.path.insert(0, _WEEK7)

from api_client import APIClient  # noqa: E402
from document_store import DocumentChunk, RAGDocumentStore  # noqa: E402
from hybrid_search import HybridSearcher  # noqa: E402
from rag_pipeline import RAGPipeline, _SYSTEM_PROMPT  # noqa: E402
from reranker import Reranker  # noqa: E402

logger = logging.getLogger(__name__)


class AdvancedRAGPipeline:
    """
    Full retrieval pipeline: HybridSearch → Reranker → Claude generation.

    Three retrieval modes are supported via constructor flags:
      - Basic (use_hybrid=False, use_reranking=False): vector search only
      - Hybrid (use_hybrid=True, use_reranking=False): vector + BM25 via RRF
      - Full  (use_hybrid=True, use_reranking=True):  hybrid + LLM re-rank

    The generation step always uses claude-sonnet-4-5 via RAGPipeline's
    prompt pattern so answers remain grounded in retrieved context only.
    """

    def __init__(
        self,
        document_store: RAGDocumentStore,
        use_hybrid: bool = True,
        use_reranking: bool = True,
        retrieve_k: int = 20,
        rerank_k: int = 5,
        final_k: int = 3,
        generation_model: str = "claude-sonnet-4-5",
        reranker_model: str = "claude-haiku-4-5-20251001",
    ) -> None:
        """
        Initialise the advanced pipeline.

        Args:
            document_store: A populated RAGDocumentStore instance.
            use_hybrid: If True, use HybridSearcher (vector + BM25).
                        If False, use vector-only search.
            use_reranking: If True, apply LLM re-ranking after retrieval.
                           Ignored when len(chunks) <= final_k.
            retrieve_k: Number of candidates to retrieve in the first stage.
            rerank_k: Number of chunks to keep after re-ranking
                      (before final_k slice).
            final_k: Maximum chunks passed to the generation step.
            generation_model: Claude model used for answer generation.
            reranker_model: Claude model used for re-ranking judgements.
        """
        self._store = document_store
        self.use_hybrid = use_hybrid
        self.use_reranking = use_reranking
        self.retrieve_k = retrieve_k
        self.rerank_k = rerank_k
        self.final_k = final_k

        self._api = APIClient(model=generation_model)

        self._hybrid: HybridSearcher | None = None
        if use_hybrid:
            self._hybrid = HybridSearcher(document_store)

        self._reranker: Reranker | None = None
        if use_reranking:
            self._reranker = Reranker(model=reranker_model)

        # Kept as a convenience fallback for the basic pipeline comparison leg
        self._basic_pipeline = RAGPipeline(document_store, model=generation_model)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def query(self, question: str) -> dict:
        """
        Retrieve, (optionally) re-rank, and generate a grounded answer.

        Pipeline stages:
          1. Retrieval — hybrid (vector+BM25) or vector-only, *retrieve_k* candidates
          2. Re-ranking — LLM judge trims to *rerank_k*, then sliced to *final_k*
          3. Generation — Claude Sonnet answers from formatted context only

        Args:
            question: The user's question.

        Returns:
            Dict with keys:
                answer (str): Claude's grounded answer.
                chunks_retrieved (int): Candidates from stage 1.
                chunks_after_rerank (int): Candidates after stage 2 (== chunks_retrieved
                    when reranking is disabled).
                chunks_used (int): Chunks actually sent to the generation step.
                sources (list[dict]): [{document_name, preview}] for each used chunk.
                tokens_used (int): Total input + output tokens for the generation call.
        """
        # --- Stage 1: Retrieval -------------------------------------------
        chunks = self._retrieve(question, k=self.retrieve_k)
        chunks_retrieved = len(chunks)

        if not chunks:
            return {
                "answer": "I don't have any documents relevant to that question.",
                "chunks_retrieved": 0,
                "chunks_after_rerank": 0,
                "chunks_used": 0,
                "sources": [],
                "tokens_used": 0,
            }

        # --- Stage 2: Re-ranking ------------------------------------------
        if self.use_reranking and self._reranker and len(chunks) > self.final_k:
            chunks = self._reranker.rerank(question, chunks, top_k=self.rerank_k)

        chunks_after_rerank = len(chunks)
        chunks = chunks[: self.final_k]

        # --- Stage 3: Generation ------------------------------------------
        context = self._store.format_context(chunks)
        user_message = (
            f"Context from documents:\n{context}\n\n"
            f"Question: {question}\n\n"
            "Answer based only on the context above."
        )

        response_text, usage = self._api.complete(
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
            max_tokens=1024,
        )

        total_tokens = usage.get("total_tokens") or (
            usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
        )

        unique_docs = sorted({c.document_name for c in chunks})
        print(
            f"[ADVANCED_RAG] retrieved={chunks_retrieved} → "
            f"reranked={chunks_after_rerank} → used={len(chunks)} | "
            f"docs={unique_docs} | {total_tokens} tokens"
        )

        sources = [
            {"document_name": c.document_name, "preview": c.content[:200]}
            for c in chunks
        ]

        return {
            "answer": response_text,
            "chunks_retrieved": chunks_retrieved,
            "chunks_after_rerank": chunks_after_rerank,
            "chunks_used": len(chunks),
            "sources": sources,
            "tokens_used": total_tokens,
        }

    def compare_pipelines(self, question: str) -> dict:
        """
        Run the same question through three pipeline configurations and compare.

        Pipelines compared:
          1. Basic  — vector-only retrieval, no re-ranking
          2. Hybrid — vector + BM25, no re-ranking
          3. Full   — vector + BM25 + LLM re-ranking

        Each pipeline uses the same *final_k* chunks for generation.
        Timing and token usage are measured per pipeline.

        Args:
            question: The user's question to run through all three pipelines.

        Returns:
            Dict with keys "basic", "hybrid", "full", each containing:
                answer (str), chunks_used (int), tokens_used (int),
                elapsed_seconds (float).
            Also contains "question" (str).
        """
        results: dict = {"question": question}

        configs = [
            ("basic",  False, False),
            ("hybrid", True,  False),
            ("full",   True,  True),
        ]

        for label, use_hyb, use_rer in configs:
            t0 = time.perf_counter()
            chunks = self._retrieve(question, k=self.retrieve_k, force_hybrid=use_hyb)

            if use_rer and self._reranker and len(chunks) > self.final_k:
                chunks = self._reranker.rerank(question, chunks, top_k=self.rerank_k)

            chunks = chunks[: self.final_k]

            context = self._store.format_context(chunks)
            user_message = (
                f"Context from documents:\n{context}\n\n"
                f"Question: {question}\n\n"
                "Answer based only on the context above."
            )

            answer_text, usage = self._api.complete(
                system=_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_message}],
                max_tokens=1024,
            )

            elapsed = time.perf_counter() - t0
            total_tokens = usage.get("total_tokens") or (
                usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
            )

            results[label] = {
                "answer": answer_text,
                "chunks_used": len(chunks),
                "tokens_used": total_tokens,
                "elapsed_seconds": round(elapsed, 2),
            }

        self._print_comparison(question, results)
        return results

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _retrieve(
        self,
        question: str,
        k: int,
        force_hybrid: bool | None = None,
    ) -> list[DocumentChunk]:
        """
        Run retrieval using hybrid or vector-only search.

        Args:
            question: Search query.
            k: Number of candidates to retrieve.
            force_hybrid: Override self.use_hybrid when not None.
                          Used by compare_pipelines() to test both legs.

        Returns:
            List of DocumentChunk objects in ranked order.
        """
        use_hyb = self.use_hybrid if force_hybrid is None else force_hybrid

        if use_hyb and self._hybrid:
            return self._hybrid.search(
                question,
                k=k,
                vector_k=k,
                bm25_k=k,
            )

        chunks, _distances = self._store.search(question, k=k)
        return chunks

    @staticmethod
    def _print_comparison(question: str, results: dict) -> None:
        """Print a formatted comparison table to stdout."""
        col_w = 14
        labels = ["basic", "hybrid", "full"]

        print()
        print("=" * 60)
        print(f"PIPELINE COMPARISON")
        print(f"Question: {question[:55]}")
        print("=" * 60)
        print(f"{'Metric':<20}", end="")
        for lbl in labels:
            print(f"{lbl:>{col_w}}", end="")
        print()
        print("-" * (20 + col_w * len(labels)))

        for metric, fmt in [
            ("chunks_used",     "{:>14d}"),
            ("tokens_used",     "{:>14d}"),
            ("elapsed_seconds", "{:>13.2f}s"),
        ]:
            print(f"{metric:<20}", end="")
            for lbl in labels:
                print(fmt.format(results[lbl][metric]), end="")
            print()

        print("=" * 60)

        for lbl in labels:
            answer = results[lbl]["answer"]
            preview = answer[:120].replace("\n", " ")
            print(f"\n[{lbl.upper()}] {preview}{'...' if len(answer) > 120 else ''}")

        print()


# ---------------------------------------------------------------------------
# CLI demo
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)

    store = RAGDocumentStore()

    if not store.list_documents():
        for f in ["ai_concepts.txt", "python_notes.txt", "project_notes.txt"]:
            store.ingest_file(f"week7-rag/documents/{f}")

    pipeline = AdvancedRAGPipeline(
        store,
        use_hybrid=True,
        use_reranking=True,
        retrieve_k=20,
        rerank_k=5,
        final_k=3,
    )

    test_questions = [
        "What is retrieval augmented generation?",
        "How do I run pytest tests?",
        "What chunk size is recommended for RAG?",
    ]

    for q in test_questions:
        print(f"\n{'='*60}\nQ: {q}\n{'='*60}")
        result = pipeline.query(q)
        print(f"A: {result['answer'][:400]}")
        print(
            f"\nStats: retrieved={result['chunks_retrieved']} "
            f"reranked={result['chunks_after_rerank']} "
            f"used={result['chunks_used']} "
            f"tokens={result['tokens_used']}"
        )

    print("\n\n--- Pipeline Comparison ---")
    pipeline.compare_pipelines(test_questions[0])
