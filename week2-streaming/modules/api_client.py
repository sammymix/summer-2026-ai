"""
modules/api_client.py — Production-grade wrapper around the Anthropic SDK.

Provides APIClient with non-streaming, streaming, token-counting, retry logic,
cost estimation, and structured error handling.
"""

import logging
import os
import random
import time
from collections.abc import Generator
from typing import Any

import anthropic
logger = logging.getLogger(__name__)

# Pricing per million tokens (Sonnet 3.5 / Sonnet 4.5 tier)
_PRICE_INPUT_PER_M = 3.00
_PRICE_OUTPUT_PER_M = 15.00
_PRICE_CACHE_WRITE_PER_M = 3.75
_PRICE_CACHE_READ_PER_M = 0.30

# Status codes that are permanent failures — never retry
_NO_RETRY_CODES = {400, 401, 403, 404, 413}


class APIError(Exception):
    """Raised by APIClient when an API call fails after all retries."""

    def __init__(self, message: str, status_code: int | None, retryable: bool) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.retryable = retryable

    def __repr__(self) -> str:
        return (
            f"APIError(message={self.message!r}, "
            f"status_code={self.status_code}, retryable={self.retryable})"
        )


class APIClient:
    """
    Thin, production-grade wrapper around anthropic.Anthropic.

    Handles retry with exponential back-off + jitter, prompt caching,
    cost estimation, and structured error reporting via APIError.
    """

    def __init__(
        self,
        model: str = "claude-sonnet-4-5",
        max_retries: int = 4,
    ) -> None:
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY environment variable is not set.")
        self._client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self.max_retries = max_retries

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def complete(
        self,
        system: str,
        messages: list[dict],
        max_tokens: int = 1024,
        use_cache: bool = True,
        stop_sequences: list[str] | None = None,
    ) -> tuple[str, dict]:
        """
        Make a standard (non-streaming) API call with retry logic.

        Args:
            system: System prompt text.
            messages: Conversation history in Anthropic message format.
            max_tokens: Maximum tokens to generate.
            use_cache: If True, attaches cache_control to the system block.
            stop_sequences: Optional list of strings that stop generation early.

        Returns:
            (response_text, usage_dict) where usage_dict has keys:
                input_tokens, output_tokens, cache_read_tokens,
                cache_write_tokens, total_tokens, estimated_cost_usd
        """
        system_block = self._build_system_block(system, use_cache)

        def _call() -> anthropic.types.Message:
            kwargs: dict = dict(
                model=self.model,
                max_tokens=max_tokens,
                system=system_block,
                messages=messages,
            )
            if stop_sequences:
                kwargs["stop_sequences"] = stop_sequences
            return self._client.messages.create(**kwargs)

        response: anthropic.types.Message = self._retry_with_backoff(_call)

        text = response.content[0].text if response.content else ""
        usage_dict = self._build_usage_dict(response.usage)

        logger.info(
            "complete() OK — input=%d output=%d cache_read=%d cache_write=%d cost=$%.6f",
            usage_dict["input_tokens"],
            usage_dict["output_tokens"],
            usage_dict["cache_read_tokens"],
            usage_dict["cache_write_tokens"],
            usage_dict["estimated_cost_usd"],
        )
        return text, usage_dict

    def stream(
        self,
        system: str,
        messages: list[dict],
        max_tokens: int = 1024,
        use_cache: bool = True,
    ) -> Generator[str | dict, None, None]:
        """
        Make a streaming API call with retry logic.

        Yields string tokens as they arrive, then yields a final usage dict:
            {"type": "usage", "input_tokens": ..., "output_tokens": ...,
             "cache_read_tokens": ..., "cache_write_tokens": ...,
             "estimated_cost_usd": ...}

        Args:
            system: System prompt text.
            messages: Conversation history in Anthropic message format.
            max_tokens: Maximum tokens to generate.
            use_cache: If True, attaches cache_control to the system block.

        Raises:
            APIError: On unrecoverable failure after all retries.
        """
        system_block = self._build_system_block(system, use_cache)

        def _open_stream() -> anthropic.Stream:
            return self._client.messages.stream(
                model=self.model,
                max_tokens=max_tokens,
                system=system_block,
                messages=messages,
            )

        stream_ctx = self._retry_with_backoff(_open_stream)

        with stream_ctx as stream:
            for token in stream.text_stream:
                yield token
            final = stream.get_final_message()

        usage_dict = self._build_usage_dict(final.usage)
        logger.info(
            "stream() OK — input=%d output=%d cache_read=%d cache_write=%d cost=$%.6f",
            usage_dict["input_tokens"],
            usage_dict["output_tokens"],
            usage_dict["cache_read_tokens"],
            usage_dict["cache_write_tokens"],
            usage_dict["estimated_cost_usd"],
        )
        yield {
            "type": "usage",
            "input_tokens": usage_dict["input_tokens"],
            "output_tokens": usage_dict["output_tokens"],
            "cache_read_tokens": usage_dict["cache_read_tokens"],
            "cache_write_tokens": usage_dict["cache_write_tokens"],
            "estimated_cost_usd": usage_dict["estimated_cost_usd"],
        }

    def complete_with_tools(
        self,
        messages: list[dict],
        tools: list[dict],
        tool_choice: dict | None = None,
        system: str | None = None,
        max_tokens: int = 1024,
    ) -> anthropic.types.Message:
        """
        Make a non-streaming API call with tool definitions and optional tool_choice.

        Wraps the call in the same retry logic as complete(). Returns the full
        Message object so callers can inspect stop_reason, content blocks, and usage.

        Args:
            messages: Conversation history in Anthropic message format.
            tools: List of tool definition dicts.
            tool_choice: Optional tool_choice dict, e.g. {"type": "tool", "name": "foo"}.
            system: Optional system prompt text.
            max_tokens: Maximum tokens to generate.

        Returns:
            The raw anthropic.types.Message response.

        Raises:
            APIError: On unrecoverable failure after all retries.
        """
        call_kwargs: dict = {
            "model": self.model,
            "max_tokens": max_tokens,
            "tools": tools,
            "messages": messages,
        }
        if system is not None:
            call_kwargs["system"] = system
        if tool_choice is not None:
            call_kwargs["tool_choice"] = tool_choice

        def _call() -> anthropic.types.Message:
            return self._client.messages.create(**call_kwargs)

        response: anthropic.types.Message = self._retry_with_backoff(_call)

        usage_dict = self._build_usage_dict(response.usage)
        logger.info(
            "complete_with_tools() OK — input=%d output=%d cost=$%.6f",
            usage_dict["input_tokens"],
            usage_dict["output_tokens"],
            usage_dict["estimated_cost_usd"],
        )
        return response

    def count_tokens(self, system: str, messages: list[dict]) -> int:
        """
        Return the token count for a request without making a real API call.

        Args:
            system: System prompt text.
            messages: Conversation history in Anthropic message format.

        Returns:
            Estimated token count as an integer.
        """
        try:
            result = self._client.messages.count_tokens(
                model=self.model,
                system=system,
                messages=messages,
            )
            return result.input_tokens
        except anthropic.APIError as exc:
            raise APIError(
                message=str(exc),
                status_code=getattr(exc, "status_code", None),
                retryable=False,
            ) from exc

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _retry_with_backoff(self, func: Any, *args: Any, **kwargs: Any) -> Any:
        """
        Run func(*args, **kwargs) with exponential back-off + jitter.

        Retries on RateLimitError, APIStatusError(529), and APIConnectionError.
        Never retries on status codes in {400, 401, 403, 404, 413}.
        Raises APIError after max_retries exhausted.
        """
        last_exc: Exception | None = None

        for attempt in range(self.max_retries):
            try:
                return func(*args, **kwargs)

            except anthropic.RateLimitError as exc:
                last_exc = exc
                # Honour Retry-After if present
                retry_after = self._parse_retry_after(exc)
                wait = retry_after if retry_after else (2 ** attempt) + random.random()
                logger.warning(
                    "RateLimitError on attempt %d/%d — waiting %.2fs",
                    attempt + 1,
                    self.max_retries,
                    wait,
                )
                if attempt < self.max_retries - 1:
                    time.sleep(wait)

            except anthropic.APIStatusError as exc:
                if exc.status_code in _NO_RETRY_CODES:
                    logger.error(
                        "Non-retryable APIStatusError %d: %s", exc.status_code, exc
                    )
                    raise APIError(
                        message=str(exc),
                        status_code=exc.status_code,
                        retryable=False,
                    ) from exc
                if exc.status_code == 529:
                    last_exc = exc
                    wait = (2 ** attempt) + random.random()
                    logger.warning(
                        "APIStatusError 529 (overloaded) on attempt %d/%d — waiting %.2fs",
                        attempt + 1,
                        self.max_retries,
                        wait,
                    )
                    if attempt < self.max_retries - 1:
                        time.sleep(wait)
                else:
                    logger.error("APIStatusError %d: %s", exc.status_code, exc)
                    raise APIError(
                        message=str(exc),
                        status_code=exc.status_code,
                        retryable=False,
                    ) from exc

            except anthropic.APIConnectionError as exc:
                last_exc = exc
                wait = (2 ** attempt) + random.random()
                logger.warning(
                    "APIConnectionError on attempt %d/%d — waiting %.2fs",
                    attempt + 1,
                    self.max_retries,
                    wait,
                )
                if attempt < self.max_retries - 1:
                    time.sleep(wait)

        # All retries exhausted
        logger.error("All %d retries exhausted. Last error: %s", self.max_retries, last_exc)
        raise APIError(
            message=f"API call failed after {self.max_retries} retries: {last_exc}",
            status_code=getattr(last_exc, "status_code", None),
            retryable=True,
        ) from last_exc

    def _calculate_cost(self, usage: anthropic.types.Usage) -> float:
        """
        Estimate USD cost from a Usage object.

        Rates (per million tokens):
            Input:       $3.00
            Output:      $15.00
            Cache write: $3.75
            Cache read:  $0.30
        """
        input_tokens = getattr(usage, "input_tokens", 0) or 0
        output_tokens = getattr(usage, "output_tokens", 0) or 0
        cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0

        cost = (
            (input_tokens / 1_000_000) * _PRICE_INPUT_PER_M
            + (output_tokens / 1_000_000) * _PRICE_OUTPUT_PER_M
            + (cache_write / 1_000_000) * _PRICE_CACHE_WRITE_PER_M
            + (cache_read / 1_000_000) * _PRICE_CACHE_READ_PER_M
        )
        return cost

    def _build_usage_dict(self, usage: anthropic.types.Usage) -> dict:
        """Convert a Usage object to a standardised dict with cost."""
        input_tokens = getattr(usage, "input_tokens", 0) or 0
        output_tokens = getattr(usage, "output_tokens", 0) or 0
        cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cache_read_tokens": cache_read,
            "cache_write_tokens": cache_write,
            "total_tokens": input_tokens + output_tokens,
            "estimated_cost_usd": self._calculate_cost(usage),
        }

    @staticmethod
    def _build_system_block(system: str, use_cache: bool) -> list[dict] | str:
        """Return system prompt in the correct format for the API call."""
        if use_cache:
            return [
                {
                    "type": "text",
                    "text": system,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        return system

    @staticmethod
    def _parse_retry_after(exc: anthropic.RateLimitError) -> float | None:
        """Extract Retry-After seconds from the exception headers, if present."""
        try:
            headers = exc.response.headers  # type: ignore[union-attr]
            value = headers.get("Retry-After") or headers.get("retry-after")
            if value:
                return float(value)
        except Exception:
            pass
        return None
