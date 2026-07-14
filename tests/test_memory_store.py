"""
tests/test_memory_store.py

Unit tests for week6-memory/memory_store.py.

SentenceTransformer is mocked throughout — no network calls, no downloads.
Each unique text gets a deterministic vector derived from hash(text), so
the same text always encodes to the same vector across both store instances
in the persistence test.
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory"))

import numpy as np
import pytest
from unittest.mock import MagicMock, patch

from memory_store import MemoryStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mock_embedder(dim: int = 8) -> MagicMock:
    embedder = MagicMock()
    cache: dict[str, np.ndarray] = {}

    def encode(text: str) -> np.ndarray:
        if text not in cache:
            rng = np.random.default_rng(hash(text) % (2**32))
            cache[text] = rng.random(dim).astype(np.float32)
        return cache[text]

    embedder.encode.side_effect = encode
    return embedder


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def store(tmp_path):
    with patch("memory_store.SentenceTransformer", return_value=_mock_embedder()):
        yield MemoryStore(
            collection_name="test",
            persist_directory=str(tmp_path / "chroma"),
        )


# ---------------------------------------------------------------------------
# save()
# ---------------------------------------------------------------------------

def test_save_returns_string_id(store):
    mem_id = store.save("hello world")
    assert isinstance(mem_id, str) and len(mem_id) > 0


def test_save_with_explicit_id(store):
    mem_id = store.save("hello world", memory_id="custom-id-123")
    assert mem_id == "custom-id-123"


# ---------------------------------------------------------------------------
# search()
# ---------------------------------------------------------------------------

def test_search_results_sorted_by_distance(store):
    store.save("the cat sat on the mat")
    store.save("machine learning is fascinating")
    store.save("the weather is sunny today")
    results = store.search("cat on a mat", k=3)
    distances = [r["distance"] for r in results]
    assert distances == sorted(distances)


def test_search_empty_collection_returns_empty_list(tmp_path):
    with patch("memory_store.SentenceTransformer", return_value=_mock_embedder()):
        empty = MemoryStore(
            collection_name="empty",
            persist_directory=str(tmp_path / "empty"),
        )
    results = empty.search("anything")
    assert results == []


def test_search_k_limits_results(store):
    for i in range(5):
        store.save(f"memory number {i}")
    results = store.search("memory", k=2)
    assert len(results) == 2


# ---------------------------------------------------------------------------
# delete()
# ---------------------------------------------------------------------------

def test_delete_removes_specific_memory(store):
    mem_id = store.save("to be deleted")
    store.save("to be kept")
    store.delete(mem_id)
    ids = [r["id"] for r in store.search("to be deleted", k=5)]
    assert mem_id not in ids


def test_delete_nonexistent_id_does_not_crash(store):
    store.delete("nonexistent-id-xyz")  # must not raise


# ---------------------------------------------------------------------------
# clear() + count()
# ---------------------------------------------------------------------------

def test_clear_removes_all_memories(store):
    store.save("one")
    store.save("two")
    store.clear()
    assert store.count() == 0


def test_count_returns_correct_number(store):
    assert store.count() == 0
    store.save("a")
    store.save("b")
    store.save("c")
    assert store.count() == 3


# ---------------------------------------------------------------------------
# format_for_prompt()
# ---------------------------------------------------------------------------

def test_format_for_prompt_empty_results(store):
    assert store.format_for_prompt([]) == ""


def test_format_for_prompt_includes_similarity(store):
    results = [{"id": "abc", "text": "test memory", "metadata": {}, "distance": 0.2}]
    assert "similarity:" in store.format_for_prompt(results)


def test_format_for_prompt_respects_max_chars(store):
    results = [
        {"id": str(i), "text": "x" * 200, "metadata": {}, "distance": 0.1 * i}
        for i in range(5)
    ]
    assert len(store.format_for_prompt(results, max_chars=100)) <= 100


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def test_persistence_across_instances(tmp_path):
    chroma_dir = str(tmp_path / "chroma")
    # Same embedder instance — same text always encodes to the same vector
    embedder = _mock_embedder()

    with patch("memory_store.SentenceTransformer", return_value=embedder):
        store1 = MemoryStore(collection_name="persist_test", persist_directory=chroma_dir)
        mem_id = store1.save("the quick brown fox")

    with patch("memory_store.SentenceTransformer", return_value=embedder):
        store2 = MemoryStore(collection_name="persist_test", persist_directory=chroma_dir)
        results = store2.search("quick brown fox", k=1)

    assert len(results) == 1
    assert results[0]["id"] == mem_id
    assert results[0]["text"] == "the quick brown fox"
