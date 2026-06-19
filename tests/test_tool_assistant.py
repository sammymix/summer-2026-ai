"""
Tests for modules/tool_assistant

No real API calls anywhere. All APIClient interactions are mocked.
Pure tool functions are tested directly; run_conversation and
extract_structured use a MagicMock client whose complete_with_tools
is configured with pre-built SimpleNamespace response objects.

Run with:
    pytest tests/test_tool_assistant.py -v
"""

import re
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.tool_assistant import (
    _process_tool_use_blocks,
    calculate,
    extract_structured,
    get_current_time,
    get_file_size,
    read_file,
    run_conversation,
    word_count,
)


# ── Shared helpers ────────────────────────────────────────────────────────────

def make_response(stop_reason: str, content: list,
                  input_tokens: int = 10, output_tokens: int = 5):
    """Build a fake Claude response object."""
    r = MagicMock()
    r.stop_reason = stop_reason
    r.content = content
    r.usage.input_tokens = input_tokens
    r.usage.output_tokens = output_tokens
    return r


def tool_block(name: str, block_id: str, **inputs) -> SimpleNamespace:
    """Fake tool_use content block."""
    return SimpleNamespace(type="tool_use", name=name, id=block_id, input=inputs)


def text_block(text: str = "Final answer.") -> SimpleNamespace:
    """Fake text content block (has .text, no .input)."""
    return SimpleNamespace(type="text", text=text)


def mock_client(*responses):
    """MagicMock client whose complete_with_tools returns responses in order."""
    client = MagicMock()
    client.complete_with_tools.side_effect = list(responses)
    return client


# ── TestGetCurrentTime ────────────────────────────────────────────────────────

class TestGetCurrentTime:
    def test_valid_timezone_returns_string(self):
        result = get_current_time("UTC")
        assert isinstance(result, str)
        assert not result.startswith("Error:")

    def test_utc_contains_utc_abbreviation(self):
        result = get_current_time("UTC")
        assert "UTC" in result

    def test_chicago_contains_cst_or_cdt(self):
        # Abbreviation changes by season; accept either.
        result = get_current_time("America/Chicago")
        assert "CST" in result or "CDT" in result

    def test_result_matches_datetime_format(self):
        # Format: YYYY-MM-DD HH:MM:SS TZ
        result = get_current_time("UTC")
        assert re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \w+", result)

    def test_invalid_timezone_returns_error_string(self):
        result = get_current_time("Not/AZone")
        assert result.startswith("Error:")

    def test_invalid_timezone_does_not_raise(self):
        get_current_time("Fake/Timezone")  # must not raise


# ── TestCalculate ─────────────────────────────────────────────────────────────

class TestCalculate:
    # Basic arithmetic
    def test_addition(self):
        assert calculate("2+2") == "4"

    def test_multiplication(self):
        assert calculate("10*5") == "50"

    def test_division_returns_float_string(self):
        # Python truediv always returns float
        assert calculate("100/4") == "25.0"

    def test_order_of_operations(self):
        # 2 + (3*4) = 14, not (2+3)*4 = 20
        assert calculate("2+3*4") == "14"

    def test_parentheses_override_precedence(self):
        assert calculate("(2+3)*4") == "20"

    def test_exponentiation(self):
        assert calculate("2**8") == "256"

    def test_division_by_zero_returns_error_string(self):
        result = calculate("10/0")
        assert result.startswith("Error:")
        assert "zero" in result.lower()

    def test_exponent_cap_returns_error_string(self):
        result = calculate("2**1001")
        assert result.startswith("Error:")
        assert "1001" in result

    # Adversarial — these guard against code execution via the AST evaluator.
    # If any of these return a value instead of an error, the sandbox is broken.
    def test_adversarial_import(self):
        result = calculate("__import__('os').system('echo test')")
        assert result.startswith("Error:")
        assert "Disallowed" in result

    def test_adversarial_dunder_class(self):
        result = calculate("(1).__class__")
        assert result.startswith("Error:")
        assert "Disallowed" in result

    def test_adversarial_exec(self):
        result = calculate("exec('1')")
        assert result.startswith("Error:")
        assert "Disallowed" in result

    def test_adversarial_open(self):
        result = calculate("open('/etc/passwd')")
        assert result.startswith("Error:")
        assert "Disallowed" in result

    def test_adversarial_never_returns_non_string(self):
        # Belt-and-suspenders: result must always be a str, never a live object.
        for expr in [
            "__import__('os')",
            "(1).__class__",
            "exec('1')",
            "open('/etc/passwd')",
        ]:
            assert isinstance(calculate(expr), str)


