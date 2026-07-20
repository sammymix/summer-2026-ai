"""
tests/test_personal_assistant.py

Unit tests for week6-memory/capstone/assistant.py (PersonalAssistant).
All stores, extractors, and agent calls are mocked — no ChromaDB,
no sentence-transformers, no network calls.
"""
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

# ── path setup (mirrors assistant.py) ─────────────────────────────────────
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory", "capstone"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week2-streaming"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week5-agents"))

# ── stub heavy deps BEFORE importing assistant ─────────────────────────────
# Prevents ChromaDB / sentence-transformers / Anthropic SDK from loading.
# Track which stubs WE added so we can remove them afterward — stubs that
# persist in sys.modules across test files contaminate other tests (e.g.
# test_memory_agent.py gets a MagicMock instead of the real MemoryAgent).
_STUB_MODULES = (
    "memory_store", "episode_store", "fact_store",
    "fact_extractor", "memory_agent", "embeddings",
    "chromadb", "sentence_transformers",
)
_stubs_added: list[str] = []
for _m in _STUB_MODULES:
    if _m not in sys.modules:
        sys.modules[_m] = MagicMock()
        _stubs_added.append(_m)

from assistant import PersonalAssistant  # noqa: E402

# Remove the stubs we injected — assistant.py has already captured its
# references, so the stubs are no longer needed and should not shadow the
# real modules for test files collected later in the same pytest session.
for _m in _stubs_added:
    sys.modules.pop(_m, None)


# ── fixture helpers ────────────────────────────────────────────────────────

def _make_assistant(tmp_path):
    """Return (pa, mock_ms, mock_es, mock_fs, mock_fe, mock_ma)."""
    mock_ms = MagicMock(name="MemoryStore")
    mock_es = MagicMock(name="EpisodeStore")
    mock_fs = MagicMock(name="FactStore")
    mock_fe = MagicMock(name="FactExtractor")
    mock_ma = MagicMock(name="MemoryAgent")

    with patch("assistant.MemoryStore",   return_value=mock_ms), \
         patch("assistant.EpisodeStore",  return_value=mock_es), \
         patch("assistant.FactStore",     return_value=mock_fs), \
         patch("assistant.FactExtractor", return_value=mock_fe), \
         patch("assistant.MemoryAgent",   return_value=mock_ma):
        pa = PersonalAssistant(data_dir=str(tmp_path))

    return pa, mock_ms, mock_es, mock_fs, mock_fe, mock_ma


@pytest.fixture
def all_mocks(tmp_path):
    return _make_assistant(tmp_path)


# ── /memory ───────────────────────────────────────────────────────────────

class TestMemoryCommand:
    def test_prints_header(self, all_mocks, capsys):
        pa, ms, es, fs, *_ = all_mocks
        fs.get_all_facts.return_value = []
        es.get_recent.return_value = []
        ms.count.return_value = 0
        pa.chat("/memory")
        assert "MEMORY STATE" in capsys.readouterr().out

    def test_prints_fact_count(self, all_mocks, capsys):
        pa, ms, es, fs, *_ = all_mocks
        fs.get_all_facts.return_value = [MagicMock(), MagicMock()]
        fs.format_facts_for_prompt.return_value = "entity.attr = value"
        es.get_recent.return_value = []
        ms.count.return_value = 0
        pa.chat("/memory")
        assert "FACTS (2 stored)" in capsys.readouterr().out

    def test_prints_none_when_no_facts(self, all_mocks, capsys):
        pa, ms, es, fs, *_ = all_mocks
        fs.get_all_facts.return_value = []
        es.get_recent.return_value = []
        ms.count.return_value = 0
        pa.chat("/memory")
        assert "(none)" in capsys.readouterr().out

    def test_prints_episode_count(self, all_mocks, capsys):
        pa, ms, es, fs, *_ = all_mocks
        fs.get_all_facts.return_value = []
        es.get_recent.return_value = [MagicMock()]
        es.format_episodes_for_prompt.return_value = "Episode 1"
        ms.count.return_value = 0
        pa.chat("/memory")
        assert "RECENT EPISODES (1)" in capsys.readouterr().out

    def test_prints_semantic_chunk_count(self, all_mocks, capsys):
        pa, ms, es, fs, *_ = all_mocks
        fs.get_all_facts.return_value = []
        es.get_recent.return_value = []
        ms.count.return_value = 7
        pa.chat("/memory")
        assert "7 chunks" in capsys.readouterr().out

    def test_returns_none(self, all_mocks):
        pa, ms, es, fs, *_ = all_mocks
        fs.get_all_facts.return_value = []
        es.get_recent.return_value = []
        ms.count.return_value = 0
        assert pa.chat("/memory") is None


