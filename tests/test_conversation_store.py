"""
Tests for modules/conversation_store.py

Run with:
    pip install pytest
    pytest tests/test_conversation_store.py -v
"""

import sys
from pathlib import Path

import pytest

# Make modules/ importable regardless of working directory
sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.conversation_store import ConversationStore


@pytest.fixture
def store(tmp_path):
    """Fresh in-memory store backed by a temp file per test."""
    return ConversationStore(db_path=tmp_path / "test.db")


# ---------------------------------------------------------------------------
# create_session
# ---------------------------------------------------------------------------

class TestCreateSession:
    def test_returns_integer(self, store):
        sid = store.create_session("You are a helper.")
        assert isinstance(sid, int)

    def test_ids_are_unique(self, store):
        sid1 = store.create_session("Prompt A")
        sid2 = store.create_session("Prompt B")
        assert sid1 != sid2

    def test_ids_are_sequential(self, store):
        sid1 = store.create_session("Prompt A")
        sid2 = store.create_session("Prompt B")
        assert sid2 == sid1 + 1


# ---------------------------------------------------------------------------
# add_message
# ---------------------------------------------------------------------------

class TestAddMessage:
    def test_add_user_message(self, store):
        sid = store.create_session("sys")
        store.add_message(sid, "user", "Hello", 10, 0)
        msgs = store.get_session(sid)
        assert len(msgs) == 1
        assert msgs[0]["role"] == "user"
        assert msgs[0]["content"] == "Hello"

    def test_add_assistant_message(self, store):
        sid = store.create_session("sys")
        store.add_message(sid, "assistant", "Hi there", 0, 20)
        msgs = store.get_session(sid)
        assert msgs[0]["role"] == "assistant"

    def test_token_counts_stored(self, store):
        sid = store.create_session("sys")
        store.add_message(sid, "user", "Q", 50, 75)
        msg = store.get_session(sid)[0]
        assert msg["input_tokens"] == 50
        assert msg["output_tokens"] == 75

    def test_invalid_session_raises(self, store):
        with pytest.raises(ValueError, match="999"):
            store.add_message(999, "user", "x", 0, 0)

    def test_messages_ordered_chronologically(self, store):
        sid = store.create_session("sys")
        store.add_message(sid, "user", "first", 1, 0)
        store.add_message(sid, "assistant", "second", 0, 1)
        store.add_message(sid, "user", "third", 1, 0)
        roles = [m["role"] for m in store.get_session(sid)]
        assert roles == ["user", "assistant", "user"]


# ---------------------------------------------------------------------------
# get_session
# ---------------------------------------------------------------------------

class TestGetSession:
    def test_empty_session(self, store):
        sid = store.create_session("sys")
        assert store.get_session(sid) == []

    def test_invalid_session_raises(self, store):
        with pytest.raises(ValueError, match="42"):
            store.get_session(42)

    def test_returns_list_of_dicts(self, store):
        sid = store.create_session("sys")
        store.add_message(sid, "user", "hi", 5, 0)
        result = store.get_session(sid)
        assert isinstance(result, list)
        assert isinstance(result[0], dict)

    def test_sessions_are_isolated(self, store):
        sid1 = store.create_session("sys1")
        sid2 = store.create_session("sys2")
        store.add_message(sid1, "user", "in session 1", 1, 0)
        assert store.get_session(sid2) == []


# ---------------------------------------------------------------------------
# list_sessions
# ---------------------------------------------------------------------------

class TestListSessions:
    def test_empty_returns_empty_list(self, store):
        assert store.list_sessions() == []

    def test_returns_all_sessions(self, store):
        store.create_session("A")
        store.create_session("B")
        assert len(store.list_sessions()) == 2

    def test_message_count_aggregated(self, store):
        sid = store.create_session("sys")
        store.add_message(sid, "user", "1", 1, 0)
        store.add_message(sid, "assistant", "2", 0, 1)
        summary = store.list_sessions()[0]
        assert summary["message_count"] == 2

    def test_token_totals_aggregated(self, store):
        sid = store.create_session("sys")
        store.add_message(sid, "user", "q", 100, 0)
        store.add_message(sid, "assistant", "a", 0, 200)
        summary = store.list_sessions()[0]
        assert summary["total_input_tokens"] == 100
        assert summary["total_output_tokens"] == 200

    def test_session_with_no_messages_has_zero_counts(self, store):
        store.create_session("empty")
        summary = store.list_sessions()[0]
        assert summary["message_count"] == 0
        assert summary["total_input_tokens"] == 0
        assert summary["total_output_tokens"] == 0

    def test_system_prompt_preserved(self, store):
        store.create_session("My special prompt")
        summary = store.list_sessions()[0]
        assert summary["system_prompt"] == "My special prompt"


