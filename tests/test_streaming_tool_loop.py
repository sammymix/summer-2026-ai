"""
Tests for modules/streaming_tool_loop.stream_with_tools

No real API calls — every streaming round is driven by a MockClient whose
stream() method returns fake async context managers. asyncio.sleep is
patched to a no-op so retry tests run instantly without actual waits.

Approach: asyncio.run() wraps the async generator in each test (no
pytest-asyncio needed; style matches the existing test files).

Run with:
    pytest tests/test_streaming_tool_loop.py -v
"""

import asyncio
import json
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import anthropic
import httpx
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.streaming_tool_loop import stream_with_tools


# ── Exception factories ────────────────────────────────────────────────────────
# Use real anthropic exceptions so isinstance() checks in the module fire correctly.

_FAKE_REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def _rate_limit_error(retry_after: str | None = None) -> anthropic.RateLimitError:
    """Construct a real RateLimitError, optionally with a Retry-After header."""
    headers = {"retry-after": retry_after} if retry_after else {}
    resp = httpx.Response(429, headers=headers, request=_FAKE_REQUEST)
    return anthropic.RateLimitError("rate limited", response=resp, body=None)


def _status_error(code: int) -> anthropic.APIStatusError:
    resp = httpx.Response(code, request=_FAKE_REQUEST)
    return anthropic.APIStatusError(f"HTTP {code}", response=resp, body=None)


def _connection_error() -> anthropic.APIConnectionError:
    return anthropic.APIConnectionError(request=_FAKE_REQUEST)


# ── Content block / message factories ─────────────────────────────────────────

def _tool_block(name: str, block_id: str, **inputs) -> SimpleNamespace:
    """Fake tool_use content block."""
    return SimpleNamespace(type="tool_use", name=name, id=block_id, input=inputs)


def _text_block(text: str = "Done.") -> SimpleNamespace:
    """Fake text content block (skipped during tool dispatch)."""
    return SimpleNamespace(type="text", text=text)


def _final_msg(
    stop_reason: str = "end_turn",
    content: list | None = None,
    input_tokens: int = 10,
    output_tokens: int = 5,
) -> SimpleNamespace:
    """Fake Claude final message (what get_final_message() returns)."""
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=content if content is not None else [_text_block()],
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens),
    )


# ── MockClient ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def _stream_ctx(
    tokens: list[str],
    final: SimpleNamespace,
    mid_error: Exception | None = None,
):
    """
    Async context manager that simulates one streaming round.

    tokens        — text tokens yielded by text_stream
    final         — value returned by get_final_message()
    mid_error     — if set, get_final_message() raises this instead of returning
    """
    async def _text_stream():
        for t in tokens:
            yield t

    async def get_final_message():
        if mid_error is not None:
            raise mid_error
        return final

    yield SimpleNamespace(
        text_stream=_text_stream(),
        get_final_message=get_final_message,
    )


class _MockMessages:
    """
    Replacement for client.messages. Each call to stream() consumes one
    element from side_effects. Elements may be:
        (tokens, final_msg)          — normal round
        (tokens, final_msg, exc)     — mid-stream error in get_final_message
        an Exception instance        — raised before entering the context manager
    """

    def __init__(self, side_effects: list):
        self._effects = side_effects
        self._idx = 0
        self.call_kwargs_list: list[dict] = []

    def stream(self, **kwargs):
        self.call_kwargs_list.append(kwargs)
        effect = self._effects[self._idx]
        self._idx += 1
        if isinstance(effect, BaseException):
            raise effect
        if len(effect) == 3:
            tokens, final, mid_err = effect
            return _stream_ctx(tokens, final, mid_error=mid_err)
        tokens, final = effect
        return _stream_ctx(tokens, final)


class MockClient:
    def __init__(self, *side_effects):
        self.messages = _MockMessages(list(side_effects))


# ── Collector helper ───────────────────────────────────────────────────────────

_SYSTEM_BLOCK = [{"type": "text", "text": "Be helpful."}]
_TOOLS_SCHEMA = [{"name": "stub", "description": "A stub tool."}]
_STUB_FNS: dict = {"stub": lambda **_: "stub_result"}


