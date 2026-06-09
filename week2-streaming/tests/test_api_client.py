"""
Tests for modules/api_client.py

Run with:
    pip install pytest
    pytest tests/test_api_client.py -v
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Make week2-streaming/modules/ importable
sys.path.insert(0, str(Path(__file__).parent.parent))

import modules.api_client as api_client_module
from modules.api_client import APIClient, APIError

import anthropic


# ---------------------------------------------------------------------------
# Helpers — lightweight stand-ins for SDK objects
# ---------------------------------------------------------------------------

def make_usage(
    input_tokens=100,
    output_tokens=50,
    cache_creation_input_tokens=20,
    cache_read_input_tokens=10,
):
    u = MagicMock()
    u.input_tokens = input_tokens
    u.output_tokens = output_tokens
    u.cache_creation_input_tokens = cache_creation_input_tokens
    u.cache_read_input_tokens = cache_read_input_tokens
    return u


def make_message(text="Hi!", usage=None):
    if usage is None:
        usage = make_usage()
    msg = MagicMock()
    msg.content = [MagicMock(text=text)]
    msg.usage = usage
    return msg


def make_status_error(status_code, message="error"):
    """Real anthropic.APIStatusError — caught correctly by except clauses."""
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
    mock_resp.request = MagicMock()
    mock_resp.headers = {}
    return anthropic.APIStatusError(message, response=mock_resp, body=None)


def make_rate_limit_error(retry_after=None):
    """Real anthropic.RateLimitError, optionally carrying a Retry-After header."""
    mock_resp = MagicMock()
    mock_resp.status_code = 429
    mock_resp.request = MagicMock()
    mock_resp.headers = MagicMock()
    if retry_after is not None:
        mock_resp.headers.get.side_effect = (
            lambda key: str(retry_after) if key in ("Retry-After", "retry-after") else None
        )
    else:
        mock_resp.headers.get.return_value = None
    exc = anthropic.RateLimitError("rate limited", response=mock_resp, body=None)
    exc.response = mock_resp  # ensure attribute survives construction
    return exc


def make_connection_error():
    return anthropic.APIConnectionError(message="connection failed", request=MagicMock())


def make_stream_ctx(tokens, usage=None):
    """Context manager mock that yields tokens then exposes a final message."""
    if usage is None:
        usage = make_usage()
    inner = MagicMock()
    inner.text_stream = iter(tokens)
    inner.get_final_message.return_value = make_message(usage=usage)
    ctx = MagicMock()
    ctx.__enter__.return_value = inner
    ctx.__exit__.return_value = False
    return ctx


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_sdk(monkeypatch):
    """Patch anthropic.Anthropic in the module and inject ANTHROPIC_API_KEY."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    inner = MagicMock()
    monkeypatch.setattr(
        api_client_module.anthropic, "Anthropic", MagicMock(return_value=inner)
    )
    return inner


@pytest.fixture
def client(mock_sdk):
    """APIClient(max_retries=3) backed by mock_sdk."""
    c = APIClient(model="claude-test", max_retries=3)
    return c, mock_sdk


@pytest.fixture
def no_sleep(monkeypatch):
    """Replace time.sleep so retries are instant."""
    spy = MagicMock()
    monkeypatch.setattr(api_client_module.time, "sleep", spy)
    return spy


@pytest.fixture
def fixed_random(monkeypatch):
    """Fix random.random() = 0.5 so jitter is deterministic in tests."""
    monkeypatch.setattr(api_client_module.random, "random", MagicMock(return_value=0.5))


# ---------------------------------------------------------------------------
# complete()
# ---------------------------------------------------------------------------

