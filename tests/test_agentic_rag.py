"""tests/test_agentic_rag.py"""
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Path setup — priority: week7-rag > week6-memory > week2-streaming/modules
# (mirrors the ordering in agentic_rag.py to avoid document_store shadowing)
# ---------------------------------------------------------------------------
_WEEK7_RAG = str(Path(__file__).parent.parent / "week7-rag")
_WEEK6_MEMORY = str(Path(__file__).parent.parent / "week6-memory")
_WEEK2_MODULES = str(Path(__file__).parent.parent / "week2-streaming" / "modules")

# week7-rag must be index 0 — same document_store name exists in week2-streaming
if _WEEK7_RAG in sys.path:
    sys.path.remove(_WEEK7_RAG)
sys.path.insert(0, _WEEK7_RAG)

if _WEEK6_MEMORY not in sys.path:
    sys.path.insert(1, _WEEK6_MEMORY)

if _WEEK2_MODULES not in sys.path:
    sys.path.append(_WEEK2_MODULES)

from document_store import DocumentChunk  # noqa: E402
from agentic_rag import AgenticRAG, deduplicate  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_chunk(chunk_id: str, doc_name: str = "doc.txt", content: str = "sample") -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        document_id="doc_0001",
        document_name=doc_name,
        content=content,
        chunk_index=0,
        start_char=0,
        end_char=len(content),
    )


def plan_resp(queries: list[str]) -> tuple[str, dict]:
    return json.dumps(queries), {}


def eval_resp(sufficient: bool, suggested: str = "") -> tuple[str, dict]:
    payload = {"sufficient": sufficient, "missing": "", "suggested_query": suggested}
    return json.dumps(payload), {}


def answer_resp(text: str = "The answer.") -> tuple[str, dict]:
    return text, {}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_store():
    store = MagicMock()
    store.format_context.return_value = "formatted context"
    store.search.return_value = ([], [])
    return store


@pytest.fixture
def rag(mock_store):
    """AgenticRAG with mocked APIClient + HybridSearcher, no hybrid search."""
    with patch("agentic_rag.APIClient") as MockAPIClient, \
         patch("agentic_rag.HybridSearcher"):
        mock_sonnet = MagicMock()
        mock_haiku = MagicMock()
        MockAPIClient.side_effect = [mock_sonnet, mock_haiku]
        instance = AgenticRAG(mock_store, use_hybrid=False, max_retrieval_steps=4)
    # Patches no longer active — _client / _haiku_client are already set on instance
    yield instance


# ---------------------------------------------------------------------------
# deduplicate()
# ---------------------------------------------------------------------------

class TestDeduplicate:
    def test_removes_chunks_with_same_chunk_id(self):
        chunks = [make_chunk("c1"), make_chunk("c2"), make_chunk("c1")]
        result = deduplicate(chunks)
        assert [c.chunk_id for c in result] == ["c1", "c2"]

    def test_keeps_first_occurrence_when_duplicates_exist(self):
        chunks = [make_chunk("c1", content="first"), make_chunk("c1", content="second")]
        result = deduplicate(chunks)
        assert len(result) == 1
        assert result[0].content == "first"

    def test_empty_list_returns_empty(self):
        assert deduplicate([]) == []

    def test_no_duplicates_returns_all(self):
        chunks = [make_chunk("c1"), make_chunk("c2"), make_chunk("c3")]
        assert len(deduplicate(chunks)) == 3


# ---------------------------------------------------------------------------
# query()
# ---------------------------------------------------------------------------