async def _drain(gen) -> list[str]:
    """Collect all events from an async generator into a list."""
    events = []
    async for evt in gen:
        events.append(evt)
    return events


def _collect(
    client: MockClient,
    messages: list[dict] | None = None,
    tool_fns: dict | None = None,
    max_rounds: int = 5,
    patch_sleep: bool = True,
) -> tuple[list[str], _MockMessages]:
    """
    Run stream_with_tools synchronously and return (events, mock_messages).
    mock_messages.call_kwargs_list lets tests inspect what each round received.
    asyncio.sleep is patched to a no-op by default so retry tests run instantly.
    """
    if messages is None:
        messages = [{"role": "user", "content": "hello"}]
    if tool_fns is None:
        tool_fns = _STUB_FNS

    gen = stream_with_tools(
        client=client,
        messages=messages,
        system_block=_SYSTEM_BLOCK,
        tools=_TOOLS_SCHEMA,
        tool_functions=tool_fns,
        model="claude-test",
        max_tokens=256,
        max_rounds=max_rounds,
    )

    if patch_sleep:
        with patch("asyncio.sleep", new=AsyncMock(return_value=None)):
            events = asyncio.run(_drain(gen))
    else:
        events = asyncio.run(_drain(gen))

    return events, client.messages


def _payloads(events: list[str]) -> list[str]:
    """Strip 'data: ' prefix and trailing newlines. Does not strip leading spaces
    from tokens, which can legitimately begin with a space character."""
    return [e.removeprefix("data: ").rstrip("\n") for e in events]


def _parse_tool_result_payload(event: str) -> dict:
    return json.loads(event.removeprefix("data: [TOOL_RESULT] ").strip())


def _parse_tool_use_payload(event: str) -> dict:
    return json.loads(event.removeprefix("data: [TOOL_USE] ").strip())


def _parse_usage(events: list[str]) -> tuple[int, int]:
    usage_evt = next(e for e in events if "[USAGE]" in e)
    inp_str, out_str = usage_evt.removeprefix("data: [USAGE] ").strip().split(",")
    return int(inp_str), int(out_str)


# ── TestSSEFormat ──────────────────────────────────────────────────────────────

class TestSSEFormat:
    def test_every_event_starts_with_data_prefix(self):
        client = MockClient((["hello"], _final_msg()))
        events, _ = _collect(client)
        assert all(e.startswith("data: ") for e in events)

    def test_every_event_ends_with_double_newline(self):
        client = MockClient((["hello"], _final_msg()))
        events, _ = _collect(client)
        assert all(e.endswith("\n\n") for e in events)

    def test_done_sentinel_is_exact_string(self):
        client = MockClient(([], _final_msg()))
        events, _ = _collect(client)
        assert "data: [DONE]\n\n" in events


# ── TestDirectAnswer ───────────────────────────────────────────────────────────

class TestDirectAnswer:
    def test_text_tokens_emitted_as_data_events(self):
        client = MockClient((["Hello", " world"], _final_msg()))
        events, _ = _collect(client)
        payloads = _payloads(events)
        assert "Hello" in payloads
        assert " world" in payloads

    def test_done_is_last_event(self):
        client = MockClient((["hi"], _final_msg()))
        events, _ = _collect(client)
        assert events[-1] == "data: [DONE]\n\n"

    def test_no_tool_use_events_emitted(self):
        client = MockClient((["hi"], _final_msg()))
        events, _ = _collect(client)
        assert not any("[TOOL_USE]" in e for e in events)

    def test_usage_event_emitted_exactly_once(self):
        client = MockClient(([], _final_msg()))
        events, _ = _collect(client)
        assert sum(1 for e in events if "[USAGE]" in e) == 1


# ── TestSingleToolRound ────────────────────────────────────────────────────────