# ── /remember ─────────────────────────────────────────────────────────────

class TestRememberCommand:
    def test_saves_to_memory_store(self, all_mocks):
        pa, ms, *_ = all_mocks
        pa.chat("/remember My project uses PostgreSQL")
        ms.save.assert_called_once()
        assert "PostgreSQL" in ms.save.call_args[0][0]

    def test_calls_fact_extractor_with_text_and_store(self, all_mocks):
        pa, ms, es, fs, fe, *_ = all_mocks
        pa.chat("/remember I prefer dark mode")
        fe.extract_and_save.assert_called_once()
        args = fe.extract_and_save.call_args[0]
        assert "dark mode" in args[0]
        assert args[1] is fs

    def test_prints_confirmation(self, all_mocks, capsys):
        pa, *_ = all_mocks
        pa.chat("/remember coffee every morning")
        assert "coffee every morning" in capsys.readouterr().out

    def test_missing_text_prints_usage(self, all_mocks, capsys):
        pa, ms, *_ = all_mocks
        pa.chat("/remember")
        assert "Usage:" in capsys.readouterr().out
        ms.save.assert_not_called()

    def test_returns_none(self, all_mocks):
        pa, *_ = all_mocks
        assert pa.chat("/remember something") is None


# ── /forget ───────────────────────────────────────────────────────────────

class TestForgetCommand:
    def _mock_fact(self, entity="user", attribute="name", value="Samuel"):
        f = MagicMock()
        f.entity = entity
        f.attribute = attribute
        f.value = value
        return f

    def test_saves_tombstone_with_deleted_value(self, all_mocks):
        pa, ms, es, fs, *_ = all_mocks
        fs.search_by_entity_attribute.return_value = [self._mock_fact()]
        with patch("assistant.Fact") as MockFact:
            pa.chat("/forget user name")
        kwargs = MockFact.call_args.kwargs
        assert kwargs["value"] == "[deleted]"
        assert kwargs["entity"] == "user"
        assert kwargs["attribute"] == "name"
        assert kwargs["source"] == "user_forget"

    def test_calls_save_fact_with_tombstone(self, all_mocks):
        pa, ms, es, fs, *_ = all_mocks
        fs.search_by_entity_attribute.return_value = [self._mock_fact()]
        tombstone = MagicMock()
        with patch("assistant.Fact", return_value=tombstone):
            pa.chat("/forget user name")
        fs.save_fact.assert_called_once_with(tombstone)

    def test_prints_previous_value(self, all_mocks, capsys):
        pa, ms, es, fs, *_ = all_mocks
        fs.search_by_entity_attribute.return_value = [self._mock_fact(value="Samuel")]
        with patch("assistant.Fact"):
            pa.chat("/forget user name")
        assert "Samuel" in capsys.readouterr().out

    def test_missing_attribute_arg_prints_usage(self, all_mocks, capsys):
        pa, ms, es, fs, *_ = all_mocks
        pa.chat("/forget user")
        assert "Usage:" in capsys.readouterr().out
        fs.save_fact.assert_not_called()

    def test_no_matching_fact_prints_message(self, all_mocks, capsys):
        pa, ms, es, fs, *_ = all_mocks
        fs.search_by_entity_attribute.return_value = []
        pa.chat("/forget user city")
        assert "No fact found" in capsys.readouterr().out
        fs.save_fact.assert_not_called()

    def test_returns_none(self, all_mocks):
        pa, ms, es, fs, *_ = all_mocks
        fs.search_by_entity_attribute.return_value = [self._mock_fact()]
        with patch("assistant.Fact"):
            result = pa.chat("/forget user name")
        assert result is None


