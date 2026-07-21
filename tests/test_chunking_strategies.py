"""
tests/test_chunking_strategies.py

Unit tests for week7-rag/chunking_strategies.py.

The embedding model is mocked throughout — no network calls, no model loading.
chunk_semantic is not tested: its correctness depends on real embedding
similarity signals (a mocked embedder would trigger splits randomly).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week7-rag"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory"))

import numpy as np
import pytest
from unittest.mock import MagicMock, patch

from chunking_strategies import (
    chunk_fixed_size,
    chunk_by_sentence,
    chunk_by_paragraph,
    chunk_recursive,
    ChunkingEvaluator,
)
from document_store import DocumentChunk


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Patch target: RAGDocumentStore (used inside chunk_recursive) loads the
# embedding model via document_store.get_embedding_model.
_PATCH_DOC_STORE = "document_store.get_embedding_model"


def _mock_embedder(dim: int = 8) -> MagicMock:
    """Deterministic hash-based embedder that returns numpy float32 arrays."""
    model = MagicMock()
    cache: dict[str, np.ndarray] = {}

    def encode(text, show_progress_bar=False):
        if text not in cache:
            rng = np.random.default_rng(hash(text) % (2**32))
            cache[text] = rng.random(dim).astype(np.float32)
        return cache[text]

    model.encode.side_effect = encode
    return model


def _assert_chunk_fields(chunk: DocumentChunk) -> None:
    """Assert all required DocumentChunk fields are valid."""
    assert isinstance(chunk.chunk_id, str) and chunk.chunk_id
    assert isinstance(chunk.document_id, str) and chunk.document_id
    assert isinstance(chunk.document_name, str) and chunk.document_name
    assert isinstance(chunk.content, str) and chunk.content.strip()
    assert isinstance(chunk.chunk_index, int)
    assert isinstance(chunk.start_char, int) and chunk.start_char >= 0
    assert isinstance(chunk.end_char, int) and chunk.end_char > chunk.start_char


# ---------------------------------------------------------------------------
# chunk_fixed_size
# ---------------------------------------------------------------------------

class TestChunkFixedSize:

    TEXT = "x" * 1000  # 1000 chars, no word/sentence ambiguity

    def test_returns_list_of_document_chunks(self):
        chunks = chunk_fixed_size(self.TEXT, "doc", chunk_size=100, chunk_overlap=20)
        assert isinstance(chunks, list)
        assert all(isinstance(c, DocumentChunk) for c in chunks)

    def test_all_chunks_except_last_are_full_chunk_size(self):
        chunks = chunk_fixed_size(self.TEXT, "doc", chunk_size=100, chunk_overlap=20)
        assert len(chunks) > 1
        for c in chunks[:-1]:
            assert len(c.content) == 100

    def test_last_chunk_does_not_exceed_chunk_size(self):
        chunks = chunk_fixed_size(self.TEXT, "doc", chunk_size=100, chunk_overlap=20)
        assert len(chunks[-1].content) <= 100

    def test_overlap_second_chunk_starts_overlap_before_end_of_first(self):
        chunk_size, overlap = 100, 20
        chunks = chunk_fixed_size(self.TEXT, "doc", chunk_size=chunk_size, chunk_overlap=overlap)
        assert len(chunks) >= 2
        # second chunk starts (chunk_size - overlap) chars into the text
        assert chunks[1].start_char == chunks[0].end_char - overlap

    def test_correct_fields_on_all_chunks(self):
        chunks = chunk_fixed_size(self.TEXT, "doc", chunk_size=100, chunk_overlap=20)
        for c in chunks:
            _assert_chunk_fields(c)

    def test_empty_string_returns_empty_list(self):
        assert chunk_fixed_size("", "doc") == []

    def test_whitespace_only_returns_empty_list(self):
        assert chunk_fixed_size("   \n  ", "doc") == []

    def test_text_shorter_than_chunk_size_returns_one_chunk(self):
        chunks = chunk_fixed_size("hello world", "doc", chunk_size=512)
        assert len(chunks) == 1
        assert chunks[0].content == "hello world"


# ---------------------------------------------------------------------------
# chunk_by_sentence
# ---------------------------------------------------------------------------

class TestChunkBySentence:

    # Each sentence is ~35-44 chars; chunk_size=80 forces each chunk to hold
    # at most one or two sentences, making splits observable.
    SENTENCES = [
        "The quick brown fox jumps over the lazy dog.",
        "Pack my box with five dozen liquor jugs.",
        "How vexingly quick daft zebras jump.",
        "The five boxing wizards jump quickly.",
        "Sphinx of black quartz, judge my vow.",
    ]
    TEXT = " ".join(SENTENCES)

    def test_returns_list_of_document_chunks(self):
        chunks = chunk_by_sentence(self.TEXT, "doc", chunk_size=80, chunk_overlap=0)
        assert isinstance(chunks, list)
        assert all(isinstance(c, DocumentChunk) for c in chunks)

    def test_does_not_split_mid_sentence(self):
        chunks = chunk_by_sentence(self.TEXT, "doc", chunk_size=80, chunk_overlap=0)
        # Every sentence must appear intact in at least one chunk.
        for sentence in self.SENTENCES:
            core = sentence.rstrip(".?!")  # check the body, ignore trailing punct
            assert any(core in c.content for c in chunks), (
                f"Sentence split across chunks: {sentence!r}"
            )

    def test_correct_fields_on_all_chunks(self):
        chunks = chunk_by_sentence(self.TEXT, "doc", chunk_size=80, chunk_overlap=0)
        for c in chunks:
            _assert_chunk_fields(c)

    def test_empty_string_returns_empty_list(self):
        assert chunk_by_sentence("", "doc") == []

    def test_whitespace_only_returns_empty_list(self):
        assert chunk_by_sentence("   ", "doc") == []

    def test_text_shorter_than_chunk_size_returns_one_chunk(self):
        chunks = chunk_by_sentence("Just one sentence.", "doc", chunk_size=512)
        assert len(chunks) == 1


# ---------------------------------------------------------------------------
# chunk_by_paragraph
# ---------------------------------------------------------------------------

class TestChunkByParagraph:

    PARA_A = "First paragraph with enough text to be a meaningful unit."
    PARA_B = "Second paragraph is clearly different. It has two sentences."
    PARA_C = "Third paragraph stands completely on its own."
    TEXT = f"{PARA_A}\n\n{PARA_B}\n\n{PARA_C}"

    def test_returns_list_of_document_chunks(self):
        chunks = chunk_by_paragraph(self.TEXT, "doc", chunk_size=200, chunk_overlap=0)
        assert isinstance(chunks, list)
        assert all(isinstance(c, DocumentChunk) for c in chunks)

    def test_splits_on_double_newline(self):
        # Each paragraph's text must appear intact in at least one chunk.
        chunks = chunk_by_paragraph(self.TEXT, "doc", chunk_size=200, chunk_overlap=0)
        for para in [self.PARA_A, self.PARA_B, self.PARA_C]:
            assert any(para in c.content for c in chunks), (
                f"Paragraph not found intact: {para!r}"
            )

    def test_three_short_paragraphs_produce_three_chunks(self):
        # All paragraphs fit within chunk_size=512 — one chunk per paragraph.
        chunks = chunk_by_paragraph(self.TEXT, "doc", chunk_size=512, chunk_overlap=0)
        assert len(chunks) == 3

    def test_correct_fields_on_all_chunks(self):
        chunks = chunk_by_paragraph(self.TEXT, "doc", chunk_size=200, chunk_overlap=0)
        for c in chunks:
            _assert_chunk_fields(c)

    def test_empty_string_returns_empty_list(self):
        assert chunk_by_paragraph("", "doc") == []

    def test_whitespace_only_returns_empty_list(self):
        assert chunk_by_paragraph("   \n\n  ", "doc") == []

    def test_text_without_double_newline_returns_one_chunk(self):
        short = "A single paragraph with no double newline anywhere."
        chunks = chunk_by_paragraph(short, "doc", chunk_size=512)
        assert len(chunks) == 1


# ---------------------------------------------------------------------------
# chunk_recursive
# ---------------------------------------------------------------------------

class TestChunkRecursive:

    # ~480 chars — enough to force splits at chunk_size=100
    TEXT = ("Alpha beta gamma delta epsilon. " * 15).strip()

    @pytest.fixture(autouse=True)
    def patch_doc_store_embedder(self):
        with patch(_PATCH_DOC_STORE, return_value=_mock_embedder()):
            yield

    def test_returns_list_of_document_chunks(self):
        chunks = chunk_recursive(self.TEXT, "doc", chunk_size=100, chunk_overlap=10)
        assert isinstance(chunks, list)
        assert all(isinstance(c, DocumentChunk) for c in chunks)

    def test_chunks_do_not_exceed_chunk_size_plus_overlap(self):
        # _chunk_text splits first then prepends chunk_overlap chars from the
        # preceding chunk.  Content length is therefore bounded by
        # chunk_size + chunk_overlap (single-word edge cases aside).
        chunk_size, overlap = 100, 10
        chunks = chunk_recursive(self.TEXT, "doc", chunk_size=chunk_size, chunk_overlap=overlap)
        for c in chunks:
            assert len(c.content) <= chunk_size + overlap, (
                f"Chunk too long ({len(c.content)}): {c.content[:50]!r}"
            )

    def test_produces_multiple_chunks_for_long_text(self):
        chunks = chunk_recursive(self.TEXT, "doc", chunk_size=100, chunk_overlap=10)
        assert len(chunks) > 1

    def test_correct_fields_on_all_chunks(self):
        chunks = chunk_recursive(self.TEXT, "doc", chunk_size=100, chunk_overlap=10)
        for c in chunks:
            _assert_chunk_fields(c)

    def test_empty_string_returns_empty_list(self):
        assert chunk_recursive("", "doc") == []

    def test_whitespace_only_returns_empty_list(self):
        assert chunk_recursive("   ", "doc") == []

    def test_text_shorter_than_chunk_size_returns_one_chunk(self):
        chunks = chunk_recursive("Short text.", "doc", chunk_size=512)
        assert len(chunks) == 1


# ---------------------------------------------------------------------------
# ChunkingEvaluator
# ---------------------------------------------------------------------------

class TestChunkingEvaluator:
    """
    Uses a single-chunk document (chunk_size=1000 > doc length) so the one
    chunk is always retrieved regardless of embedding similarity — removing
    any randomness from the mocked embedder.
    """

    DOC = "Retrieval augmented generation reduces hallucination in language models."

    # "retrieval" is in DOC → always a hit
    HIT_CASES = [
        {"question": "What is RAG?", "expected_chunk_contains": "retrieval"}
    ]
    # "quantum" is not in DOC → always a miss
    MISS_CASES = [
        {"question": "What is quantum computing?", "expected_chunk_contains": "quantum"}
    ]
    # One hit, one miss
    MIXED_CASES = HIT_CASES + MISS_CASES

    @pytest.fixture(autouse=True)
    def patch_doc_store_embedder(self):
        # chunk_recursive internally creates a RAGDocumentStore
        with patch(_PATCH_DOC_STORE, return_value=_mock_embedder()):
            yield

    @pytest.fixture
    def evaluator(self):
        return ChunkingEvaluator(
            strategies={"recursive": chunk_recursive},
            embedding_model=_mock_embedder(),
        )

    # -- score bounds --------------------------------------------------------

    def test_score_is_1_when_all_hit(self, evaluator):
        results = evaluator.evaluate_retrieval(
            self.DOC, "test_doc", self.HIT_CASES, chunk_size=1000, k=1
        )
        assert results["recursive"]["retrieval_score"] == 1.0

    def test_score_is_0_when_all_miss(self, evaluator):
        results = evaluator.evaluate_retrieval(
            self.DOC, "test_doc", self.MISS_CASES, chunk_size=1000, k=1
        )
        assert results["recursive"]["retrieval_score"] == 0.0

    def test_score_between_0_and_1_for_mixed_cases(self, evaluator):
        results = evaluator.evaluate_retrieval(
            self.DOC, "test_doc", self.MIXED_CASES, chunk_size=1000, k=1
        )
        score = results["recursive"]["retrieval_score"]
        assert 0.0 <= score <= 1.0

    def test_score_is_0_point_5_for_one_hit_one_miss(self, evaluator):
        results = evaluator.evaluate_retrieval(
            self.DOC, "test_doc", self.MIXED_CASES, chunk_size=1000, k=1
        )
        assert results["recursive"]["retrieval_score"] == pytest.approx(0.5)

    # -- miss_details --------------------------------------------------------

    def test_miss_details_contains_missed_question(self, evaluator):
        results = evaluator.evaluate_retrieval(
            self.DOC, "test_doc", self.MISS_CASES, chunk_size=1000, k=1
        )
        miss_details = results["recursive"]["miss_details"]
        assert len(miss_details) == 1
        assert miss_details[0]["question"] == self.MISS_CASES[0]["question"]

    def test_miss_details_includes_best_chunk_key(self, evaluator):
        results = evaluator.evaluate_retrieval(
            self.DOC, "test_doc", self.MISS_CASES, chunk_size=1000, k=1
        )
        assert "best_chunk" in results["recursive"]["miss_details"][0]

    def test_miss_details_empty_on_perfect_score(self, evaluator):
        results = evaluator.evaluate_retrieval(
            self.DOC, "test_doc", self.HIT_CASES, chunk_size=1000, k=1
        )
        assert results["recursive"]["miss_details"] == []

    # -- result structure ----------------------------------------------------

    def test_result_contains_all_expected_keys(self, evaluator):
        results = evaluator.evaluate_retrieval(
            self.DOC, "test_doc", self.HIT_CASES, chunk_size=1000, k=1
        )
        r = results["recursive"]
        for key in (
            "chunk_count", "avg_chunk_size", "retrieval_score",
            "hits", "misses", "miss_details", "eval_time_seconds",
        ):
            assert key in r, f"Missing result key: {key!r}"

    def test_hits_plus_misses_equals_total_cases(self, evaluator):
        results = evaluator.evaluate_retrieval(
            self.DOC, "test_doc", self.MIXED_CASES, chunk_size=1000, k=1
        )
        r = results["recursive"]
        assert r["hits"] + r["misses"] == len(self.MIXED_CASES)

    # -- edge case: empty document -------------------------------------------

    def test_empty_document_returns_zero_score(self, evaluator):
        results = evaluator.evaluate_retrieval(
            "", "empty_doc", self.HIT_CASES, chunk_size=512, k=3
        )
        r = results["recursive"]
        assert r["retrieval_score"] == 0.0
        assert r["chunk_count"] == 0