class TestSingleToolRound:
    def _mk_client(self):
        return MockClient(
            ([], _final_msg("tool_use", [_tool_block("stub", "tu_1")])),
            (["answer"], _final_msg("end_turn", [_text_block("The answer.")])),
        )

    def test_tool_use_event_emitted(self):
        events, _ = _collect(self._mk_client())
        assert any("[TOOL_USE]" in e for e in events)

    def test_tool_result_event_emitted(self):
        events, _ = _collect(self._mk_client())
        assert any("[TOOL_RESULT]" in e for e in events)

    def test_tool_use_payload_has_name_and_input_keys(self):
        events, _ = _collect(self._mk_client())
        tool_use_evt = next(e for e in events if "[TOOL_USE]" in e)
        payload = _parse_tool_use_payload(tool_use_evt)
        assert "name" in payload
        assert "input" in payload

    def test_tool_result_payload_has_name_and_result_keys(self):
        events, _ = _collect(self._mk_client())
        tool_result_evt = next(e for e in events if "[TOOL_RESULT]" in e)
        payload = _parse_tool_result_payload(tool_result_evt)
        assert "name" in payload
        assert "result" in payload

    def test_text_tokens_from_final_round_emitted(self):
        events, _ = _collect(self._mk_client())
        assert "answer" in _payloads(events)

    def test_api_called_twice(self):
        client = self._mk_client()
        _collect(client)
        assert len(client.messages.call_kwargs_list) == 2


# ── TestMultipleRounds ─────────────────────────────────────────────────────────

class TestMultipleRounds:
    def _mk_client(self):
        return MockClient(
            ([], _final_msg("tool_use", [_tool_block("stub", "tu_1")])),
            ([], _final_msg("tool_use", [_tool_block("stub", "tu_2")])),
            (["done"], _final_msg("end_turn", [_text_block("Done.")])),
        )

    def test_api_called_once_per_round(self):
        client = self._mk_client()
        _collect(client)
        assert len(client.messages.call_kwargs_list) == 3

    def test_two_tool_use_events_emitted(self):
        events, _ = _collect(self._mk_client())
        assert sum(1 for e in events if "[TOOL_USE]" in e) == 2

    def test_message_history_grows_across_rounds(self):
        """Each subsequent round must receive a longer messages list."""
        client = self._mk_client()
        _collect(client)
        first = len(client.messages.call_kwargs_list[0]["messages"])
        second = len(client.messages.call_kwargs_list[1]["messages"])
        third = len(client.messages.call_kwargs_list[2]["messages"])
        assert second > first
        assert third > second


# ── TestMaxRoundsGuard ─────────────────────────────────────────────────────────

class TestMaxRoundsGuard:
    def _always_tool(self, n: int) -> MockClient:
        return MockClient(*[
            ([], _final_msg("tool_use", [_tool_block("stub", f"tu_{i}")]))
            for i in range(n)
        ])

    def test_error_event_emitted_when_max_rounds_exceeded(self):
        client = self._always_tool(5)
        events, _ = _collect(client, max_rounds=3)
        assert any("[ERROR]" in e for e in events)

    def test_done_not_emitted_when_max_rounds_exceeded(self):
        client = self._always_tool(5)
        events, _ = _collect(client, max_rounds=3)
        assert not any("[DONE]" in e for e in events)

    def test_api_not_called_beyond_max_rounds(self):
        client = self._always_tool(10)
        _, mock_msgs = _collect(client, max_rounds=4)
        assert mock_msgs._idx <= 4


# ── TestToolExecution ──────────────────────────────────────────────────────────