# ── /clear ────────────────────────────────────────────────────────────────

class TestClearCommand:
    def test_clears_all_stores_on_yes(self, all_mocks, monkeypatch):
        pa, ms, es, fs, *_ = all_mocks
        fs._collection.get.return_value = {"ids": ["f1", "f2"]}
        es._collection.get.return_value = {"ids": ["e1"]}
        monkeypatch.setattr("builtins.input", lambda: "yes")
        pa.chat("/clear")
        ms.clear.assert_called_once()
        fs._collection.delete.assert_called_once_with(ids=["f1", "f2"])
        es._collection.delete.assert_called_once_with(ids=["e1"])

    def test_prints_cleared_on_yes(self, all_mocks, monkeypatch, capsys):
        pa, ms, es, fs, *_ = all_mocks
        fs._collection.get.return_value = {"ids": []}
        es._collection.get.return_value = {"ids": []}
        monkeypatch.setattr("builtins.input", lambda: "yes")
        pa.chat("/clear")
        assert "cleared" in capsys.readouterr().out.lower()

    def test_cancelled_on_no(self, all_mocks, monkeypatch, capsys):
        pa, ms, *_ = all_mocks
        monkeypatch.setattr("builtins.input", lambda: "no")
        pa.chat("/clear")
        ms.clear.assert_not_called()
        assert "Cancelled" in capsys.readouterr().out

    def test_cancelled_on_eof(self, all_mocks, monkeypatch, capsys):
        pa, ms, *_ = all_mocks
        def raise_eof(): raise EOFError
        monkeypatch.setattr("builtins.input", raise_eof)
        pa.chat("/clear")          # must not propagate
        ms.clear.assert_not_called()

    def test_skips_delete_when_no_ids(self, all_mocks, monkeypatch):
        pa, ms, es, fs, *_ = all_mocks
        fs._collection.get.return_value = {"ids": []}
        es._collection.get.return_value = {"ids": []}
        monkeypatch.setattr("builtins.input", lambda: "yes")
        pa.chat("/clear")
        fs._collection.delete.assert_not_called()
        es._collection.delete.assert_not_called()

    def test_returns_none(self, all_mocks, monkeypatch):
        pa, *_ = all_mocks
        monkeypatch.setattr("builtins.input", lambda: "no")
        assert pa.chat("/clear") is None


# ── /stats ────────────────────────────────────────────────────────────────

class TestStatsCommand:
    def test_shows_correct_counts(self, all_mocks, capsys):
        pa, ms, es, fs, *_ = all_mocks
        fs._collection.count.return_value = 12
        ms.count.return_value = 5
        es._collection.count.return_value = 3
        pa.chat("/stats")
        out = capsys.readouterr().out
        assert "12" in out
        assert "5"  in out
        assert "3"  in out

    def test_prints_labels(self, all_mocks, capsys):
        pa, ms, es, fs, *_ = all_mocks
        fs._collection.count.return_value = 0
        ms.count.return_value = 0
        es._collection.count.return_value = 0
        pa.chat("/stats")
        out = capsys.readouterr().out
        assert "Facts"    in out
        assert "Episodes" in out

    def test_returns_none(self, all_mocks):
        pa, ms, es, fs, *_ = all_mocks
        fs._collection.count.return_value = 0
        ms.count.return_value = 0
        es._collection.count.return_value = 0
        assert pa.chat("/stats") is None


# ── /help ─────────────────────────────────────────────────────────────────

class TestHelpCommand:
    def test_lists_all_commands(self, all_mocks, capsys):
        pa = all_mocks[0]
        pa.chat("/help")
        out = capsys.readouterr().out
        for cmd in ("/memory", "/remember", "/forget", "/clear",
                    "/stats", "/help", "quit"):
            assert cmd in out, f"Expected {cmd!r} in /help output"

    def test_returns_none(self, all_mocks):
        assert all_mocks[0].chat("/help") is None


