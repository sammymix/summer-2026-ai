"""
tests/test_agent_utils.py

Tests for the 6 public utility functions in week2-streaming/modules/agent_utils.py.

Run with:
    pytest tests/test_agent_utils.py -v
"""

import sys
from pathlib import Path
from types import SimpleNamespace

# week2-streaming/modules/ is not on the default sys.path — add it explicitly.
# All week5-agents files do the same insert at runtime.
sys.path.insert(0, str(Path(__file__).parent.parent / "week2-streaming"))

from modules.agent_utils import (
    accumulate_tokens,
    detect_stuck,
    extract_tag,
    format_token_summary,
    parse_action,
    parse_agent_response,
)


# ── extract_tag ──────────────────────���─────────────────────────────────────────

class TestExtractTag:

    def test_found(self):
        assert extract_tag("<thought>hello</thought>", "thought") == "hello"

    def test_not_found_returns_none(self):
        assert extract_tag("no tags here", "thought") is None

    def test_wrong_tag_returns_none(self):
        assert extract_tag("<thought>hello</thought>", "action") is None

    def test_multiline_content(self):
        text = "<thought>\nline1\nline2\n</thought>"
        assert extract_tag(text, "thought") == "line1\nline2"

    def test_extra_whitespace_stripped(self):
        assert extract_tag("<thought>  hello  </thought>", "thought") == "hello"

    def test_tag_in_surrounding_text(self):
        text = 'preamble <action>calculate("2+2")</action> trailing'
        assert extract_tag(text, "action") == 'calculate("2+2")'


# ── parse_agent_response ───────────────────��───────────────────────────────────

class TestParseAgentResponse:

    def test_action_present(self):
        text = '<thought>I need the time</thought>\n<action>get_current_time("UTC")</action>'
        result = parse_agent_response(text)
        assert result["thought"] == "I need the time"
        assert result["action"] == 'get_current_time("UTC")'
        assert result["final"] is None
        assert result["raw"] == text

    def test_final_present(self):
        text = "<thought>I have the answer</thought>\n<final>The answer is 42.</final>"
        result = parse_agent_response(text)
        assert result["thought"] == "I have the answer"
        assert result["final"] == "The answer is 42."
        assert result["action"] is None

    def test_neither_present_graceful_degradation(self):
        text = "plain text with no XML tags at all"
        result = parse_agent_response(text)
        assert result["thought"] is None
        assert result["action"] is None
        assert result["final"] is None
        assert result["raw"] == text

    def test_both_present_both_extracted(self):
        # parse_agent_response extracts all tags independently — no priority applied.
        # Priority (final wins) is handled by the caller in react_agent._parse_response.
        text = "<action>calculate('2+2')</action><final>The answer is 4.</final>"
        result = parse_agent_response(text)
        assert result["action"] is not None
        assert result["final"] is not None

    def test_raw_always_equals_input(self):
        text = "anything goes here"
        assert parse_agent_response(text)["raw"] == text


# ── parse_action ────────────────────��──────────────────────────────────���───────

class TestParseAction:

    def test_double_quotes(self):
        assert parse_action('get_current_time("America/New_York")') == (
            "get_current_time", "America/New_York"
        )

    def test_single_quotes(self):
        assert parse_action("calculate('2 + 2')") == ("calculate", "2 + 2")

    def test_no_quotes_arg_returned_as_is(self):
        assert parse_action("calculate(2+2)") == ("calculate", "2+2")

    def test_unparseable_no_parens_returns_none(self):
        assert parse_action("not a function call") is None

    def test_unparseable_empty_string_returns_none(self):
        assert parse_action("") is None

    def test_leading_trailing_whitespace_ignored(self):
        assert parse_action('  read_file("notes.txt")  ') == ("read_file", "notes.txt")


# ── detect_stuck ───────────��─────────────────────���─────────────────────────────