# ── TestReadFile ──────────────────────────────────────────────────────────────

class TestReadFile:
    def test_existing_file_returns_contents(self, tmp_path):
        (tmp_path / "hello.txt").write_text("hello world")
        assert read_file("hello.txt", sandbox_dir=tmp_path) == "hello world"

    def test_nonexistent_file_returns_error_string(self, tmp_path):
        result = read_file("missing.txt", sandbox_dir=tmp_path)
        assert result.startswith("Error:")
        assert "not found" in result

    def test_nonexistent_file_does_not_raise(self, tmp_path):
        read_file("missing.txt", sandbox_dir=tmp_path)  # must not raise

    def test_path_traversal_returns_error_string(self, tmp_path):
        # Create a file above the sandbox to confirm it is not read.
        outside = tmp_path.parent / "secret.txt"
        outside.write_text("secret")
        result = read_file("../secret.txt", sandbox_dir=tmp_path)
        assert result.startswith("Error:")
        assert "access denied" in result

    def test_path_traversal_does_not_read_outside_content(self, tmp_path):
        outside = tmp_path.parent / "secret.txt"
        outside.write_text("secret content")
        result = read_file("../secret.txt", sandbox_dir=tmp_path)
        assert "secret content" not in result

    def test_absolute_path_returns_error_string(self, tmp_path):
        result = read_file("/etc/passwd", sandbox_dir=tmp_path)
        assert result.startswith("Error:")
        assert "access denied" in result

    def test_file_over_10kb_returns_error_string(self, tmp_path):
        (tmp_path / "big.txt").write_bytes(b"x" * 10_241)
        result = read_file("big.txt", sandbox_dir=tmp_path)
        assert result.startswith("Error:")
        assert "too large" in result


# ── TestGetFileSize ───────────────────────────────────────────────────────────

class TestGetFileSize:
    def test_existing_file_returns_human_readable_size(self, tmp_path):
        (tmp_path / "small.txt").write_bytes(b"x" * 500)
        result = get_file_size("small.txt", sandbox_dir=tmp_path)
        assert "500 B" in result

    def test_kilobyte_file_returns_kb(self, tmp_path):
        (tmp_path / "medium.txt").write_bytes(b"x" * 2048)
        result = get_file_size("medium.txt", sandbox_dir=tmp_path)
        assert "KB" in result

    def test_nonexistent_file_returns_error_string(self, tmp_path):
        result = get_file_size("missing.txt", sandbox_dir=tmp_path)
        assert result.startswith("Error:")
        assert "not found" in result

    def test_path_traversal_returns_error_string(self, tmp_path):
        result = get_file_size("../escape.txt", sandbox_dir=tmp_path)
        assert result.startswith("Error:")
        assert "access denied" in result


# ── TestWordCount ─────────────────────────────────────────────────────────────

class TestWordCount:
    def test_two_words(self):
        assert "2 words" in word_count("hello world")

    def test_empty_string_zero_words(self):
        assert "0 words" in word_count("")

    def test_single_word(self):
        assert "1 words" in word_count("hello")

    def test_character_count_included(self):
        result = word_count("hello world")
        assert "11 characters" in result


# ── TestProcessToolUseBlocks ──────────────────────────────────────────────────