# ── non-command input → memory_agent.run() ────────────────────────────────

class TestNonCommandInput:
    def test_calls_memory_agent_run(self, all_mocks):
        pa, ms, es, fs, fe, ma = all_mocks
        ma.run.return_value = "42"
        pa.chat("What is the meaning of life?")
        ma.run.assert_called_once_with("What is the meaning of life?")

    def test_returns_agent_response(self, all_mocks):
        pa, ms, es, fs, fe, ma = all_mocks
        ma.run.return_value = "Deep Thought says: 42"
        assert pa.chat("question") == "Deep Thought says: 42"

    def test_does_not_touch_stores_directly(self, all_mocks):
        pa, ms, es, fs, fe, ma = all_mocks
        ma.run.return_value = "ok"
        pa.chat("Tell me something")
        ms.save.assert_not_called()
        fs.save_fact.assert_not_called()


# ── unknown command ───────────────────────────────────────────────────────

class TestUnknownCommand:
    def test_prints_unknown_command_name(self, all_mocks, capsys):
        pa = all_mocks[0]
        pa.chat("/badcmd")
        out = capsys.readouterr().out
        assert "Unknown command" in out
        assert "/badcmd" in out

    def test_mentions_help(self, all_mocks, capsys):
        pa = all_mocks[0]
        pa.chat("/oops")
        assert "/help" in capsys.readouterr().out

    def test_returns_none(self, all_mocks):
        assert all_mocks[0].chat("/badcmd") is None

    def test_does_not_call_agent(self, all_mocks):
        pa, ms, es, fs, fe, ma = all_mocks
        pa.chat("/badcmd")
        ma.run.assert_not_called()


# ── empty input ───────────────────────────────────────────────────────────

class TestEmptyInput:
    def test_run_skips_empty_string(self, all_mocks, monkeypatch):
        """run() filters '' before calling chat(); agent must never be called."""
        pa, ms, es, fs, fe, ma = all_mocks
        fs.get_all_facts.return_value = []
        es._collection.count.return_value = 0
        inputs = iter(["", "exit"])
        monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
        pa.run()
        ma.run.assert_not_called()

    def test_chat_empty_routes_to_agent_not_command(self, all_mocks):
        """chat() doesn't filter; empty string reaches agent (run() guards it)."""
        pa, ms, es, fs, fe, ma = all_mocks
        ma.run.return_value = ""
        pa.chat("")
        ma.run.assert_called_once_with("")


# ── quit / exit ───────────────────────────────────────────────────────────

class TestSessionEnd:
    def _run_with(self, pa, monkeypatch, *cmds):
        pa.fact_store.get_all_facts.return_value = []
        pa.episode_store._collection.count.return_value = 0
        it = iter(cmds)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(it))
        pa.run()

    def test_quit_ends_loop(self, all_mocks, monkeypatch, capsys):
        pa = all_mocks[0]
        self._run_with(pa, monkeypatch, "quit")
        assert "Goodbye" in capsys.readouterr().out

    def test_exit_ends_loop(self, all_mocks, monkeypatch, capsys):
        pa = all_mocks[0]
        self._run_with(pa, monkeypatch, "exit")
        assert "Goodbye" in capsys.readouterr().out

    def test_eof_ends_loop(self, all_mocks, monkeypatch, capsys):
        pa = all_mocks[0]
        pa.fact_store.get_all_facts.return_value = []
        pa.episode_store._collection.count.return_value = 0
        def raise_eof(prompt=""): raise EOFError
        monkeypatch.setattr("builtins.input", raise_eof)
        pa.run()   # must not propagate
        assert "Goodbye" in capsys.readouterr().out

    def test_quit_does_not_call_agent(self, all_mocks, monkeypatch):
        pa, ms, es, fs, fe, ma = all_mocks
        self._run_with(pa, monkeypatch, "quit")
        ma.run.assert_not_called()