# ---------------------------------------------------------------------------
# get_sessions_for_document
# ---------------------------------------------------------------------------

class TestGetSessionsForDocument:
    def test_returns_only_matching_document_sessions(self, store):
        sid1 = store.create_session("prompt A", document_id=42)
        sid2 = store.create_session("prompt B", document_id=42)
        store.create_session("prompt C", document_id=99)
        result = store.get_sessions_for_document(42)
        assert len(result) == 2
        ids = {r["id"] for r in result}
        assert ids == {sid1, sid2}

    def test_returns_empty_list_for_document_with_no_sessions(self, store):
        store.create_session("prompt", document_id=1)
        result = store.get_sessions_for_document(999)
        assert result == []


# ---------------------------------------------------------------------------
# get_total_cost_estimate
# ---------------------------------------------------------------------------

class TestGetTotalCostEstimate:
    def test_zero_cost_for_empty_session(self, store):
        sid = store.create_session("sys")
        assert store.get_total_cost_estimate(sid) == 0.0

    def test_cost_calculation(self, store):
        sid = store.create_session("sys")
        store.add_message(sid, "user", "q", 1000, 0)
        store.add_message(sid, "assistant", "a", 0, 500)
        expected = 1000 * 0.000003 + 500 * 0.000015
        assert store.get_total_cost_estimate(sid) == pytest.approx(expected)

    def test_invalid_session_raises(self, store):
        with pytest.raises(ValueError, match="7"):
            store.get_total_cost_estimate(7)

    def test_accumulates_across_messages(self, store):
        sid = store.create_session("sys")
        store.add_message(sid, "user", "1", 200, 0)
        store.add_message(sid, "assistant", "2", 0, 100)
        store.add_message(sid, "user", "3", 300, 0)
        store.add_message(sid, "assistant", "4", 0, 400)
        expected = (200 + 300) * 0.000003 + (100 + 400) * 0.000015
        assert store.get_total_cost_estimate(sid) == pytest.approx(expected)

    def test_cost_estimate_accuracy(self):
        """ Cost estimate should be within 10% of manual calculation for a typical session."""
        store = ConversationStore(":memory:")
        session_id = store.create_session("Test system prompt")

        # Add a message with known tokens counts
        store.add_message(session_id, "user", "Hello, how are you?", input_tokens=100, output_tokens=0)
        store.add_message(session_id, "assistant", "I'm good, thank you!", input_tokens=0, output_tokens=50)
        cost = store.get_total_cost_estimate(session_id)

        # Manual calculation : (100 * 0.000003) + (50 * 0.000015) = 0.0003 + 0.00075 = 0.00105
        expected_cost = 0.00105
        assert abs(cost - expected_cost) <= expected_cost * 0.1, f"Cost estimate {cost} is not within 10% of expected {expected_cost}"

    def test_session_lists_correct_count(self):
        """ list_sessions should return one entry per session created."""
        store = ConversationStore(":memory:")
        
        for i in range(5):
            store.create_session(f"System prompt {i}")

        sessions = store.list_sessions()
        assert len(sessions) == 5, f"Expected 5 sessions, got {len(sessions)}"

    def test_message_order_preserved(self):
        """ Message must come back in insertion order."""
        store = ConversationStore(":memory:")
        session_id = store.create_session("Test prompt")

        messages = ["first", "second", "third", "fourth"]
        for i, content in enumerate(messages):
            store.add_message(session_id, "user", content, i, i)

        retrieved = store.get_session(session_id)
        contents = [m["content"] for m in retrieved]
        assert contents == messages, f"Expected message order {messages}, got {contents}"