class TestProcessToolUseBlocks:
    def test_single_block_returns_one_result(self):
        blocks = [tool_block("calculate", "tu_1", expression="2+2")]
        results = _process_tool_use_blocks(blocks, {"calculate": calculate})
        assert len(results) == 1
        assert results[0]["tool_use_id"] == "tu_1"
        assert results[0]["content"] == "4"

    def test_multiple_blocks_all_in_one_list(self):
        # Per Day 2 "one message" rule: parallel results go in a single list.
        blocks = [
            tool_block("calculate", "tu_1", expression="2+2"),
            tool_block("word_count", "tu_2", text="hello world"),
        ]
        fns = {"calculate": calculate, "word_count": word_count}
        results = _process_tool_use_blocks(blocks, fns)
        assert len(results) == 2
        assert results[0]["tool_use_id"] == "tu_1"
        assert results[1]["tool_use_id"] == "tu_2"

    def test_unknown_tool_returns_error_content_does_not_crash(self):
        blocks = [tool_block("ghost", "tu_1")]
        results = _process_tool_use_blocks(blocks, {})
        assert len(results) == 1
        assert "Error" in results[0]["content"]

    def test_text_block_alongside_tool_use_is_ignored(self):
        blocks = [text_block("thinking..."), tool_block("calculate", "tu_1", expression="3*3")]
        results = _process_tool_use_blocks(blocks, {"calculate": calculate})
        assert len(results) == 1
        assert results[0]["content"] == "9"

    def test_empty_content_returns_empty_list(self):
        assert _process_tool_use_blocks([], {}) == []


# ── TestRunConversationLoop ───────────────────────────────────────────────────

class TestRunConversationLoop:
    def test_end_turn_immediately_returns_final_text(self):
        resp = make_response("end_turn", [text_block("Paris.")])
        text, _ = run_conversation(
            mock_client(resp), "What's the capital of France?",
            [], [{"name": "calculate"}], {})
        assert text == "Paris."

    def test_end_turn_immediately_calls_api_once(self):
        resp = make_response("end_turn", [text_block("Paris.")])
        client = mock_client(resp)
        run_conversation(client, "hi", [], [], {})
        assert client.complete_with_tools.call_count == 1

    def test_one_tool_round_executes_tool_and_returns_final_text(self):
        tool_resp = make_response("tool_use",
                                  [tool_block("calculate", "tu_1", expression="6*7")])
        final_resp = make_response("end_turn", [text_block("The answer is 42.")])
        text, _ = run_conversation(
            mock_client(tool_resp, final_resp), "What is 6*7?",
            [], [{"name": "calculate"}], {"calculate": calculate})
        assert text == "The answer is 42."

    def test_one_tool_round_calls_api_twice(self):
        tool_resp = make_response("tool_use",
                                  [tool_block("calculate", "tu_1", expression="1+1")])
        final_resp = make_response("end_turn", [text_block("2.")])
        client = mock_client(tool_resp, final_resp)
        run_conversation(client, "hi", [], [], {"calculate": calculate})
        assert client.complete_with_tools.call_count == 2

    def test_one_tool_round_history_has_four_turns(self):
        # user | asst(tool_use) | user(tool_result) | asst(final)
        tool_resp = make_response("tool_use",
                                  [tool_block("calculate", "tu_1", expression="2+2")])
        final_resp = make_response("end_turn", [text_block("4.")])
        _, history = run_conversation(
            mock_client(tool_resp, final_resp), "What is 2+2?",
            [], [], {"calculate": calculate})
        assert len(history) == 4
        assert history[0]["role"] == "user"
        assert history[1]["role"] == "assistant"
        assert history[2]["role"] == "user"
        assert history[3]["role"] == "assistant"

    def test_tool_result_sent_back_with_computed_value(self):
        # history[-2] is the tool_result user turn; history[-1] is the final asst turn.
        # Verifies the loop actually ran the tool and put the result in history.
        tool_resp = make_response("tool_use",
                                  [tool_block("calculate", "tu_1", expression="3+3")])
        final_resp = make_response("end_turn", [text_block("6.")])
        _, history = run_conversation(
            mock_client(tool_resp, final_resp), "hi", [], [], {"calculate": calculate})
        tool_result_turn = history[-2]
        assert tool_result_turn["role"] == "user"
        assert tool_result_turn["content"][0]["type"] == "tool_result"
        assert tool_result_turn["content"][0]["content"] == "6"

    def test_two_tool_rounds_calls_api_three_times(self):
        r1 = make_response("tool_use", [tool_block("calculate", "tu_1", expression="1+1")])
        r2 = make_response("tool_use", [tool_block("calculate", "tu_2", expression="2+2")])
        r3 = make_response("end_turn", [text_block("Done.")])
        client = mock_client(r1, r2, r3)
        run_conversation(client, "hi", [], [], {"calculate": calculate})
        assert client.complete_with_tools.call_count == 3

    def test_two_tool_rounds_history_has_six_turns(self):
        # user | asst | user | asst | user | asst
        r1 = make_response("tool_use", [tool_block("calculate", "tu_1", expression="1+1")])
        r2 = make_response("tool_use", [tool_block("calculate", "tu_2", expression="2+2")])
        r3 = make_response("end_turn", [text_block("Done.")])
        _, history = run_conversation(
            mock_client(r1, r2, r3), "hi", [], [], {"calculate": calculate})
        assert len(history) == 6

    def test_input_history_is_not_mutated(self):
        prior = [{"role": "user", "content": "earlier message"}]
        resp = make_response("end_turn", [text_block("ok.")])
        run_conversation(mock_client(resp), "new message", prior, [], {})
        assert len(prior) == 1

    def test_prior_history_included_in_updated_history(self):
        prior = [{"role": "user", "content": "context"}]
        resp = make_response("end_turn", [text_block("ok.")])
        _, history = run_conversation(mock_client(resp), "hi", prior, [], {})
        assert history[0] == {"role": "user", "content": "context"}


