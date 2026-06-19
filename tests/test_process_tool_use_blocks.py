"""
Tests for modules/tool_assistant._process_tool_use_blocks

No real API calls — all content blocks are SimpleNamespace fakes.

Run with:
    pytest tests/test_process_tool_use_blocks.py -v
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.tool_assistant import _process_tool_use_blocks


# ── Helpers ───────────────────────────────────────────────────────────────────

def tool_block(name: str, block_id: str, **inputs) -> SimpleNamespace:
    """Construct a fake tool_use content block."""
    return SimpleNamespace(type="tool_use", name=name, id=block_id, input=inputs)


def text_block(text: str = "thinking...") -> SimpleNamespace:
    """Construct a fake text content block (should be skipped)."""
    return SimpleNamespace(type="text", text=text)


def always_ok(**kwargs) -> str:
    """Stub tool that records its call and returns 'ok'."""
    return "ok"


def always_error(**kwargs) -> str:
    """Stub tool that returns an error string (never raises)."""
    return "Error: something went wrong"


def capture_args(**kwargs) -> str:
    """Stub tool that returns a repr of its kwargs for inspection."""
    return repr(kwargs)


# ── Output shape ──────────────────────────────────────────────────────────────

class TestOutputShape:
    def test_returns_list(self):
        result = _process_tool_use_blocks([], {})
        assert isinstance(result, list)

    def test_empty_input_returns_empty_list(self):
        assert _process_tool_use_blocks([], {}) == []

    def test_each_result_has_three_keys(self):
        blocks = [tool_block("t", "tu_1")]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert set(results[0].keys()) == {"type", "tool_use_id", "content"}

    def test_type_field_is_tool_result(self):
        blocks = [tool_block("t", "tu_1")]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert results[0]["type"] == "tool_result"

    def test_result_is_not_a_history_turn(self):
        """Caller wraps; the returned dicts must not have a 'role' key."""
        blocks = [tool_block("t", "tu_1")]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert "role" not in results[0]


# ── tool_use_id passthrough ───────────────────────────────────────────────────

class TestToolUseIdPassthrough:
    def test_id_copied_from_block(self):
        blocks = [tool_block("t", "tu_abc123")]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert results[0]["tool_use_id"] == "tu_abc123"

    def test_each_result_preserves_its_own_id(self):
        blocks = [tool_block("t", "tu_1"), tool_block("t", "tu_2")]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert results[0]["tool_use_id"] == "tu_1"
        assert results[1]["tool_use_id"] == "tu_2"


# ── Tool dispatch ─────────────────────────────────────────────────────────────

class TestToolDispatch:
    def test_dispatches_to_correct_function(self):
        called = {}

        def my_tool(**kwargs):
            called["hit"] = True
            return "done"

        _process_tool_use_blocks([tool_block("my_tool", "tu_1")], {"my_tool": my_tool})
        assert called.get("hit") is True

    def test_kwargs_forwarded_from_block_input(self):
        blocks = [tool_block("capture", "tu_1", x=10, y=20)]
        results = _process_tool_use_blocks(blocks, {"capture": capture_args})
        assert "'x': 10" in results[0]["content"]
        assert "'y': 20" in results[0]["content"]

    def test_tool_return_value_is_content(self):
        blocks = [tool_block("t", "tu_1")]
        results = _process_tool_use_blocks(blocks, {"t": lambda **_: "hello"})
        assert results[0]["content"] == "hello"

    def test_different_tools_dispatched_independently(self):
        blocks = [
            tool_block("add_one", "tu_1", n=5),
            tool_block("double", "tu_2", n=3),
        ]
        fns = {
            "add_one": lambda n: str(n + 1),
            "double":  lambda n: str(n * 2),
        }
        results = _process_tool_use_blocks(blocks, fns)
        assert results[0]["content"] == "6"
        assert results[1]["content"] == "6"


# ── Multiple blocks ───────────────────────────────────────────────────────────

class TestMultipleBlocks:
    def test_one_result_per_tool_use_block(self):
        blocks = [tool_block("t", f"tu_{i}") for i in range(3)]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert len(results) == 3

    def test_order_preserved(self):
        blocks = [
            tool_block("t", "tu_1"),
            tool_block("t", "tu_2"),
            tool_block("t", "tu_3"),
        ]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert [r["tool_use_id"] for r in results] == ["tu_1", "tu_2", "tu_3"]


# ── Non-tool_use blocks are skipped ──────────────────────────────────────────

class TestNonToolUseBlocksSkipped:
    def test_text_block_alone_returns_empty(self):
        assert _process_tool_use_blocks([text_block()], {"t": always_ok}) == []

    def test_text_block_before_tool_use_is_skipped(self):
        blocks = [text_block(), tool_block("t", "tu_1")]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert len(results) == 1
        assert results[0]["tool_use_id"] == "tu_1"

    def test_text_block_between_tool_uses_is_skipped(self):
        blocks = [
            tool_block("t", "tu_1"),
            text_block(),
            tool_block("t", "tu_2"),
        ]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert len(results) == 2
        assert [r["tool_use_id"] for r in results] == ["tu_1", "tu_2"]

    def test_mixed_content_produces_only_tool_results(self):
        blocks = [text_block(), tool_block("t", "tu_1"), text_block()]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert all(r["type"] == "tool_result" for r in results)


# ── Unknown tool ──────────────────────────────────────────────────────────────

class TestUnknownTool:
    def test_unknown_tool_returns_error_string(self):
        blocks = [tool_block("no_such_tool", "tu_1")]
        results = _process_tool_use_blocks(blocks, {})
        assert results[0]["content"].startswith("Error: unknown tool")

    def test_unknown_tool_name_appears_in_error(self):
        blocks = [tool_block("ghost", "tu_1")]
        results = _process_tool_use_blocks(blocks, {})
        assert "ghost" in results[0]["content"]

    def test_unknown_tool_does_not_raise(self):
        blocks = [tool_block("no_such_tool", "tu_1")]
        _process_tool_use_blocks(blocks, {})   # must not raise

    def test_unknown_tool_id_still_preserved(self):
        blocks = [tool_block("no_such_tool", "tu_xyz")]
        results = _process_tool_use_blocks(blocks, {})
        assert results[0]["tool_use_id"] == "tu_xyz"

    def test_unknown_tool_does_not_block_subsequent_known_tools(self):
        blocks = [
            tool_block("ghost", "tu_1"),
            tool_block("t", "tu_2"),
        ]
        results = _process_tool_use_blocks(blocks, {"t": always_ok})
        assert len(results) == 2
        assert results[0]["content"].startswith("Error:")
        assert results[1]["content"] == "ok"


# ── Tool returns error string (never raises) ──────────────────────────────────

class TestToolErrorString:
    def test_error_string_passed_through_as_content(self):
        blocks = [tool_block("bad", "tu_1")]
        results = _process_tool_use_blocks(blocks, {"bad": always_error})
        assert results[0]["content"] == "Error: something went wrong"

    def test_error_content_is_a_string(self):
        blocks = [tool_block("bad", "tu_1")]
        results = _process_tool_use_blocks(blocks, {"bad": always_error})
        assert isinstance(results[0]["content"], str)