class TestQuery:
    def test_calls_generate_initial_queries(self, rag, mock_store):
        """query() drives Sonnet to plan search queries before any retrieval."""
        rag._client.complete.side_effect = [plan_resp(["q1"]), answer_resp()]
        rag._haiku_client.complete.return_value = eval_resp(True)

        rag.query("What is X?", verbose=False)

        first_call = rag._client.complete.call_args_list[0]
        assert "planner" in first_call.kwargs["system"].lower()

    def test_executes_initial_search_for_each_planned_query(self, rag, mock_store):
        rag._client.complete.side_effect = [plan_resp(["q1", "q2"]), answer_resp()]
        rag._haiku_client.complete.return_value = eval_resp(True)

        rag.query("What is X?", verbose=False)

        assert mock_store.search.call_count == 2
        searched = [c.args[0] for c in mock_store.search.call_args_list]
        assert searched == ["q1", "q2"]

    def test_stops_when_evaluate_sufficiency_returns_true(self, rag, mock_store):
        rag._client.complete.side_effect = [plan_resp(["q1"]), answer_resp()]
        rag._haiku_client.complete.return_value = eval_resp(True)

        result = rag.query("What?", verbose=False)

        assert result["retrieval_steps"] == 1
        assert rag._haiku_client.complete.call_count == 1

    def test_stops_when_max_retrieval_steps_reached(self, rag, mock_store):
        rag._max_retrieval_steps = 2
        rag._client.complete.side_effect = [plan_resp(["q1"]), answer_resp()]
        rag._haiku_client.complete.side_effect = [
            eval_resp(False, "new_q1"),
            eval_resp(False, "new_q2"),
            eval_resp(False, "new_q3"),  # must NOT be reached
        ]

        result = rag.query("What?", verbose=False)

        assert result["retrieval_steps"] == 2
        assert rag._haiku_client.complete.call_count == 2

    def test_stops_when_suggested_query_already_tried(self, rag, mock_store):
        rag._client.complete.side_effect = [plan_resp(["q1"]), answer_resp()]
        # evaluator suggests "q1" which was already the initial query
        rag._haiku_client.complete.return_value = eval_resp(False, "q1")

        result = rag.query("What?", verbose=False)

        assert result["retrieval_steps"] == 1
        assert mock_store.search.call_count == 1  # no extra search for duplicate

    def test_returns_dict_with_all_required_keys(self, rag, mock_store):
        rag._client.complete.side_effect = [plan_resp(["q1"]), answer_resp("The answer.")]
        rag._haiku_client.complete.return_value = eval_resp(True)

        result = rag.query("What?", verbose=False)

        assert set(result.keys()) == {
            "answer", "queries_used", "chunks_retrieved", "retrieval_steps", "sources"
        }
        assert result["answer"] == "The answer."
        assert isinstance(result["queries_used"], list)
        assert isinstance(result["chunks_retrieved"], int)
        assert isinstance(result["retrieval_steps"], int)
        assert isinstance(result["sources"], list)


# ---------------------------------------------------------------------------
# _evaluate_sufficiency()
# ---------------------------------------------------------------------------

class TestEvaluateSufficiency:
    def test_returns_true_and_empty_string_on_json_parse_failure(self, rag, capsys):
        rag._haiku_client.complete.return_value = ("not {{ valid json", {})

        sufficient, suggested = rag._evaluate_sufficiency("What?", "context", step_num=1)

        assert sufficient is True
        assert suggested == ""

    def test_returns_true_and_empty_string_on_api_error(self, rag, capsys):
        rag._haiku_client.complete.side_effect = RuntimeError("API down")

        sufficient, suggested = rag._evaluate_sufficiency("What?", "context", step_num=1)

        assert sufficient is True
        assert suggested == ""

    def test_returns_parsed_values_on_valid_json(self, rag, capsys):
        rag._haiku_client.complete.return_value = eval_resp(False, "better query")

        sufficient, suggested = rag._evaluate_sufficiency("What?", "context", step_num=1)

        assert sufficient is False
        assert suggested == "better query"


# ---------------------------------------------------------------------------
# _generate_answer()
# ---------------------------------------------------------------------------

class TestGenerateAnswer:
    def test_deduplicates_before_generating(self, rag, mock_store):
        chunks = [make_chunk("c1"), make_chunk("c2"), make_chunk("c1")]  # c1 duplicated
        rag._client.complete.return_value = answer_resp("Answer.")

        rag._generate_answer("What?", chunks)

        passed_chunks = mock_store.format_context.call_args.args[0]
        assert len(passed_chunks) == 2
        assert [c.chunk_id for c in passed_chunks] == ["c1", "c2"]


# ---------------------------------------------------------------------------
# verbose=False
# ---------------------------------------------------------------------------

class TestVerbose:
    def test_verbose_false_suppresses_print_output(self, rag, mock_store, capsys):
        rag._client.complete.side_effect = [plan_resp(["q1"]), answer_resp()]
        rag._haiku_client.complete.return_value = eval_resp(True)

        rag.query("What?", verbose=False)

        assert capsys.readouterr().out == ""
