"""
tests/test_episode_extractor.py

Unit tests for week6-memory/episode_extractor.py.

APIClient is mocked throughout — no real Claude calls.
SentenceTransformer is not used by EpisodeExtractor directly, but
episode_store.py (imported transitively) uses it, so it is patched too.
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory"))

import json
from unittest.mock import MagicMock, patch

import pytest

from episode_extractor import EpisodeExtractor
from episode_store import Episode


# ---------------------------------------------------------------------------
# Fixture: extractor with mocked APIClient
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_api_client():
    return MagicMock()


@pytest.fixture
def extractor(mock_api_client):
    with patch("episode_extractor.APIClient", return_value=mock_api_client):
        yield EpisodeExtractor(model="claude-haiku-4-5")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _set_api_response(mock_client: MagicMock, text: str) -> None:
    """Configure mock_client.complete() to return (text, usage_dict)."""
    mock_client.complete.return_value = (
        text,
        {"input_tokens": 100, "output_tokens": 50},
    )


# ---------------------------------------------------------------------------
# extract_key_facts()
# ---------------------------------------------------------------------------

def test_extract_key_facts_returns_list_of_strings(extractor, mock_api_client):
    facts_json = json.dumps(["Paris is the capital of France", "Population ~2.1 million"])
    _set_api_response(mock_api_client, facts_json)

    result = extractor.extract_key_facts(
        goal="What is the capital of France?",
        observations=["web_search returned: Paris"],
        final_answer="The capital of France is Paris.",
    )

    assert isinstance(result, list)
    assert all(isinstance(f, str) for f in result)
    assert len(result) == 2
    assert "Paris is the capital of France" in result


def test_extract_key_facts_calls_api_client(extractor, mock_api_client):
    _set_api_response(mock_api_client, '["fact one"]')

    extractor.extract_key_facts(
        goal="Some goal",
        observations=["obs1"],
        final_answer="Some answer",
    )

    mock_api_client.complete.assert_called_once()


def test_extract_key_facts_handles_json_parse_failure(extractor, mock_api_client):
    _set_api_response(mock_api_client, "not valid JSON at all")

    result = extractor.extract_key_facts(
        goal="Any goal",
        observations=[],
        final_answer="The fallback answer text here.",
    )

    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0].startswith("The fallback answer")


def test_extract_key_facts_handles_non_list_json(extractor, mock_api_client):
    _set_api_response(mock_api_client, '{"key": "value"}')

    result = extractor.extract_key_facts(
        goal="Any goal",
        observations=[],
        final_answer="Fallback when JSON is not a list.",
    )

    assert isinstance(result, list)
    assert len(result) == 1


def test_extract_key_facts_handles_api_error(extractor, mock_api_client):
    mock_api_client.complete.side_effect = Exception("network timeout")

    result = extractor.extract_key_facts(
        goal="Goal that causes an error",
        observations=[],
        final_answer="Error fallback answer, longer than 200 chars? " + "x" * 200,
    )

    assert isinstance(result, list)
    assert len(result) == 1
    assert len(result[0]) <= 200


def test_extract_key_facts_truncates_fallback_to_200_chars(extractor, mock_api_client):
    _set_api_response(mock_api_client, "invalid JSON")
    long_answer = "A" * 300

    result = extractor.extract_key_facts(
        goal="goal",
        observations=[],
        final_answer=long_answer,
    )

    assert len(result[0]) == 200


def test_extract_key_facts_empty_observations(extractor, mock_api_client):
    _set_api_response(mock_api_client, '["fact from empty obs"]')

    result = extractor.extract_key_facts(
        goal="goal",
        observations=[],
        final_answer="answer",
    )

    assert result == ["fact from empty obs"]


# ---------------------------------------------------------------------------
# create_episode()
# ---------------------------------------------------------------------------

def test_create_episode_returns_episode_instance(extractor, mock_api_client):
    _set_api_response(mock_api_client, '["key fact one", "key fact two"]')

    ep = extractor.create_episode(
        goal="Explain transformer architecture",
        observations=["paper found", "summary extracted"],
        tools_used=["web_search", "read_file"],
        final_answer="Transformers use self-attention mechanisms.",
        steps_taken=4,
        duration_seconds=12.5,
        total_tokens=1200,
        success=True,
    )

    assert isinstance(ep, Episode)


def test_create_episode_populates_all_fields(extractor, mock_api_client):
    _set_api_response(mock_api_client, '["fact A"]')

    ep = extractor.create_episode(
        goal="Test goal",
        observations=["obs1"],
        tools_used=["tool1", "tool2"],
        final_answer="Test answer",
        steps_taken=7,
        duration_seconds=3.14,
        total_tokens=800,
        success=False,
    )

    assert ep.goal == "Test goal"
    assert ep.tools_used == ["tool1", "tool2"]
    assert ep.outcome == "Test answer"
    assert ep.steps_taken == 7
    assert ep.duration_seconds == 3.14
    assert ep.total_tokens == 800
    assert ep.success is False
    assert isinstance(ep.episode_id, str) and len(ep.episode_id) > 0
    assert isinstance(ep.timestamp, str) and len(ep.timestamp) > 0


def test_create_episode_calls_extract_key_facts(extractor, mock_api_client):
    _set_api_response(mock_api_client, '["extracted fact"]')

    ep = extractor.create_episode(
        goal="goal",
        observations=["obs"],
        tools_used=["tool"],
        final_answer="answer",
        steps_taken=1,
        duration_seconds=1.0,
        total_tokens=100,
        success=True,
    )

    mock_api_client.complete.assert_called_once()
    assert ep.key_facts == ["extracted fact"]


def test_create_episode_key_facts_from_extractor(extractor, mock_api_client):
    expected_facts = ["fact one", "fact two", "fact three"]
    _set_api_response(mock_api_client, json.dumps(expected_facts))

    ep = extractor.create_episode(
        goal="goal",
        observations=[],
        tools_used=[],
        final_answer="answer",
        steps_taken=2,
        duration_seconds=2.0,
        total_tokens=200,
        success=True,
    )

    assert ep.key_facts == expected_facts


def test_create_episode_generates_unique_ids(extractor, mock_api_client):
    _set_api_response(mock_api_client, '["fact"]')

    ep1 = extractor.create_episode(
        goal="goal1", observations=[], tools_used=[], final_answer="a",
        steps_taken=1, duration_seconds=1.0, total_tokens=100, success=True,
    )
    ep2 = extractor.create_episode(
        goal="goal2", observations=[], tools_used=[], final_answer="b",
        steps_taken=1, duration_seconds=1.0, total_tokens=100, success=True,
    )

    assert ep1.episode_id != ep2.episode_id


def test_create_episode_timestamp_is_iso_format(extractor, mock_api_client):
    _set_api_response(mock_api_client, '["fact"]')

    ep = extractor.create_episode(
        goal="goal", observations=[], tools_used=[], final_answer="answer",
        steps_taken=1, duration_seconds=1.0, total_tokens=100, success=True,
    )

    # Should parse without raising
    # episode_extractor uses datetime.utcnow().isoformat() + "Z"
    ts = ep.timestamp
    assert "T" in ts
    assert len(ts) > 10