class TestToolExecution:
    def test_unknown_tool_emits_error_in_tool_result_payload(self):
        client = MockClient(
            ([], _final_msg("tool_use", [_tool_block("no_such_tool", "tu_1")])),
            ([], _final_msg()),
        )
        events, _ = _collect(client, tool_fns={})
        result_evt = next(e for e in events if "[TOOL_RESULT]" in e)
        assert "Error" in _parse_tool_result_payload(result_evt)["result"]

    def test_unknown_tool_does_not_crash_loop(self):
        client = MockClient(
            ([], _final_msg("tool_use", [_tool_block("ghost", "tu_1")])),
            ([], _final_msg()),
        )
        events, _ = _collect(client, tool_fns={})
        assert any("[DONE]" in e for e in events)

    def test_tool_that_raises_exception_emits_error_string_in_result(self):
        def boom(**_):
            raise ValueError("internal failure")

        client = MockClient(
            ([], _final_msg("tool_use", [_tool_block("boom", "tu_1")])),
            ([], _final_msg()),
        )
        events, _ = _collect(client, tool_fns={"boom": boom})
        result_evt = next(e for e in events if "[TOOL_RESULT]" in e)
        assert "Error" in _parse_tool_result_payload(result_evt)["result"]

    def test_tool_exception_does_not_propagate_out_of_generator(self):
        def boom(**_):
            raise RuntimeError("crash")

        client = MockClient(
            ([], _final_msg("tool_use", [_tool_block("boom", "tu_1")])),
            ([], _final_msg()),
        )
        # Must not raise — errors are surfaced as [TOOL_RESULT] content
        events, _ = _collect(client, tool_fns={"boom": boom})
        assert any("[DONE]" in e for e in events)

    def test_text_block_alongside_tool_use_does_not_block_tool_execution(self):
        client = MockClient(
            ([], _final_msg("tool_use", [_text_block("thinking..."), _tool_block("stub", "tu_1")])),
            ([], _final_msg()),
        )
        events, _ = _collect(client)
        assert any("[TOOL_USE]" in e for e in events)
        assert any("[TOOL_RESULT]" in e for e in events)

    def test_multiple_tool_blocks_all_emit_tool_use_and_tool_result(self):
        client = MockClient(
            ([], _final_msg("tool_use", [
                _tool_block("stub", "tu_1"),
                _tool_block("stub", "tu_2"),
            ])),
            ([], _final_msg()),
        )
        events, _ = _collect(client)
        assert sum(1 for e in events if "[TOOL_USE]" in e) == 2
        assert sum(1 for e in events if "[TOOL_RESULT]" in e) == 2

    def test_multiple_tool_results_sent_in_one_user_message(self):
        """Anthropic API requires all tool_results for one turn in a single user message."""
        client = MockClient(
            ([], _final_msg("tool_use", [
                _tool_block("stub", "tu_1"),
                _tool_block("stub", "tu_2"),
            ])),
            ([], _final_msg()),
        )
        _collect(client)
        # Second round's messages: the last entry is the tool-result user turn
        second_round_msgs = client.messages.call_kwargs_list[1]["messages"]
        last_msg = second_round_msgs[-1]
        assert last_msg["role"] == "user"
        assert isinstance(last_msg["content"], list)
        assert len(last_msg["content"]) == 2
        assert all(r["type"] == "tool_result" for r in last_msg["content"])


# ── TestUsageAccumulation ──────────────────────────────────────────────────────

class TestUsageAccumulation:
    def test_single_round_usage_matches_final_message(self):
        client = MockClient(([], _final_msg(input_tokens=42, output_tokens=7)))
        events, _ = _collect(client)
        inp, out = _parse_usage(events)
        assert inp == 42
        assert out == 7

    def test_two_round_usage_is_cumulative(self):
        client = MockClient(
            ([], _final_msg("tool_use", [_tool_block("stub", "tu_1")],
                            input_tokens=10, output_tokens=4)),
            ([], _final_msg("end_turn", [_text_block()], input_tokens=20, output_tokens=8)),
        )
        events, _ = _collect(client)
        inp, out = _parse_usage(events)
        assert inp == 30    # 10 + 20
        assert out == 12    # 4 + 8

    def test_usage_emitted_exactly_once_across_multiple_rounds(self):
        client = MockClient(
            ([], _final_msg("tool_use", [_tool_block("stub", "tu_1")])),
            ([], _final_msg("tool_use", [_tool_block("stub", "tu_2")])),
            ([], _final_msg()),
        )
        events, _ = _collect(client)
        assert sum(1 for e in events if "[USAGE]" in e) == 1


# ── TestRetryBehavior ──────────────────────────────────────────────────────────

