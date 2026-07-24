"""Tests for week7-rag/capstone/research_assistant.py — DocumentResearchAssistant.

All API calls, store classes, and AgenticRAG are mocked so no
chromadb / sentence-transformers / Anthropic network calls are made.

Run with:
    pytest tests/test_document_research_assistant.py -v
"""

import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# ---------------------------------------------------------------------------
# Inject mock modules into sys.modules BEFORE research_assistant is imported.
# This prevents chromadb, sentence-transformers, etc. from being loaded.
# ---------------------------------------------------------------------------
_MOCK_MODULE_NAMES = [
    "document_store",
    "hybrid_search",
    "reranker",
    "agentic_rag",
    "memory_store",
    "fact_store",
    "episode_store",
    "fact_extractor",
]

# Save any real modules already in sys.modules before we replace them.
_SAVED_MODULES: dict = {}
for _name in _MOCK_MODULE_NAMES:
    if _name in sys.modules:
        _SAVED_MODULES[_name] = sys.modules[_name]
    sys.modules[_name] = MagicMock()

# Add the capstone dir to sys.path so the import resolves.
_CAPSTONE_DIR = Path(__file__).parent.parent / "week7-rag" / "capstone"
if str(_CAPSTONE_DIR) not in sys.path:
    sys.path.insert(0, str(_CAPSTONE_DIR))

from research_assistant import DocumentResearchAssistant  # noqa: E402

# Restore sys.modules so later test files can import the real week6/week7 modules.
# DocumentResearchAssistant already captured its references at import time, so
# these tests are unaffected; the mocks live in research_assistant's namespace.
for _name in _MOCK_MODULE_NAMES:
    if _name in _SAVED_MODULES:
        sys.modules[_name] = _SAVED_MODULES[_name]
    elif _name in sys.modules:
        del sys.modules[_name]


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def ra():
    """
    Build a DocumentResearchAssistant via object.__new__ (bypasses __init__),
    then wire in fresh MagicMock instances for every component.
    """
    assistant = object.__new__(DocumentResearchAssistant)
    assistant.doc_store       = MagicMock()
    assistant.searcher        = MagicMock()
    assistant.reranker        = MagicMock()
    assistant.agent           = MagicMock()
    assistant.memory          = MagicMock()
    assistant.fact_store      = MagicMock()
    assistant.episode_store   = MagicMock()
    assistant.fact_extractor  = MagicMock()
    assistant._last_result       = None
    assistant._session_questions = 0
    assistant._session_start     = time.time()
    return assistant


# Helper: default AgenticRAG result dict
def _agent_result(answer="The answer.", sources=None, queries=None, steps=1):
    return {
        "answer":          answer,
        "sources":         sources or [],
        "queries_used":    queries or ["q"],
        "retrieval_steps": steps,
    }


# ---------------------------------------------------------------------------
# /ingest
# ---------------------------------------------------------------------------

class TestIngest:
    def test_calls_add_document_file_with_path(self, ra, capsys):
        ra.searcher.add_document_file.return_value = "doc_001"

        result = ra._handle_command("/ingest /data/report.pdf")

        ra.searcher.add_document_file.assert_called_once_with("/data/report.pdf")
        assert result is True

    def test_prints_basename_on_success(self, ra, capsys):
        ra.searcher.add_document_file.return_value = "doc_001"

        ra._handle_command("/ingest /data/report.pdf")

        assert "report.pdf" in capsys.readouterr().out

    def test_no_filepath_prints_usage_not_add(self, ra, capsys):
        result = ra._handle_command("/ingest")

        ra.searcher.add_document_file.assert_not_called()
        assert result is True
        assert "Usage" in capsys.readouterr().out

    def test_file_not_found_handled_gracefully(self, ra, capsys):
        ra.searcher.add_document_file.side_effect = FileNotFoundError

        result = ra._handle_command("/ingest /missing/file.pdf")

        # Must not propagate — just print an error and return True
        assert result is True
        assert "not found" in capsys.readouterr().out.lower()


# ---------------------------------------------------------------------------
# /documents
# ---------------------------------------------------------------------------

