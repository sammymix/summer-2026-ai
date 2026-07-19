"""
tests/test_fact_extractor.py

Unit tests for week6-memory/fact_extractor.py.

APIClient is mocked throughout — no real Claude calls.
SentenceTransformer is not instantiated in these tests (FactStore is mocked),
so no patch is needed for it.
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory"))

import json
import pytest
from unittest.mock import MagicMock, call, patch

from fact_extractor import FactExtractor
from fact_store import Fact


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_api_client():
    return MagicMock()


@pytest.fixture
def extractor(mock_api_client):
    with patch("fact_extractor.APIClient", return_value=mock_api_client):
        yield FactExtractor(model="claude-haiku-4-5")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _set_api_response(mock_client: MagicMock, text: str) -> None:
    """Configure mock_client.complete() to return (text, usage_dict)."""
    mock_client.complete.return_value = (
        text,
        {"input_tokens": 50, "output_tokens": 30},
    )


_TWO_FACTS_JSON = json.dumps([
    {"entity": "samuel", "attribute": "language", "value": "Python", "confidence": "high"},
    {"entity": "samuel", "attribute": "framework", "value": "FastAPI", "confidence": "high"},
])

_ONE_FACT_JSON = json.dumps([
    {"entity": "alice", "attribute": "role", "value": "engineer", "confidence": "medium"},
])


# ---------------------------------------------------------------------------
# extract_facts() — success path
# ---------------------------------------------------------------------------

def test_extract_facts_returns_list_of_fact_objects(extractor, mock_api_client):
    _set_api_response(mock_api_client, _TWO_FACTS_JSON)

    results = extractor.extract_facts("Samuel builds with Python and FastAPI")

    assert isinstance(results, list)
    assert len(results) == 2
    assert all(isinstance(f, Fact) for f in results)


def test_extract_facts_correct_values(extractor, mock_api_client):
    _set_api_response(mock_api_client, _TWO_FACTS_JSON)

    results = extractor.extract_facts("text")

    entities = {f.entity for f in results}
    attributes = {f.attribute for f in results}
    assert "samuel" in entities
    assert "language" in attributes
    assert "framework" in attributes


def test_extract_facts_calls_api_client_once(extractor, mock_api_client):
    _set_api_response(mock_api_client, _ONE_FACT_JSON)

    extractor.extract_facts("some text")

    mock_api_client.complete.assert_called_once()


# ---------------------------------------------------------------------------
# extract_facts() — provenance fields populated
# ---------------------------------------------------------------------------

def test_extract_facts_fact_id_is_populated(extractor, mock_api_client):
    _set_api_response(mock_api_client, _ONE_FACT_JSON)

    results = extractor.extract_facts("text")

    assert all(f.fact_id and len(f.fact_id) > 0 for f in results)


def test_extract_facts_fact_ids_are_unique(extractor, mock_api_client):
    _set_api_response(mock_api_client, _TWO_FACTS_JSON)

    results = extractor.extract_facts("text")

    ids = [f.fact_id for f in results]
    assert len(ids) == len(set(ids))


def test_extract_facts_timestamp_is_iso_format(extractor, mock_api_client):
    _set_api_response(mock_api_client, _ONE_FACT_JSON)

    results = extractor.extract_facts("text")

    for fact in results:
        assert fact.timestamp and "T" in fact.timestamp
        assert len(fact.timestamp) > 10


def test_extract_facts_source_is_stored(extractor, mock_api_client):
    _set_api_response(mock_api_client, _ONE_FACT_JSON)

    results = extractor.extract_facts("text", source="user_message")

    assert all(f.source == "user_message" for f in results)


def test_extract_facts_source_defaults_to_unknown(extractor, mock_api_client):
    _set_api_response(mock_api_client, _ONE_FACT_JSON)

    results = extractor.extract_facts("text")

    assert all(f.source == "unknown" for f in results)


def test_extract_facts_raw_context_is_populated(extractor, mock_api_client):
    _set_api_response(mock_api_client, _ONE_FACT_JSON)

    results = extractor.extract_facts("Samuel is a developer")

    assert all(f.raw_context and len(f.raw_context) > 0 for f in results)


def test_extract_facts_raw_context_contains_input_text(extractor, mock_api_client):
    _set_api_response(mock_api_client, _ONE_FACT_JSON)
    input_text = "Samuel is a developer in Montreal"

    results = extractor.extract_facts(input_text)

    assert all(input_text[:50] in f.raw_context for f in results)


# ---------------------------------------------------------------------------
# extract_facts() — empty / edge cases
# ---------------------------------------------------------------------------

def test_extract_facts_handles_empty_text(extractor, mock_api_client):
    _set_api_response(mock_api_client, "[]")

    results = extractor.extract_facts("")

    assert results == []


def test_extract_facts_returns_empty_list_for_empty_json_array(extractor, mock_api_client):
    _set_api_response(mock_api_client, "[]")

    results = extractor.extract_facts("no facts here")

    assert results == []


# ---------------------------------------------------------------------------
# extract_facts() — failure paths
# ---------------------------------------------------------------------------

def test_extract_facts_json_parse_failure_returns_empty_list(extractor, mock_api_client):
    _set_api_response(mock_api_client, "not valid json {{")

    results = extractor.extract_facts("some text")

    assert results == []


def test_extract_facts_non_list_json_returns_empty_list(extractor, mock_api_client):
    _set_api_response(mock_api_client, '{"entity": "x"}')

    results = extractor.extract_facts("some text")

    assert results == []


def test_extract_facts_api_error_returns_empty_list(extractor, mock_api_client):
    from modules.api_client import APIError
    mock_api_client.complete.side_effect = APIError(
        message="network timeout", status_code=None, retryable=True
    )

    results = extractor.extract_facts("some text")

    assert results == []


def test_extract_facts_skips_item_missing_required_keys(extractor, mock_api_client):
    bad_json = json.dumps([
        {"entity": "x", "attribute": "y"},          # missing value + confidence
        {"entity": "samuel", "attribute": "language", "value": "Python", "confidence": "high"},
    ])
    _set_api_response(mock_api_client, bad_json)

    results = extractor.extract_facts("text")

    assert len(results) == 1
    assert results[0].entity == "samuel"


def test_extract_facts_skips_invalid_confidence(extractor, mock_api_client):
    bad_json = json.dumps([
        {"entity": "x", "attribute": "a", "value": "v", "confidence": "super_high"},
        {"entity": "y", "attribute": "b", "value": "w", "confidence": "medium"},
    ])
    _set_api_response(mock_api_client, bad_json)

    results = extractor.extract_facts("text")

    assert len(results) == 1
    assert results[0].entity == "y"


# ---------------------------------------------------------------------------
# extract_and_save()
# ---------------------------------------------------------------------------

def test_extract_and_save_calls_save_fact_for_each_fact(extractor, mock_api_client):
    _set_api_response(mock_api_client, _TWO_FACTS_JSON)
    mock_store = MagicMock()
    mock_store.save_fact.return_value = "some-id"

    facts = extractor.extract_and_save("Samuel builds with Python", mock_store)

    assert mock_store.save_fact.call_count == 2
    assert len(facts) == 2


def test_extract_and_save_passes_correct_facts_to_store(extractor, mock_api_client):
    _set_api_response(mock_api_client, _ONE_FACT_JSON)
    mock_store = MagicMock()
    mock_store.save_fact.return_value = "id-1"

    facts = extractor.extract_and_save("Alice is an engineer", mock_store)

    saved_fact = mock_store.save_fact.call_args[0][0]
    assert isinstance(saved_fact, Fact)
    assert saved_fact.entity == "alice"


def test_extract_and_save_returns_fact_list(extractor, mock_api_client):
    _set_api_response(mock_api_client, _TWO_FACTS_JSON)
    mock_store = MagicMock()

    facts = extractor.extract_and_save("text", mock_store)

    assert isinstance(facts, list)
    assert all(isinstance(f, Fact) for f in facts)


def test_extract_and_save_no_facts_no_save_calls(extractor, mock_api_client):
    _set_api_response(mock_api_client, "[]")
    mock_store = MagicMock()

    facts = extractor.extract_and_save("no extractable facts", mock_store)

    mock_store.save_fact.assert_not_called()
    assert facts == []


def test_extract_and_save_forwards_source_label(extractor, mock_api_client):
    _set_api_response(mock_api_client, _ONE_FACT_JSON)
    mock_store = MagicMock()

    facts = extractor.extract_and_save("text", mock_store, source="agent_scratchpad")

    assert all(f.source == "agent_scratchpad" for f in facts)