class TestComplete:
    def test_returns_text_and_usage_dict(self, client):
        c, sdk = client
        usage = make_usage(input_tokens=200, output_tokens=80,
                           cache_creation_input_tokens=0, cache_read_input_tokens=0)
        sdk.messages.create.return_value = make_message("Hello world", usage=usage)

        text, ud = c.complete("sys", [{"role": "user", "content": "hi"}])

        assert text == "Hello world"
        assert ud["input_tokens"] == 200
        assert ud["output_tokens"] == 80
        assert ud["total_tokens"] == 280
        assert ud["cache_read_tokens"] == 0
        assert ud["cache_write_tokens"] == 0
        assert "estimated_cost_usd" in ud

    def test_usage_dict_has_all_six_keys(self, client):
        c, sdk = client
        sdk.messages.create.return_value = make_message()

        _, ud = c.complete("sys", [])

        assert set(ud.keys()) == {
            "input_tokens", "output_tokens", "cache_read_tokens",
            "cache_write_tokens", "total_tokens", "estimated_cost_usd",
        }

    def test_total_tokens_is_input_plus_output(self, client):
        c, sdk = client
        usage = make_usage(input_tokens=300, output_tokens=120,
                           cache_creation_input_tokens=0, cache_read_input_tokens=0)
        sdk.messages.create.return_value = make_message(usage=usage)

        _, ud = c.complete("sys", [])

        assert ud["total_tokens"] == 420

    def test_cache_block_sent_when_use_cache_true(self, client):
        c, sdk = client
        sdk.messages.create.return_value = make_message()

        c.complete("Be helpful.", [])

        _, kwargs = sdk.messages.create.call_args
        system_arg = kwargs["system"]
        assert isinstance(system_arg, list)
        assert system_arg[0]["cache_control"] == {"type": "ephemeral"}
        assert system_arg[0]["text"] == "Be helpful."

    def test_plain_string_sent_when_use_cache_false(self, client):
        c, sdk = client
        sdk.messages.create.return_value = make_message()

        c.complete("Be helpful.", [], use_cache=False)

        _, kwargs = sdk.messages.create.call_args
        assert kwargs["system"] == "Be helpful."

    def test_returns_empty_string_when_no_content(self, client):
        c, sdk = client
        msg = make_message()
        msg.content = []
        sdk.messages.create.return_value = msg

        text, _ = c.complete("sys", [])

        assert text == ""


# ---------------------------------------------------------------------------
# stream()
# ---------------------------------------------------------------------------

class TestStream:
    def test_yields_tokens_then_usage_dict(self, client):
        c, sdk = client
        sdk.messages.stream.return_value = make_stream_ctx(["Hello", " world"])

        results = list(c.stream("sys", [{"role": "user", "content": "hi"}]))

        assert results[0] == "Hello"
        assert results[1] == " world"
        assert isinstance(results[2], dict)
        assert results[2]["type"] == "usage"

    def test_final_dict_has_correct_keys(self, client):
        c, sdk = client
        sdk.messages.stream.return_value = make_stream_ctx(["tok"])

        results = list(c.stream("sys", []))
        final = results[-1]

        assert set(final.keys()) == {
            "type", "input_tokens", "output_tokens",
            "cache_read_tokens", "cache_write_tokens", "estimated_cost_usd",
        }

    def test_final_dict_token_values(self, client):
        c, sdk = client
        usage = make_usage(input_tokens=150, output_tokens=60,
                           cache_creation_input_tokens=30, cache_read_input_tokens=5)
        sdk.messages.stream.return_value = make_stream_ctx(["tok"], usage=usage)

        results = list(c.stream("sys", []))
        final = results[-1]

        assert final["input_tokens"] == 150
        assert final["output_tokens"] == 60
        assert final["cache_write_tokens"] == 30
        assert final["cache_read_tokens"] == 5

    def test_all_tokens_yielded_before_usage(self, client):
        c, sdk = client
        tokens = ["a", "b", "c", "d"]
        sdk.messages.stream.return_value = make_stream_ctx(tokens)

        results = list(c.stream("sys", []))

        assert results[:4] == tokens
        assert results[4]["type"] == "usage"

    def test_cache_block_sent_when_use_cache_true(self, client):
        c, sdk = client
        sdk.messages.stream.return_value = make_stream_ctx(["x"])

        list(c.stream("Be helpful.", []))

        _, kwargs = sdk.messages.stream.call_args
        assert isinstance(kwargs["system"], list)
        assert kwargs["system"][0]["cache_control"] == {"type": "ephemeral"}


# ---------------------------------------------------------------------------
# _retry_with_backoff — retry counts and error classification
# ---------------------------------------------------------------------------