class TestDocuments:
    def test_shows_name_and_chunk_count(self, ra, capsys):
        ra.doc_store.list_documents.return_value = [
            {"document_name": "report.pdf", "chunk_count": 12},
            {"document_name": "notes.txt",  "chunk_count": 5},
        ]

        result = ra._handle_command("/documents")

        assert result is True
        out = capsys.readouterr().out
        assert "report.pdf" in out
        assert "notes.txt" in out
        assert "12" in out
        assert "5" in out

    def test_empty_list_prints_message(self, ra, capsys):
        ra.doc_store.list_documents.return_value = []

        ra._handle_command("/documents")

        assert "No documents" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# /search
# ---------------------------------------------------------------------------

class TestSearch:
    def test_calls_searcher_with_query_and_k(self, ra, capsys):
        chunk = MagicMock()
        chunk.document_name = "climate.pdf"
        chunk.content       = "Global temperatures have risen by 1.1 degrees."
        ra.searcher.search.return_value = [chunk]

        result = ra._handle_command("/search climate change")

        ra.searcher.search.assert_called_once_with("climate change", k=5)
        assert result is True

    def test_formats_results_with_document_name(self, ra, capsys):
        chunk = MagicMock()
        chunk.document_name = "climate.pdf"
        chunk.content       = "Global temperatures have risen by 1.1 degrees."
        ra.searcher.search.return_value = [chunk]

        ra._handle_command("/search climate change")

        assert "climate.pdf" in capsys.readouterr().out

    def test_no_query_prints_usage_not_search(self, ra, capsys):
        result = ra._handle_command("/search")

        ra.searcher.search.assert_not_called()
        assert result is True
        assert "Usage" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# /memory
# ---------------------------------------------------------------------------

class TestMemory:
    def test_shows_fact_count(self, ra, capsys):
        ra.fact_store.get_all_facts.return_value = [MagicMock(), MagicMock()]
        ra.fact_store.format_facts_for_prompt.return_value = "Fact 1\nFact 2"
        ra.memory.count.return_value = 42
        ra.episode_store.get_recent.return_value = []

        ra._handle_command("/memory")

        assert "Facts: 2" in capsys.readouterr().out

    def test_shows_memory_chunk_count(self, ra, capsys):
        ra.fact_store.get_all_facts.return_value = []
        ra.fact_store.format_facts_for_prompt.return_value = ""
        ra.memory.count.return_value = 42
        ra.episode_store.get_recent.return_value = []

        ra._handle_command("/memory")

        assert "42" in capsys.readouterr().out

    def test_returns_true(self, ra):
        ra.fact_store.get_all_facts.return_value = []
        ra.fact_store.format_facts_for_prompt.return_value = ""
        ra.memory.count.return_value = 0
        ra.episode_store.get_recent.return_value = []

        assert ra._handle_command("/memory") is True


# ---------------------------------------------------------------------------
# /sources
# ---------------------------------------------------------------------------

class TestSources:
    def test_shows_sources_from_last_result(self, ra, capsys):
        ra._last_result = {
            "sources":      ["doc_a.pdf", "doc_b.pdf"],
            "queries_used": ["climate", "temperature"],
        }

        result = ra._handle_command("/sources")

        assert result is True
        out = capsys.readouterr().out
        assert "doc_a.pdf" in out
        assert "doc_b.pdf" in out

    def test_no_previous_answer_prints_message(self, ra, capsys):
        ra._last_result = None

        ra._handle_command("/sources")

        assert "No previous answer" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# /help
# ---------------------------------------------------------------------------

class TestHelp:
    def test_prints_all_commands(self, ra, capsys):
        result = ra._handle_command("/help")

        assert result is True
        out = capsys.readouterr().out
        for cmd in ("/ingest", "/documents", "/search", "/memory", "/sources"):
            assert cmd in out


# ---------------------------------------------------------------------------
# answer() pipeline ordering
# ---------------------------------------------------------------------------