class TestRetryBehavior:
    def test_rate_limit_before_open_retries_and_succeeds(self):
        client = MockClient(
            _rate_limit_error(),
            (["ok"], _final_msg()),
        )
        events, _ = _collect(client)
        assert any("[DONE]" in e for e in events)

    def test_connection_error_before_open_retries_and_succeeds(self):
        client = MockClient(
            _connection_error(),
            ([], _final_msg()),
        )
        events, _ = _collect(client)
        assert any("[DONE]" in e for e in events)

    def test_529_before_open_retries_and_succeeds(self):
        client = MockClient(
            _status_error(529),
            ([], _final_msg()),
        )
        events, _ = _collect(client)
        assert any("[DONE]" in e for e in events)

    def test_non_retryable_400_emits_error_without_retry(self):
        client = MockClient(_status_error(400))
        events, _ = _collect(client)
        assert any("[ERROR]" in e for e in events)
        assert not any("[DONE]" in e for e in events)
        assert client.messages._idx == 1   # only one attempt

    def test_non_retryable_401_emits_error_without_retry(self):
        client = MockClient(_status_error(401))
        events, _ = _collect(client)
        assert any("[ERROR]" in e for e in events)
        assert client.messages._idx == 1

    def test_all_retries_exhausted_emits_error(self):
        # _MAX_RETRIES = 4 in the module
        client = MockClient(*[_rate_limit_error() for _ in range(4)])
        events, _ = _collect(client)
        assert any("[ERROR]" in e for e in events)
        assert not any("[DONE]" in e for e in events)

    def test_mid_stream_rate_limit_emits_error_does_not_retry(self):
        """Error after opened=True must become [ERROR], not trigger a new attempt."""
        client = MockClient(
            (["token"], _final_msg(), _rate_limit_error()),
        )
        events, _ = _collect(client)
        assert any("[ERROR]" in e for e in events)
        assert client.messages._idx == 1   # no retry attempt made

    def test_mid_stream_connection_error_emits_error_not_done(self):
        client = MockClient(
            (["token"], _final_msg(), _connection_error()),
        )
        events, _ = _collect(client)
        assert any("[ERROR]" in e for e in events)
        assert not any("[DONE]" in e for e in events)

    def test_retry_after_header_value_passed_to_sleep(self):
        """Retry-After header must be used as the sleep duration, not computed backoff."""
        client = MockClient(
            _rate_limit_error(retry_after="3.5"),
            ([], _final_msg()),
        )
        sleep_durations: list[float] = []

        async def capture_sleep(duration: float) -> None:
            sleep_durations.append(duration)

        async def run():
            async for _ in stream_with_tools(
                client=client,
                messages=[{"role": "user", "content": "hi"}],
                system_block=_SYSTEM_BLOCK,
                tools=_TOOLS_SCHEMA,
                tool_functions={},
                model="claude-test",
                max_rounds=5,
            ):
                pass

        with patch("asyncio.sleep", new=capture_sleep):
            asyncio.run(run())

        assert sleep_durations and sleep_durations[0] == pytest.approx(3.5)


# ── TestToolResultTruncation ───────────────────────────────────────────────────

class TestToolResultTruncation:
    def test_long_result_truncated_to_500_chars_in_sse_event(self):
        long_result = "x" * 600

        client = MockClient(
            ([], _final_msg("tool_use", [_tool_block("stub", "tu_1")])),
            ([], _final_msg()),
        )
        events, _ = _collect(client, tool_fns={"stub": lambda **_: long_result})
        result_evt = next(e for e in events if "[TOOL_RESULT]" in e)
        payload = _parse_tool_result_payload(result_evt)
        assert len(payload["result"]) <= 500

    def test_full_result_sent_to_claude_in_next_round(self):
        """SSE truncates for the browser; Claude must receive the complete result."""
        long_result = "y" * 600

        client = MockClient(
            ([], _final_msg("tool_use", [_tool_block("stub", "tu_1")])),
            ([], _final_msg()),
        )
        _collect(client, tool_fns={"stub": lambda **_: long_result})
        # The second round's last message is the tool_result user turn
        second_round_msgs = client.messages.call_kwargs_list[1]["messages"]
        full_content = second_round_msgs[-1]["content"][0]["content"]
        assert full_content == long_result


# ── TestInputNotMutated ────────────────────────────────────────────────────────

class TestInputNotMutated:
    def test_original_messages_list_unchanged_after_multi_round_conversation(self):
        original = [{"role": "user", "content": "hello"}]
        client = MockClient(
            ([], _final_msg("tool_use", [_tool_block("stub", "tu_1")])),
            ([], _final_msg("tool_use", [_tool_block("stub", "tu_2")])),
            ([], _final_msg()),
        )
        _collect(client, messages=original)
        assert len(original) == 1
        assert original[0] == {"role": "user", "content": "hello"}
