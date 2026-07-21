"""
tests/test_hybrid_search.py

Unit tests for week7-rag/hybrid_search.py.

RAGDocumentStore is mocked throughout — no ChromaDB, no embedding model.
BM25Index is exercised with real rank_bm25 (pure Python, no I/O).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week7-rag"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory"))

import pytest
from unittest.mock import MagicMock

from document_store import DocumentChunk
from hybrid_search import BM25Index, HybridSearcher


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_chunk(
    chunk_id: str,
    content: str,
    document_name: str = "doc.txt",
    document_id: str = "doc_0001",
) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        document_id=document_id,
        document_name=document_name,
        content=content,
        chunk_index=0,
        start_char=0,
        end_char=len(content),
    )


def _mock_store(
    vector_chunks: list[DocumentChunk] | None = None,
) -> MagicMock:
    """
    Return a MagicMock that satisfies the HybridSearcher constructor
    (empty _collection.get) and, optionally, pre-sets store.search return value.
    """
    store = MagicMock()
    # _rebuild_bm25_index() calls _collection.get(include=[...])
    store._collection.get.return_value = {
        "ids": [],
        "metadatas": [],
        "documents": [],
    }
    if vector_chunks is not None:
        distances = [float(i) * 0.1 for i in range(len(vector_chunks))]
        store.search.return_value = (vector_chunks, distances)
    return store


# ---------------------------------------------------------------------------
# BM25Index
# ---------------------------------------------------------------------------

class TestBM25Index:

    def test_search_returns_empty_when_index_is_empty(self):
        idx = BM25Index()
        assert idx.search("python") == []

    def test_add_chunks_makes_index_searchable(self):
        idx = BM25Index()
        chunk = _make_chunk("c1", "python testing pytest framework")
        idx.add_chunks([chunk])
        results = idx.search("python", k=1)
        assert len(results) == 1
        assert results[0][0].chunk_id == "c1"

    def test_search_returns_chunk_score_tuples(self):
        idx = BM25Index()
        idx.add_chunks([_make_chunk("c1", "retrieval augmented generation")])
        results = idx.search("retrieval", k=1)
        chunk, score = results[0]
        assert isinstance(chunk, DocumentChunk)
        assert isinstance(score, float)

    def test_search_returns_chunks_sorted_by_score_descending(self):
        idx = BM25Index()
        # c1 matches query many times; c2 is unrelated
        c1 = _make_chunk("c1", "python python python pytest unittest testing python")
        c2 = _make_chunk("c2", "recipe for chocolate cake with butter and eggs")
        idx.add_chunks([c1, c2])
        results = idx.search("python", k=2)
        scores = [score for _, score in results]
        # scores must be non-increasing
        assert scores[0] >= scores[1]
        assert results[0][0].chunk_id == "c1"

    def test_search_returns_at_most_k_results(self):
        idx = BM25Index()
        chunks = [_make_chunk(f"c{i}", f"word common shared token {i}") for i in range(6)]
        idx.add_chunks(chunks)
        results = idx.search("common", k=3)
        assert len(results) <= 3

    def test_add_chunks_called_twice_accumulates(self):
        idx = BM25Index()
        idx.add_chunks([_make_chunk("c1", "first document about cats")])
        idx.add_chunks([_make_chunk("c2", "second document about dogs")])
        # Both chunks should be searchable
        cat_results = idx.search("cats", k=2)
        dog_results = idx.search("dogs", k=2)
        assert any(r[0].chunk_id == "c1" for r in cat_results)
        assert any(r[0].chunk_id == "c2" for r in dog_results)

    def test_clear_resets_index_to_empty(self):
        idx = BM25Index()
        idx.add_chunks([_make_chunk("c1", "python testing framework")])
        idx.clear()
        assert idx.search("python") == []


# ---------------------------------------------------------------------------
# HybridSearcher._rrf_fusion
# ---------------------------------------------------------------------------

class TestRRFFusion:
    """
    Test _rrf_fusion directly with pre-built lists, bypassing retrieval.
    HybridSearcher is constructed with an empty mock store.
    """

    @pytest.fixture
    def searcher(self):
        return HybridSearcher(_mock_store(), rrf_k=60)

    def test_rrf_fusion_combines_two_lists(self, searcher):
        c1 = _make_chunk("c1", "alpha")
        c2 = _make_chunk("c2", "beta")
        fused = searcher._rrf_fusion([c1], [(c2, 1.0)])
        ids = {c.chunk_id for c in fused}
        assert ids == {"c1", "c2"}

    def test_chunk_in_both_lists_scores_higher_than_chunk_in_one_list(self, searcher):
        shared = _make_chunk("shared", "appears in both retrieval results")
        only_vector = _make_chunk("vec_only", "only in vector results")
        only_bm25 = _make_chunk("bm25_only", "only in bm25 results")

        # shared is rank-0 in both lists; the others appear in only one
        vector_results = [shared, only_vector]
        bm25_results = [(shared, 1.0), (only_bm25, 0.5)]

        fused = searcher._rrf_fusion(vector_results, bm25_results)

        # shared must appear first (highest combined RRF score)
        assert fused[0].chunk_id == "shared"

    def test_deduplication_same_chunk_appears_only_once(self, searcher):
        c = _make_chunk("dup", "duplicate content in both retrieval lists")
        fused = searcher._rrf_fusion([c], [(c, 1.5)])
        dup_count = sum(1 for chunk in fused if chunk.chunk_id == "dup")
        assert dup_count == 1

    def test_empty_bm25_list_returns_vector_chunks(self, searcher):
        c1 = _make_chunk("c1", "only from vector")
        fused = searcher._rrf_fusion([c1], [])
        assert len(fused) == 1
        assert fused[0].chunk_id == "c1"

    def test_empty_vector_list_returns_bm25_chunks(self, searcher):
        c1 = _make_chunk("c1", "only from bm25")
        fused = searcher._rrf_fusion([], [(c1, 2.0)])
        assert len(fused) == 1
        assert fused[0].chunk_id == "c1"

    def test_rrf_result_is_sorted_by_score_descending(self, searcher):
        # c1 rank-0 in both lists → highest RRF; c3 rank-1 in one list only → lowest
        c1 = _make_chunk("c1", "top")
        c2 = _make_chunk("c2", "mid")
        c3 = _make_chunk("c3", "low")
        fused = searcher._rrf_fusion([c1, c2], [(c1, 1.0), (c3, 0.5)])
        # c1 must come first (double-counted), c2/c3 order is less strict
        assert fused[0].chunk_id == "c1"


# ---------------------------------------------------------------------------
# HybridSearcher.search
# ---------------------------------------------------------------------------

class TestHybridSearcherSearch:

    def test_search_returns_at_most_k_results(self):
        chunks = [_make_chunk(f"c{i}", f"content about topic {i}") for i in range(8)]
        store = _mock_store(vector_chunks=chunks)
        searcher = HybridSearcher(store)
        # Pre-load BM25 so the BM25 leg is not empty
        searcher.bm25_index.add_chunks(chunks)
        results = searcher.search("topic", k=3)
        assert len(results) <= 3

    def test_search_deduplicates_chunks_from_both_retrievers(self):
        # All chunks appear in both vector results (mock) and BM25 index
        chunks = [
            _make_chunk("c1", "retrieval augmented generation rag"),
            _make_chunk("c2", "vector search embedding similarity"),
        ]
        store = _mock_store(vector_chunks=chunks)
        searcher = HybridSearcher(store)
        searcher.bm25_index.add_chunks(chunks)

        results = searcher.search("retrieval", k=10)

        # Each chunk_id must appear at most once
        ids = [c.chunk_id for c in results]
        assert len(ids) == len(set(ids))

    def test_search_returns_list_of_document_chunks(self):
        chunks = [_make_chunk("c1", "some content")]
        store = _mock_store(vector_chunks=chunks)
        searcher = HybridSearcher(store)
        searcher.bm25_index.add_chunks(chunks)
        results = searcher.search("some", k=5)
        assert isinstance(results, list)
        assert all(isinstance(c, DocumentChunk) for c in results)

    def test_search_empty_store_returns_empty_list(self):
        store = _mock_store(vector_chunks=[])
        store.search.return_value = ([], [])
        searcher = HybridSearcher(store)
        # BM25 index is also empty (no add_chunks called)
        results = searcher.search("anything", k=5)
        assert results == []