# ── TestExtractStructured ─────────────────────────────────────────────────────

_DUMMY_TOOL = {
    "name": "record_job",
    "description": "Extract job data.",
    "input_schema": {
        "type": "object",
        "properties": {
            "company": {"type": "string"},
            "role": {"type": "string"},
        },
        "required": ["company", "role"],
    },
}


class TestExtractStructured:
    def test_returns_content_block_input_dict(self):
        extracted = {"company": "Acme", "role": "Engineer"}
        content_block = SimpleNamespace(input=extracted)
        resp = make_response("tool_use", [content_block])
        result = extract_structured(
            mock_client(resp), "some text", _DUMMY_TOOL, "record_job")
        assert result == {"company": "Acme", "role": "Engineer"}

    def test_returns_dict_directly_not_json_string(self):
        content_block = SimpleNamespace(input={"company": "Acme", "role": "Engineer"})
        resp = make_response("tool_use", [content_block])
        result = extract_structured(
            mock_client(resp), "text", _DUMMY_TOOL, "record_job")
        assert isinstance(result, dict)

    def test_wrong_stop_reason_raises_runtime_error(self):
        resp = make_response("end_turn", [text_block("I cannot do that.")])
        with pytest.raises(RuntimeError):
            extract_structured(
                mock_client(resp), "text", _DUMMY_TOOL, "record_job")

    def test_runtime_error_message_names_stop_reason(self):
        resp = make_response("end_turn", [text_block("nope.")])
        with pytest.raises(RuntimeError, match="end_turn"):
            extract_structured(
                mock_client(resp), "text", _DUMMY_TOOL, "record_job")

    def test_runtime_error_message_names_tool(self):
        resp = make_response("max_tokens", [text_block("nope.")])
        with pytest.raises(RuntimeError, match="record_job"):
            extract_structured(
                mock_client(resp), "text", _DUMMY_TOOL, "record_job")
