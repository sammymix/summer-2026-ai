"""
tests/test_fact_store.py

Unit tests for week6-memory/fact_store.py.

SentenceTransformer is mocked throughout — no network calls, no downloads.
Each unique text gets a deterministic vector derived from hash(text).
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory"))

import uuid
import numpy as np
import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from fact_store import Fact, FactStore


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


def _make_fact(
    entity: str = "samuel",
    attribute: str = "language",
    value: str = "Python",
    confidence: str = "high",
    source: str = "test",
) -> Fact:
    return Fact(
        fact_id=str(uuid.uuid4()),
        entity=entity,
        attribute=attribute,
        value=value,
        confidence=confidence,
        source=source,
        timestamp=datetime.now(tz=timezone.utc).isoformat(),
        raw_context="test context",
    )


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def store(tmp_path):
    with patch("fact_store.get_embedding_model", return_value=_mock_embedder()):
        yield FactStore(persist_directory=str(tmp_path / "facts"))


# ---------------------------------------------------------------------------
# save_fact()
# ---------------------------------------------------------------------------

def test_save_fact_returns_fact_id(store):
    fact = _make_fact()
    returned_id = store.save_fact(fact)
    assert returned_id == fact.fact_id


def test_save_fact_id_is_nonempty_string(store):
    fact = _make_fact()
    returned_id = store.save_fact(fact)
    assert isinstance(returned_id, str) and len(returned_id) > 0


def test_save_fact_supersedes_old_fact_with_same_entity_attribute(store):
    fact1 = _make_fact(entity="samuel", attribute="language", value="Python")
    fact2 = _make_fact(entity="samuel", attribute="language", value="Go")

    store.save_fact(fact1)
    store.save_fact(fact2)

    results = store.search_by_entity_attribute("samuel", "language")
    values = [f.value for f in results]
    assert "Go" in values
    assert "Python" not in values


def test_save_fact_superseded_does_not_appear_in_search_facts(store):
    fact1 = _make_fact(entity="user", attribute="framework", value="Flask")
    fact2 = _make_fact(entity="user", attribute="framework", value="FastAPI")

    store.save_fact(fact1)
    store.save_fact(fact2)

    results = store.search_facts("user framework", k=10)
    values = [f.value for f in results]
    assert "Flask" not in values
    assert "FastAPI" in values


def test_save_fact_different_attributes_not_superseded(store):
    fact1 = _make_fact(entity="samuel", attribute="language", value="Python")
    fact2 = _make_fact(entity="samuel", attribute="framework", value="FastAPI")

    store.save_fact(fact1)
    store.save_fact(fact2)

    lang_results = store.search_by_entity_attribute("samuel", "language")
    fw_results = store.search_by_entity_attribute("samuel", "framework")

    assert any(f.value == "Python" for f in lang_results)
    assert any(f.value == "FastAPI" for f in fw_results)


# ---------------------------------------------------------------------------
# search_by_entity_attribute()
# ---------------------------------------------------------------------------

def test_search_by_entity_attribute_returns_exact_match(store):
    fact = _make_fact(entity="project", attribute="framework", value="FastAPI")
    store.save_fact(fact)

    results = store.search_by_entity_attribute("project", "framework")

    assert len(results) >= 1
    exact = [f for f in results if f.entity == "project" and f.attribute == "framework"]
    assert len(exact) >= 1
    assert exact[0].value == "FastAPI"


def test_search_by_entity_attribute_unknown_entity_returns_empty(store):
    results = store.search_by_entity_attribute("ghost_entity", "ghost_attr")
    assert results == []


def test_search_by_entity_attribute_empty_store_returns_empty(tmp_path):
    with patch("fact_store.get_embedding_model", return_value=_mock_embedder()):
        empty_store = FactStore(persist_directory=str(tmp_path / "empty"))
    results = empty_store.search_by_entity_attribute("anyone", "anything")
    assert results == []


# ---------------------------------------------------------------------------
# search_facts()
# ---------------------------------------------------------------------------

def test_search_facts_returns_only_non_superseded(store):
    old = _make_fact(entity="user", attribute="goal", value="old goal")
    new = _make_fact(entity="user", attribute="goal", value="new goal")

    store.save_fact(old)
    store.save_fact(new)

    results = store.search_facts("user goal", k=10)
    values = [f.value for f in results]
    assert "old goal" not in values
    assert "new goal" in values


def test_search_facts_returns_list_of_fact_objects(store):
    store.save_fact(_make_fact())
    results = store.search_facts("language", k=5)
    assert isinstance(results, list)
    assert all(isinstance(f, Fact) for f in results)


def test_search_facts_empty_store_returns_empty(tmp_path):
    with patch("fact_store.get_embedding_model", return_value=_mock_embedder()):
        empty_store = FactStore(persist_directory=str(tmp_path / "empty"))
    assert empty_store.search_facts("anything") == []


def test_search_facts_k_limits_results(store):
    for i in range(6):
        store.save_fact(_make_fact(attribute=f"attr_{i}", value=f"val_{i}"))
    results = store.search_facts("samuel", k=3)
    assert len(results) <= 3


# ---------------------------------------------------------------------------
# get_all_facts()
# ---------------------------------------------------------------------------

def test_get_all_facts_with_entity_filter(store):
    store.save_fact(_make_fact(entity="alice", attribute="role", value="engineer"))
    store.save_fact(_make_fact(entity="bob", attribute="role", value="designer"))

    results = store.get_all_facts(entity="alice")

    assert all(f.entity == "alice" for f in results)
    assert len(results) == 1
    assert results[0].value == "engineer"


def test_get_all_facts_no_filter_returns_all(store):
    store.save_fact(_make_fact(entity="alice", attribute="role", value="engineer"))
    store.save_fact(_make_fact(entity="bob", attribute="language", value="Go"))

    results = store.get_all_facts()

    entities = {f.entity for f in results}
    assert "alice" in entities
    assert "bob" in entities


def test_get_all_facts_excludes_superseded(store):
    old = _make_fact(entity="proj", attribute="status", value="draft")
    new = _make_fact(entity="proj", attribute="status", value="live")
    store.save_fact(old)
    store.save_fact(new)

    results = store.get_all_facts(entity="proj")
    values = [f.value for f in results]
    assert "draft" not in values
    assert "live" in values


def test_get_all_facts_empty_store_returns_empty(tmp_path):
    with patch("fact_store.get_embedding_model", return_value=_mock_embedder()):
        empty_store = FactStore(persist_directory=str(tmp_path / "empty"))
    assert empty_store.get_all_facts() == []


# ---------------------------------------------------------------------------
# format_facts_for_prompt()
# ---------------------------------------------------------------------------

def test_format_facts_for_prompt_empty_returns_empty_string(store):
    assert store.format_facts_for_prompt([]) == ""


def test_format_facts_for_prompt_groups_by_entity(store):
    facts = [
        _make_fact(entity="alice", attribute="language", value="Python"),
        _make_fact(entity="alice", attribute="role", value="engineer"),
        _make_fact(entity="bob", attribute="language", value="Go"),
    ]
    result = store.format_facts_for_prompt(facts, group_by_entity=True)

    assert "alice:" in result
    assert "bob:" in result
    assert "language: Python" in result
    assert "language: Go" in result
    assert "role: engineer" in result


def test_format_facts_for_prompt_contains_confidence(store):
    facts = [_make_fact(confidence="high")]
    result = store.format_facts_for_prompt(facts)
    assert "high confidence" in result


def test_format_facts_for_prompt_flat_mode(store):
    facts = [
        _make_fact(entity="alice", attribute="language", value="Python"),
        _make_fact(entity="bob", attribute="role", value="designer"),
    ]
    result = store.format_facts_for_prompt(facts, group_by_entity=False)

    # Flat mode uses "entity.attribute:" format, no heading lines
    assert "alice.language:" in result
    assert "bob.role:" in result
    assert "alice:" not in result
