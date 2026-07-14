"""
tests/test_episode_store.py

Unit tests for week6-memory/episode_store.py.

SentenceTransformer is mocked throughout — no network calls, no downloads.
Each unique text gets a deterministic vector derived from hash(text), so
the same text always encodes to the same vector across both store instances
in the persistence test.
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory"))

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from episode_store import Episode, EpisodeStore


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


def _make_episode(
    episode_id: str = "test-id-001",
    goal: str = "Find the capital of France",
    timestamp: str | None = None,
    steps_taken: int = 3,
    tools_used: list[str] | None = None,
    outcome: str = "The capital of France is Paris.",
    success: bool = True,
    key_facts: list[str] | None = None,
    duration_seconds: float = 5.0,
    total_tokens: int = 500,
) -> Episode:
    if timestamp is None:
        timestamp = datetime.now(tz=timezone.utc).isoformat()
    if tools_used is None:
        tools_used = ["web_search"]
    if key_facts is None:
        key_facts = ["Paris is the capital of France"]
    return Episode(
        episode_id=episode_id,
        goal=goal,
        timestamp=timestamp,
        steps_taken=steps_taken,
        tools_used=tools_used,
        outcome=outcome,
        success=success,
        key_facts=key_facts,
        duration_seconds=duration_seconds,
        total_tokens=total_tokens,
    )


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def store(tmp_path):
    with patch("episode_store.SentenceTransformer", return_value=_mock_embedder()):
        yield EpisodeStore(persist_directory=str(tmp_path / "episodes"))


# ---------------------------------------------------------------------------
# Episode dataclass
# ---------------------------------------------------------------------------

def test_episode_dataclass_creates_with_all_fields():
    ep = _make_episode()
    assert ep.episode_id == "test-id-001"
    assert ep.goal == "Find the capital of France"
    assert isinstance(ep.timestamp, str)
    assert ep.steps_taken == 3
    assert ep.tools_used == ["web_search"]
    assert ep.outcome == "The capital of France is Paris."
    assert ep.success is True
    assert ep.key_facts == ["Paris is the capital of France"]
    assert ep.duration_seconds == 5.0
    assert ep.total_tokens == 500


# ---------------------------------------------------------------------------
# save_episode()
# ---------------------------------------------------------------------------

def test_save_episode_returns_episode_id(store):
    ep = _make_episode()
    returned_id = store.save_episode(ep)
    assert returned_id == ep.episode_id


def test_save_episode_stores_episode(store):
    ep = _make_episode(goal="What is the speed of light?", outcome="299,792,458 m/s")
    store.save_episode(ep)
    results = store.search_episodes("speed of light", k=1)
    assert len(results) == 1
    assert results[0].episode_id == ep.episode_id


def test_save_episode_upserts_on_same_id(store):
    ep = _make_episode(episode_id="dup-id", outcome="first outcome")
    store.save_episode(ep)
    ep2 = _make_episode(episode_id="dup-id", outcome="second outcome")
    store.save_episode(ep2)
    results = store.search_episodes("outcome", k=5)
    ids = [r.episode_id for r in results]
    assert ids.count("dup-id") == 1


# ---------------------------------------------------------------------------
# search_episodes()
# ---------------------------------------------------------------------------

def test_search_episodes_returns_relevant_episodes(store):
    ep1 = _make_episode(
        episode_id="ep1",
        goal="What is the capital of France?",
        outcome="Paris",
        key_facts=["Paris is the capital of France"],
    )
    ep2 = _make_episode(
        episode_id="ep2",
        goal="How do I sort a list in Python?",
        outcome="Use list.sort() or sorted()",
        key_facts=["list.sort() sorts in place", "sorted() returns a new list"],
    )
    store.save_episode(ep1)
    store.save_episode(ep2)

    results = store.search_episodes("capital city of France", k=2)
    ids = [r.episode_id for r in results]
    # The France episode should appear in results
    assert "ep1" in ids


def test_search_episodes_empty_collection_returns_empty(store):
    results = store.search_episodes("anything")
    assert results == []


def test_search_episodes_k_limits_results(store):
    for i in range(5):
        ep = _make_episode(episode_id=f"ep{i}", goal=f"research task {i}")
        store.save_episode(ep)
    results = store.search_episodes("research", k=2)
    assert len(results) <= 2


def test_search_episodes_max_age_hours_filters_old(store):
    old_ts = (datetime.now(tz=timezone.utc) - timedelta(hours=48)).isoformat()
    new_ts = datetime.now(tz=timezone.utc).isoformat()

    old_ep = _make_episode(episode_id="old", goal="ancient goal", timestamp=old_ts)
    new_ep = _make_episode(episode_id="new", goal="ancient goal", timestamp=new_ts)
    store.save_episode(old_ep)
    store.save_episode(new_ep)

    results = store.search_episodes("ancient goal", k=5, max_age_hours=24)
    ids = [r.episode_id for r in results]
    assert "old" not in ids
    assert "new" in ids


def test_search_episodes_max_age_hours_none_includes_all(store):
    old_ts = (datetime.now(tz=timezone.utc) - timedelta(hours=72)).isoformat()
    ep = _make_episode(episode_id="very-old", goal="old research", timestamp=old_ts)
    store.save_episode(ep)

    results = store.search_episodes("old research", k=5, max_age_hours=None)
    ids = [r.episode_id for r in results]
    assert "very-old" in ids


# ---------------------------------------------------------------------------
# get_recent()
# ---------------------------------------------------------------------------

def test_get_recent_returns_n_most_recent(store):
    for i in range(5):
        ts = (datetime.now(tz=timezone.utc) - timedelta(hours=5 - i)).isoformat()
        ep = _make_episode(episode_id=f"ep{i}", goal=f"goal {i}", timestamp=ts)
        store.save_episode(ep)

    results = store.get_recent(n=3)
    assert len(results) == 3
    # Most recent first
    timestamps = [r.timestamp for r in results]
    assert timestamps == sorted(timestamps, reverse=True)


def test_get_recent_empty_collection_returns_empty(store):
    assert store.get_recent(n=5) == []


def test_get_recent_fewer_than_n_returns_all(store):
    ep = _make_episode(episode_id="only-one")
    store.save_episode(ep)
    results = store.get_recent(n=10)
    assert len(results) == 1


# ---------------------------------------------------------------------------
# format_episodes_for_prompt()
# ---------------------------------------------------------------------------

def test_format_episodes_for_prompt_includes_age_string(store):
    ep = _make_episode(timestamp=datetime.now(tz=timezone.utc).isoformat())
    formatted = store.format_episodes_for_prompt([ep])
    assert "just now" in formatted or "ago" in formatted or "minute" in formatted


def test_format_episodes_for_prompt_includes_goal(store):
    ep = _make_episode(goal="What is quantum entanglement?")
    formatted = store.format_episodes_for_prompt([ep])
    assert "quantum entanglement" in formatted


def test_format_episodes_for_prompt_adds_staleness_warning_for_old(store):
    old_ts = (datetime.now(tz=timezone.utc) - timedelta(hours=30)).isoformat()
    ep = _make_episode(timestamp=old_ts)
    formatted = store.format_episodes_for_prompt([ep], include_staleness_warning=True)
    assert "outdated" in formatted or "verify" in formatted


def test_format_episodes_for_prompt_no_staleness_for_recent(store):
    recent_ts = datetime.now(tz=timezone.utc).isoformat()
    ep = _make_episode(timestamp=recent_ts)
    formatted = store.format_episodes_for_prompt([ep], include_staleness_warning=True)
    assert "outdated" not in formatted


def test_format_episodes_for_prompt_empty_returns_empty_string(store):
    assert store.format_episodes_for_prompt([]) == ""


def test_format_episodes_for_prompt_staleness_warning_disabled(store):
    old_ts = (datetime.now(tz=timezone.utc) - timedelta(hours=48)).isoformat()
    ep = _make_episode(timestamp=old_ts)
    formatted = store.format_episodes_for_prompt([ep], include_staleness_warning=False)
    assert "outdated" not in formatted


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def test_persistence_across_instances(tmp_path):
    chroma_dir = str(tmp_path / "episodes")
    embedder = _mock_embedder()
    ep = _make_episode(episode_id="persist-test-id", goal="persistent research goal")

    with patch("episode_store.SentenceTransformer", return_value=embedder):
        store1 = EpisodeStore(persist_directory=chroma_dir)
        store1.save_episode(ep)

    with patch("episode_store.SentenceTransformer", return_value=embedder):
        store2 = EpisodeStore(persist_directory=chroma_dir)
        results = store2.search_episodes("persistent research goal", k=1)

    assert len(results) == 1
    assert results[0].episode_id == "persist-test-id"
    assert results[0].goal == "persistent research goal"