class TestDetectStuck:

    def test_empty_history_not_stuck(self):
        assert detect_stuck([], "calculate", "2+2") is False

    def test_exact_match_is_stuck(self):
        history = [("calculate", "2+2")]
        assert detect_stuck(history, "calculate", "2+2") is True

    def test_same_tool_different_arg_not_stuck(self):
        history = [("calculate", "2+2")]
        assert detect_stuck(history, "calculate", "3*4") is False

    def test_different_tool_same_arg_not_stuck(self):
        history = [("read_file", "notes.txt")]
        assert detect_stuck(history, "word_count", "notes.txt") is False

    def test_read_only_does_not_mutate_history(self):
        history = [("calculate", "2+2")]
        detect_stuck(history, "calculate", "new_arg")
        assert history == [("calculate", "2+2")]

    def test_match_in_multi_entry_history(self):
        history = [("read_file", "a.txt"), ("calculate", "2+2")]
        assert detect_stuck(history, "calculate", "2+2") is True
        assert detect_stuck(history, "read_file", "b.txt") is False


# ── accumulate_tokens ──────────────────────────────────────────────────────────

class TestAccumulateTokens:

    def _usage(self, inp, out, cr=0, cw=0):
        return SimpleNamespace(
            input_tokens=inp,
            output_tokens=out,
            cache_read_input_tokens=cr,
            cache_creation_input_tokens=cw,
        )

    def test_basic_addition(self):
        total = {"input_tokens": 100, "output_tokens": 50,
                 "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
        result = accumulate_tokens(total, self._usage(200, 75))
        assert result["input_tokens"] == 300
        assert result["output_tokens"] == 125

    def test_accumulates_from_empty_dict(self):
        total = {}
        result = accumulate_tokens(total, self._usage(100, 50))
        assert result["input_tokens"] == 100
        assert result["output_tokens"] == 50

    def test_missing_cache_fields_on_usage_default_to_zero(self):
        # Usage object with no cache attributes — getattr fallback returns 0
        total = {}
        usage = SimpleNamespace(input_tokens=100, output_tokens=50)
        result = accumulate_tokens(total, usage)
        assert result["cache_read_input_tokens"] == 0
        assert result["cache_creation_input_tokens"] == 0

    def test_cache_tokens_accumulated(self):
        total = {"input_tokens": 0, "output_tokens": 0,
                 "cache_read_input_tokens": 10, "cache_creation_input_tokens": 5}
        result = accumulate_tokens(total, self._usage(0, 0, cr=20, cw=15))
        assert result["cache_read_input_tokens"] == 30
        assert result["cache_creation_input_tokens"] == 20

    def test_returns_same_dict_object(self):
        total = {}
        result = accumulate_tokens(total, self._usage(10, 5))
        assert result is total


# ── format_token_summary ─────────────���───────────────────────────���─────────────

class TestFormatTokenSummary:

    def test_basic_without_prices(self):
        result = format_token_summary({"input_tokens": 100, "output_tokens": 50})
        assert "input=100" in result
        assert "output=50" in result
        assert "total=150" in result
        assert "cost=" not in result

    def test_with_prices_includes_cost(self):
        # 1 000 000 input tokens at $3.00/M = exactly $3.000000
        totals = {"input_tokens": 1_000_000, "output_tokens": 0}
        prices = {"input": 3.0, "output": 15.0, "cache_read": 0.3, "cache_write": 3.75}
        result = format_token_summary(totals, prices)
        assert "cost=$3.000000" in result

    def test_zero_cache_tokens_omitted(self):
        totals = {"input_tokens": 10, "output_tokens": 5,
                  "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
        result = format_token_summary(totals)
        assert "cache_read" not in result
        assert "cache_write" not in result

    def test_nonzero_cache_tokens_present(self):
        totals = {"input_tokens": 10, "output_tokens": 5,
                  "cache_read_input_tokens": 20, "cache_creation_input_tokens": 15}
        result = format_token_summary(totals)
        assert "cache_read=20" in result
        assert "cache_write=15" in result

    def test_total_equals_input_plus_output(self):
        result = format_token_summary({"input_tokens": 333, "output_tokens": 222})
        assert "total=555" in result
