"""
tests/test_reranker.py

Unit tests for week7-rag/reranker.py.

APIClient is mocked throughout — no API calls, no model loading.
All tests operate on pre-built DocumentChunk fixtures.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week7-rag"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory"))

import json
import pytest
from unittest.mock import MagicMock, patch

from document_store import DocumentChunk
from reranker import Reranker


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_chunk(
    chunk_id: str,
    content: str,
    document_name: str = "doc.txt",
) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        document_id="doc_0001",
        document_name=document_name,
        content=content,
        chunk_index=0,
        start_char=0,
        end_char=len(content),
    )


_USAGE = {"input_tokens": 100, "output_tokens": 20}


@pytest.fixture
def mock_api_client():
    """Patch reranker.APIClient and yield the mock instance."""
    with patch("reranker.APIClient") as MockAPIClient:
        client = MagicMock()
        MockAPIClient.return_value = client
        yield client


@pytest.fixture
def reranker(mock_api_client):
    """Reranker instance with a mocked APIClient."""
    return Reranker(model="claude-haiku-4-5-20251001")


def _chunks(n: int) -> list[DocumentChunk]:
    """Return n distinct DocumentChunk objects."""
    return [_make_chunk(f"c{i}", f"content about topic number {i}") for i in range(1, n + 1)]


# ---------------------------------------------------------------------------
# Reranker.rerank
# ---------------------------------------------------------------------------

class TestRerank:

    def test_returns_top_k_chunks(self, reranker, mock_api_client):
        chunks = _chunks(6)
        # Haiku returns indices in reverse order: [6, 5, 4, 3, 2, 1]
        mock_api_client.complete.return_value = ("[6, 5, 4, 3, 2, 1]", _USAGE)
        result = reranker.rerank("test query", chunks, top_k=3)
        assert len(result) == 3

    def test_returns_original_order_when_chunks_lte_top_k(self, reranker, mock_api_client):
        chunks = _chunks(3)
        result = reranker.rerank("test query", chunks, top_k=5)
        # Should short-circuit — no API call
        mock_api_client.complete.assert_not_called()
        assert result == chunks

    def test_reorders_chunks_according_to_haiku_ranking(self, reranker, mock_api_client):
        # 5 chunks, top_k=4 → len(chunks) > top_k, so API is called
        chunks = _chunks(5)
        # Haiku says most relevant is index 3 (c3), then 1 (c1)
        mock_api_client.complete.return_value = ("[3, 1, 4, 2, 5]", _USAGE)
        result = reranker.rerank("test query", chunks, top_k=4)
        assert result[0].chunk_id == "c3"
        assert result[1].chunk_id == "c1"

    def test_returns_original_order_on_json_parse_failure(self, reranker, mock_api_client):
        chunks = _chunks(6)
        mock_api_client.complete.return_value = ("not valid json at all", _USAGE)
        result = reranker.rerank("test query", chunks, top_k=3)
        # Fallback: return chunks[:top_k] in original order
        assert len(result) == 3
        assert result[0].chunk_id == "c1"
        assert result[1].chunk_id == "c2"
        assert result[2].chunk_id == "c3"

    def test_returns_original_order_on_empty_json_array(self, reranker, mock_api_client):
        chunks = _chunks(6)
        mock_api_client.complete.return_value = ("[]", _USAGE)
        result = reranker.rerank("test query", chunks, top_k=3)
        # Empty ranking → candidates in original order, then sliced
        assert len(result) == 3

    def test_handles_haiku_preamble_before_json_array(self, reranker, mock_api_client):
        chunks = _chunks(4)
        # Haiku occasionally adds text before the array despite instructions
        mock_api_client.complete.return_value = ("Here is the ranking: [2, 1, 4, 3]", _USAGE)
        result = reranker.rerank("test query", chunks, top_k=2)
        assert len(result) == 2
        assert result[0].chunk_id == "c2"
        assert result[1].chunk_id == "c1"

    def test_ignores_out_of_range_indices(self, reranker, mock_api_client):
        chunks = _chunks(3)
        # Index 99 is out of range for 3 chunks; valid indices: 1, 2, 3
        mock_api_client.complete.return_value = ("[99, 2, 1, 3]", _USAGE)
        result = reranker.rerank("test query", chunks, top_k=3)
        chunk_ids = [c.chunk_id for c in result]
        assert "c2" in chunk_ids
        assert "c1" in chunk_ids
        # Out-of-range index 99 must not cause a crash or a None entry
        assert all(c is not None for c in result)

    def test_no_duplicate_chunks_in_result(self, reranker, mock_api_client):
        chunks = _chunks(4)
        # Haiku returns a duplicate index
        mock_api_client.complete.return_value = ("[2, 2, 1, 3, 4]", _USAGE)
        result = reranker.rerank("test query", chunks, top_k=4)
        ids = [c.chunk_id for c in result]
        assert len(ids) == len(set(ids))

    def test_result_contains_only_document_chunk_objects(self, reranker, mock_api_client):
        chunks = _chunks(5)
        mock_api_client.complete.return_value = ("[1, 2, 3, 4, 5]", _USAGE)
        result = reranker.rerank("test query", chunks, top_k=3)
        assert all(isinstance(c, DocumentChunk) for c in result)


# ---------------------------------------------------------------------------
# Reranker.rerank_with_scores
# ---------------------------------------------------------------------------

class TestRerankWithScores:

    def _scored_response(self, scores: list[tuple[int, float]]) -> str:
        """Build the JSON string Haiku is expected to return."""
        items = [
            {"index": idx, "score": score, "reason": "test"}
            for idx, score in scores
        ]
        return json.dumps(items)

    def test_returns_list_of_chunk_score_tuples(self, reranker, mock_api_client):
        chunks = _chunks(3)
        mock_api_client.complete.return_value = (
            self._scored_response([(1, 0.9), (2, 0.5), (3, 0.2)]),
            _USAGE,
        )
        result = reranker.rerank_with_scores("query", chunks)
        assert isinstance(result, list)
        chunk, score = result[0]
        assert isinstance(chunk, DocumentChunk)
        assert isinstance(score, float)

    def test_sorted_by_score_descending(self, reranker, mock_api_client):
        chunks = _chunks(4)
        mock_api_client.complete.return_value = (
            self._scored_response([(1, 0.3), (2, 0.95), (3, 0.7), (4, 0.1)]),
            _USAGE,
        )
        result = reranker.rerank_with_scores("query", chunks)
        scores = [score for _, score in result]
        assert scores == sorted(scores, reverse=True)

    def test_highest_scoring_chunk_is_first(self, reranker, mock_api_client):
        chunks = _chunks(3)
        # chunk c2 (index 2) gets the highest score
        mock_api_client.complete.return_value = (
            self._scored_response([(1, 0.4), (2, 0.95), (3, 0.6)]),
            _USAGE,
        )
        result = reranker.rerank_with_scores("query", chunks)
        assert result[0][0].chunk_id == "c2"

    def test_fallback_on_json_parse_failure_returns_all_chunks(
        self, reranker, mock_api_client
    ):
        chunks = _chunks(4)
        # "[broken" starts with "[" so preprocessor keeps it; json.loads raises
        mock_api_client.complete.return_value = ("[broken json}", _USAGE)
        result = reranker.rerank_with_scores("query", chunks)
        # Must return all chunks (harmonic fallback, not an empty list)
        assert len(result) == len(chunks)

    def test_fallback_scores_are_positive(self, reranker, mock_api_client):
        chunks = _chunks(3)
        # "[invalid" starts with "[" so the preprocessor keeps it, but
        # json.loads raises → real _fallback() path with 1/rank scores
        mock_api_client.complete.return_value = ("[invalid json", _USAGE)
        result = reranker.rerank_with_scores("query", chunks)
        assert all(score > 0.0 for _, score in result)

    def test_fallback_scores_decrease_with_rank(self, reranker, mock_api_client):
        chunks = _chunks(4)
        # "[broken" triggers real json.loads failure → _fallback() with 1/rank scores
        mock_api_client.complete.return_value = ("[broken json}", _USAGE)
        result = reranker.rerank_with_scores("query", chunks)
        scores = [score for _, score in result]
        # Harmonic fallback: 1/rank — higher original rank → lower score
        assert scores == sorted(scores, reverse=True)

    def test_handles_haiku_preamble_before_json(self, reranker, mock_api_client):
        chunks = _chunks(2)
        raw = "Sure! Here are the scores: " + self._scored_response(
            [(1, 0.8), (2, 0.3)]
        )
        mock_api_client.complete.return_value = (raw, _USAGE)
        result = reranker.rerank_with_scores("query", chunks)
        assert len(result) == 2
        assert result[0][1] == pytest.approx(0.8)

    def test_missing_index_in_response_defaults_to_zero(self, reranker, mock_api_client):
        chunks = _chunks(3)
        # Haiku only scores chunks 1 and 3; chunk 2 (c2) is omitted
        mock_api_client.complete.return_value = (
            self._scored_response([(1, 0.9), (3, 0.6)]),
            _USAGE,
        )
        result = reranker.rerank_with_scores("query", chunks)
        # All 3 chunks should still appear
        assert len(result) == 3
        # The omitted chunk (c2) should have score 0.0 and sort last
        scores_by_id = {c.chunk_id: s for c, s in result}
        assert scores_by_id["c2"] == pytest.approx(0.0)