class TestAnswerOrdering:
    def test_augment_called_before_query(self, ra):
        call_order = []

        ra._augment_with_memory = MagicMock(
            side_effect=lambda q: call_order.append("augment") or ""
        )
        ra.agent.query = MagicMock(
            side_effect=lambda q: call_order.append("query") or _agent_result()
        )
        ra._save_research_findings = MagicMock()

        ra.answer("What is the sky?")

        assert call_order == ["augment", "query"]

    def test_save_called_after_query(self, ra):
        call_order = []
        r = _agent_result(answer="The sky is blue.")

        ra._augment_with_memory = MagicMock(return_value="")
        ra.agent.query = MagicMock(
            side_effect=lambda q: call_order.append("query") or r
        )
        ra._save_research_findings = MagicMock(
            side_effect=lambda *a: call_order.append("save")
        )

        ra.answer("What is the sky?")

        assert call_order == ["query", "save"]

    def test_save_called_with_correct_args(self, ra):
        r = _agent_result(answer="The sky is blue.")
        ra._augment_with_memory = MagicMock(return_value="")
        ra.agent.query = MagicMock(return_value=r)
        ra._save_research_findings = MagicMock()

        ra.answer("What is the sky?")

        ra._save_research_findings.assert_called_once_with(
            "What is the sky?", "The sky is blue.", []
        )


# ---------------------------------------------------------------------------
# _format_answer()
# ---------------------------------------------------------------------------

class TestFormatAnswer:
    def test_includes_sources_when_present(self, ra):
        out = ra._format_answer(_agent_result(
            answer="Blue.",
            sources=["sky.pdf", "optics.txt"],
        ))

        assert "SOURCES" in out
        assert "sky.pdf" in out
        assert "optics.txt" in out

    def test_no_sources_section_when_empty(self, ra):
        out = ra._format_answer(_agent_result(answer="Blue.", sources=[]))

        assert "SOURCES" not in out

    def test_low_confidence_for_not_found(self, ra):
        out = ra._format_answer(_agent_result(
            answer="The information was not found in the documents.",
        ))

        assert "CONFIDENCE: low" in out

    def test_low_confidence_for_dont_have(self, ra):
        out = ra._format_answer(_agent_result(
            answer="I don't have enough information about that.",
        ))

        assert "CONFIDENCE: low" in out

    def test_high_confidence_for_normal_answer(self, ra):
        out = ra._format_answer(_agent_result(
            answer="Photosynthesis converts light into chemical energy.",
            steps=1,
        ))

        assert "CONFIDENCE: high" in out

    def test_medium_confidence_for_many_steps(self, ra):
        out = ra._format_answer(_agent_result(
            answer="Photosynthesis converts light into energy.",
            steps=3,
        ))

        assert "CONFIDENCE: medium" in out


# ---------------------------------------------------------------------------
# run() loop behaviour
# ---------------------------------------------------------------------------

class TestRunLoop:
    def _setup_run(self, ra):
        """Stub the two list calls run() makes before entering the loop."""
        ra.doc_store.list_documents.return_value = []
        ra.fact_store.get_all_facts.return_value = []

    def test_non_command_routes_to_answer(self, ra, monkeypatch):
        self._setup_run(ra)
        inputs = iter(["What is AI?", "quit"])
        monkeypatch.setattr("builtins.input", lambda _: next(inputs))
        ra.answer = MagicMock(return_value="\nAn answer.\nCONFIDENCE: high\n")

        ra.run()

        ra.answer.assert_called_once_with("What is AI?")

    def test_quit_exits_loop_without_answering(self, ra, monkeypatch, capsys):
        self._setup_run(ra)
        monkeypatch.setattr("builtins.input", lambda _: "quit")
        ra.answer = MagicMock()

        ra.run()

        ra.answer.assert_not_called()
        assert "Session:" in capsys.readouterr().out

    def test_exit_exits_loop_without_answering(self, ra, monkeypatch):
        self._setup_run(ra)
        monkeypatch.setattr("builtins.input", lambda _: "exit")
        ra.answer = MagicMock()

        ra.run()

        ra.answer.assert_not_called()

    def test_empty_input_is_ignored(self, ra, monkeypatch):
        self._setup_run(ra)
        inputs = iter(["", "   ", "quit"])
        monkeypatch.setattr("builtins.input", lambda _: next(inputs))
        ra.answer = MagicMock()

        ra.run()

        ra.answer.assert_not_called()

    def test_eof_exits_cleanly(self, ra, monkeypatch, capsys):
        self._setup_run(ra)
        monkeypatch.setattr("builtins.input", MagicMock(side_effect=EOFError))

        ra.run()  # must not raise

        assert "Goodbye" in capsys.readouterr().out