class TestRetryWithBackoff:
    def test_retries_exactly_max_retries_times_on_529(self, client, no_sleep):
        c, sdk = client  # max_retries=3
        sdk.messages.create.side_effect = make_status_error(529)

        with pytest.raises(APIError):
            c.complete("sys", [])

        assert sdk.messages.create.call_count == 3

    def test_does_not_retry_on_401(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = make_status_error(401)

        with pytest.raises(APIError) as exc_info:
            c.complete("sys", [])

        assert sdk.messages.create.call_count == 1
        assert exc_info.value.retryable is False

    def test_does_not_retry_on_400(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = make_status_error(400)

        with pytest.raises(APIError):
            c.complete("sys", [])

        assert sdk.messages.create.call_count == 1

    def test_does_not_retry_on_403(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = make_status_error(403)

        with pytest.raises(APIError):
            c.complete("sys", [])

        assert sdk.messages.create.call_count == 1

    def test_does_not_retry_on_404(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = make_status_error(404)

        with pytest.raises(APIError):
            c.complete("sys", [])

        assert sdk.messages.create.call_count == 1

    def test_does_not_retry_on_413(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = make_status_error(413)

        with pytest.raises(APIError):
            c.complete("sys", [])

        assert sdk.messages.create.call_count == 1

    def test_raises_api_error_after_exhausting_retries(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = make_status_error(529)

        with pytest.raises(APIError) as exc_info:
            c.complete("sys", [])

        assert "retries" in str(exc_info.value).lower()

    def test_succeeds_on_second_attempt_after_529(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = [make_status_error(529), make_message("ok")]

        text, _ = c.complete("sys", [])

        assert text == "ok"
        assert sdk.messages.create.call_count == 2

    def test_retries_on_rate_limit_error(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = [make_rate_limit_error(), make_message()]

        c.complete("sys", [])

        assert sdk.messages.create.call_count == 2

    def test_retries_on_connection_error(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = [make_connection_error(), make_message()]

        c.complete("sys", [])

        assert sdk.messages.create.call_count == 2

    def test_connection_error_exhausted_raises_api_error(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = make_connection_error()

        with pytest.raises(APIError):
            c.complete("sys", [])

        assert sdk.messages.create.call_count == 3


# ---------------------------------------------------------------------------
# _retry_with_backoff — Retry-After header
# ---------------------------------------------------------------------------

class TestRetryAfterHeader:
    def test_uses_retry_after_value_for_sleep(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = [make_rate_limit_error(retry_after=7.0), make_message()]

        c.complete("sys", [])

        no_sleep.assert_called_once_with(7.0)

    def test_falls_back_to_backoff_without_retry_after(self, client, no_sleep, fixed_random):
        c, sdk = client
        sdk.messages.create.side_effect = [make_rate_limit_error(retry_after=None), make_message()]

        c.complete("sys", [])

        # attempt=0 → (2**0) + 0.5 = 1.5
        no_sleep.assert_called_once_with(pytest.approx(1.5))


# ---------------------------------------------------------------------------
# _retry_with_backoff — jitter
# ---------------------------------------------------------------------------

class TestJitter:
    def test_wait_is_not_exactly_power_of_two(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = [make_status_error(529), make_message()]

        c.complete("sys", [])

        wait = no_sleep.call_args[0][0]
        assert wait != 1.0  # pure 2**0 with zero jitter would equal 1.0

    def test_jitter_is_deterministic_when_random_is_fixed(self, client, no_sleep, fixed_random):
        c, sdk = client
        sdk.messages.create.side_effect = [make_status_error(529), make_message()]

        c.complete("sys", [])

        wait = no_sleep.call_args[0][0]
        assert wait == pytest.approx(1.5)  # 2**0 + 0.5

    def test_backoff_grows_exponentially_across_attempts(self, client, no_sleep, fixed_random):
        c, sdk = client  # max_retries=3
        sdk.messages.create.side_effect = [
            make_status_error(529),
            make_status_error(529),
            make_message(),
        ]

        c.complete("sys", [])

        assert no_sleep.call_count == 2
        first_wait = no_sleep.call_args_list[0][0][0]
        second_wait = no_sleep.call_args_list[1][0][0]
        assert first_wait == pytest.approx(1.5)   # 2**0 + 0.5
        assert second_wait == pytest.approx(2.5)  # 2**1 + 0.5


# ---------------------------------------------------------------------------
# count_tokens()
# ---------------------------------------------------------------------------

class TestCountTokens:
    def test_returns_integer(self, client):
        c, sdk = client
        sdk.messages.count_tokens.return_value.input_tokens = 42

        result = c.count_tokens("sys", [{"role": "user", "content": "hi"}])

        assert result == 42
        assert isinstance(result, int)

    def test_passes_system_and_messages_to_sdk(self, client):
        c, sdk = client
        sdk.messages.count_tokens.return_value.input_tokens = 10
        messages = [{"role": "user", "content": "count me"}]

        c.count_tokens("My system prompt", messages)

        _, kwargs = sdk.messages.count_tokens.call_args
        assert kwargs["system"] == "My system prompt"
        assert kwargs["messages"] == messages

    def test_raises_api_error_on_sdk_failure(self, client):
        c, sdk = client
        sdk.messages.count_tokens.side_effect = make_status_error(400)

        with pytest.raises(APIError):
            c.count_tokens("sys", [])


# ---------------------------------------------------------------------------
# _calculate_cost()
# ---------------------------------------------------------------------------

class TestCalculateCost:
    def test_input_tokens_rate(self, client):
        c, _ = client
        usage = make_usage(input_tokens=1_000_000, output_tokens=0,
                           cache_creation_input_tokens=0, cache_read_input_tokens=0)
        assert c._calculate_cost(usage) == pytest.approx(3.00)

    def test_output_tokens_rate(self, client):
        c, _ = client
        usage = make_usage(input_tokens=0, output_tokens=1_000_000,
                           cache_creation_input_tokens=0, cache_read_input_tokens=0)
        assert c._calculate_cost(usage) == pytest.approx(15.00)

    def test_cache_write_tokens_rate(self, client):
        c, _ = client
        usage = make_usage(input_tokens=0, output_tokens=0,
                           cache_creation_input_tokens=1_000_000, cache_read_input_tokens=0)
        assert c._calculate_cost(usage) == pytest.approx(3.75)

    def test_cache_read_tokens_rate(self, client):
        c, _ = client
        usage = make_usage(input_tokens=0, output_tokens=0,
                           cache_creation_input_tokens=0, cache_read_input_tokens=1_000_000)
        assert c._calculate_cost(usage) == pytest.approx(0.30)

    def test_all_four_types_summed(self, client):
        c, _ = client
        usage = make_usage(
            input_tokens=1_000_000,
            output_tokens=1_000_000,
            cache_creation_input_tokens=1_000_000,
            cache_read_input_tokens=1_000_000,
        )
        assert c._calculate_cost(usage) == pytest.approx(3.00 + 15.00 + 3.75 + 0.30)

    def test_zero_tokens_zero_cost(self, client):
        c, _ = client
        usage = make_usage(input_tokens=0, output_tokens=0,
                           cache_creation_input_tokens=0, cache_read_input_tokens=0)
        assert c._calculate_cost(usage) == pytest.approx(0.0)

    def test_fractional_million(self, client):
        c, _ = client
        usage = make_usage(input_tokens=500_000, output_tokens=100_000,
                           cache_creation_input_tokens=0, cache_read_input_tokens=0)
        expected = 0.5 * 3.00 + 0.1 * 15.00
        assert c._calculate_cost(usage) == pytest.approx(expected)

    def test_matches_estimated_cost_in_usage_dict(self, client):
        """_build_usage_dict.estimated_cost_usd must equal _calculate_cost()."""
        c, sdk = client
        usage = make_usage(input_tokens=200, output_tokens=80,
                           cache_creation_input_tokens=10, cache_read_input_tokens=5)
        sdk.messages.create.return_value = make_message(usage=usage)

        _, ud = c.complete("sys", [])

        assert ud["estimated_cost_usd"] == pytest.approx(c._calculate_cost(usage))


# ---------------------------------------------------------------------------
# APIError
# ---------------------------------------------------------------------------

class TestAPIError:
    def test_message_attribute(self):
        err = APIError("something broke", status_code=500, retryable=True)
        assert err.message == "something broke"

    def test_status_code_attribute(self):
        err = APIError("bad request", status_code=400, retryable=False)
        assert err.status_code == 400

    def test_retryable_attribute(self):
        err = APIError("overloaded", status_code=529, retryable=True)
        assert err.retryable is True

    def test_status_code_can_be_none(self):
        err = APIError("conn error", status_code=None, retryable=True)
        assert err.status_code is None

    def test_is_exception_subclass(self):
        assert isinstance(APIError("x", status_code=None, retryable=False), Exception)

    def test_non_retryable_codes_set_retryable_false(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = make_status_error(401)

        with pytest.raises(APIError) as exc_info:
            c.complete("sys", [])

        assert exc_info.value.retryable is False

    def test_exhausted_retries_set_retryable_true(self, client, no_sleep):
        c, sdk = client
        sdk.messages.create.side_effect = make_status_error(529)

        with pytest.raises(APIError) as exc_info:
            c.complete("sys", [])

        assert exc_info.value.retryable is True
