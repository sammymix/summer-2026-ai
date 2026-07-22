"""
week7-rag/reranker.py

LLM-based re-ranker that uses Claude Haiku to reorder retrieved
DocumentChunk objects by relevance to the query.
"""

import json
import logging
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup: week2-streaming/modules for APIClient, week7-rag for document_store
# ---------------------------------------------------------------------------
_WEEK2_MODULES = str(Path(__file__).parent.parent / "week2-streaming" / "modules")
_WEEK7 = str(Path(__file__).parent)
for _p in [_WEEK2_MODULES, _WEEK7]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from api_client import APIClient  # noqa: E402
from document_store import DocumentChunk  # noqa: E402

logger = logging.getLogger(__name__)


class Reranker:
    """
    LLM-based re-ranker using Claude Haiku to reorder DocumentChunks
    by relevance to a query.

    Uses APIClient.complete() to call Haiku with a ranking prompt,
    parses the returned JSON index array, and reorders chunks accordingly.
    Falls back to the original order on any parse failure.
    """

    def __init__(self, model: str = "claude-haiku-4-5-20251001") -> None:
        """
        Initialise the reranker.

        Args:
            model: Claude model identifier to use for ranking calls.
        """
        self._model = model
        self._api_client = APIClient(model=model)

    def rerank(
        self,
        query: str,
        chunks: list[DocumentChunk],
        top_k: int = 5,
    ) -> list[DocumentChunk]:
        """
        Reorder *chunks* by relevance to *query* using Haiku, return top_k.

        If len(chunks) <= top_k, returns chunks as-is without calling the API.
        At most 10 chunks are presented to Haiku; any extras beyond 10 are
        appended after the reranked set in their original order.

        Args:
            query: The user question to rank against.
            chunks: Candidate DocumentChunk objects to rerank.
            top_k: Number of chunks to return.

        Returns:
            Up to *top_k* DocumentChunk objects in reranked order.
        """
        if len(chunks) <= top_k:
            return chunks

        candidates = chunks[:10]  # cap presented to Haiku

        excerpt_lines: list[str] = []
        for i, chunk in enumerate(candidates, start=1):
            preview = chunk.content[:300].replace("\n", " ")
            excerpt_lines.append(f"[{i}] Source: {chunk.document_name}\n{preview}")
        excerpts_block = "\n\n".join(excerpt_lines)

        example = list(range(len(candidates), 0, -1))
        prompt = (
            "You are a relevance judge. Given a question and document "
            "excerpts, rank the excerpts from most to least relevant "
            "to answering the question.\n\n"
            f"Question: {query}\n\n"
            f"Excerpts:\n{excerpts_block}\n\n"
            "Return ONLY a JSON array of indices in order of relevance, "
            "most relevant first. No explanation. "
            "Return ONLY raw JSON. No code fences. No backticks. "
            f"Start with [ and end with ].\n\n"
            f"Example for {len(candidates)} excerpts: {example}"
        )

        system = "You are a relevance ranking assistant. Output only valid JSON."
        messages = [{"role": "user", "content": prompt}]

        try:
            response_text, usage = self._api_client.complete(
                system=system, messages=messages
            )
            logger.info(
                "[RERANK] input=%d output=%d",
                usage.get("input_tokens", 0),
                usage.get("output_tokens", 0),
            )

            text = response_text.strip()
            if not text.startswith("["):
                start = text.find("[")
                text = text[start:] if start != -1 else "[]"

            indices: list[int] = json.loads(text)

            reranked: list[DocumentChunk] = []
            seen: set[int] = set()
            for idx in indices:
                zero = idx - 1  # prompt uses 1-based indices
                if 0 <= zero < len(candidates) and zero not in seen:
                    reranked.append(candidates[zero])
                    seen.add(zero)

            # Append any candidates Haiku omitted, in original order
            for i, chunk in enumerate(candidates):
                if i not in seen:
                    reranked.append(chunk)

            # Append chunks beyond the 10-candidate cap in original order
            reranked.extend(chunks[10:])

            result = reranked[:top_k]
            print(f"[RERANK] {len(chunks)} → {len(result)} chunks (reranked by Haiku)")
            return result

        except Exception as exc:
            logger.warning(
                "[RERANK] parse failure (%s) — returning original order", exc
            )
            return chunks[:top_k]

    def rerank_with_scores(
        self,
        query: str,
        chunks: list[DocumentChunk],
    ) -> list[tuple[DocumentChunk, float]]:
        """
        Score each chunk for relevance to *query* and return sorted results.

        Asks Haiku to assign a 0.0–1.0 relevance score and a brief reason
        to each chunk, then returns (chunk, score) pairs sorted descending.

        On any parse failure, falls back to harmonic-rank scores (1.0 / rank)
        so the caller always receives a complete list.

        Args:
            query: The user question to score against.
            chunks: DocumentChunk objects to score.

        Returns:
            List of (DocumentChunk, float) tuples sorted by score descending.
        """
        candidates = chunks[:10]

        excerpt_lines: list[str] = []
        for i, chunk in enumerate(candidates, start=1):
            preview = chunk.content[:300].replace("\n", " ")
            excerpt_lines.append(f"[{i}] Source: {chunk.document_name}\n{preview}")
        excerpts_block = "\n\n".join(excerpt_lines)

        prompt = (
            "You are a relevance judge. Score each excerpt for relevance "
            "to the question on a scale from 0.0 (irrelevant) to 1.0 "
            "(perfectly answers the question).\n\n"
            f"Question: {query}\n\n"
            f"Excerpts:\n{excerpts_block}\n\n"
            "Return ONLY a JSON array of objects:\n"
            '[{"index": 1, "score": 0.95, "reason": "directly answers"}, '
            '{"index": 2, "score": 0.3, "reason": "tangentially related"}]\n'
            "Return ONLY raw JSON. No code fences. No backticks. Start with [ and end with ]."
        )

        system = "You are a relevance scoring assistant. Output only valid JSON."
        messages = [{"role": "user", "content": prompt}]

        def _fallback() -> list[tuple[DocumentChunk, float]]:
            """Return harmonic-rank scores when Haiku output can't be parsed."""
            return [(chunk, 1.0 / rank) for rank, chunk in enumerate(chunks, 1)]

        try:
            response_text, usage = self._api_client.complete(
                system=system, messages=messages
            )
            logger.info(
                "[RERANK_SCORES] input=%d output=%d",
                usage.get("input_tokens", 0),
                usage.get("output_tokens", 0),
            )

            text = response_text.strip()
            if not text.startswith("["):
                start = text.find("[")
                text = text[start:] if start != -1 else "[]"

            scored_items: list[dict] = json.loads(text)

            score_map: dict[int, float] = {}
            for item in scored_items:
                zero = int(item["index"]) - 1
                score_map[zero] = float(item["score"])

            # Build (chunk, score) for candidates; default 0.0 if Haiku omitted one
            results: list[tuple[DocumentChunk, float]] = []
            for i, chunk in enumerate(candidates):
                results.append((chunk, score_map.get(i, 0.0)))

            # Chunks beyond the 10-candidate cap get harmonic fallback scores
            for rank, chunk in enumerate(chunks[10:], start=len(candidates) + 1):
                results.append((chunk, 1.0 / rank))

            results.sort(key=lambda pair: pair[1], reverse=True)

            print(f"[RERANK_SCORES] {len(chunks)} chunks scored by Haiku")
            return results

        except Exception as exc:
            logger.warning(
                "[RERANK_SCORES] parse failure (%s) — returning fallback scores", exc
            )
            return _fallback()
