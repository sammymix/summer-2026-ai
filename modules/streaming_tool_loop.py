"""
modules/streaming_tool_loop.py

Async streaming tool-use loop for Server-Sent Events (SSE).

Public API:
    stream_with_tools(client, messages, system_block, tools,
                      tool_functions, model, max_tokens, max_rounds)
        → AsyncGenerator[str, None]

Yields SSE-formatted strings (each ending in \\n\\n):
    data: <token>                              — text token from Claude
    data: [TOOL_USE] {"name": ..., "input": ...}   — tool call about to execute
    data: [TOOL_RESULT] {"name": ..., "result": ...} — result (truncated to 500 chars)
    data: [USAGE] <input>,<output>             — cumulative tokens, final round only
    data: [DONE]                               — stream complete
    data: [ERROR] <message>                    — unrecoverable error

Retry policy (mirrors week2-streaming/modules/api_client.py):
    - Retries RateLimitError, APIStatusError(529), APIConnectionError
    - Never retries 400, 401, 403, 404, 413
    - Retry is only attempted before the stream opens — once tokens are
      flowing, a mid-stream error is surfaced as an [ERROR] event
    - Exponential back-off with jitter; honours Retry-After header

Tool execution:
    - Imports TOOLS and TOOL_FUNCTIONS from modules.tool_assistant — reuse, don't redefine
    - Callers may pass any subset/superset of those tools
    - Each tool_use block is executed via tool_functions[name](**input)
    - Exceptions are caught and surfaced as error strings in tool_result content
      so Claude can reason about the failure
    - Full result string goes to Claude; SSE event truncates to 500 chars

No if __name__ == "__main__" block — import-only module.
"""

import asyncio
import json
import logging
import random
from collections.abc import AsyncGenerator

import anthropic

from modules.tool_assistant import TOOL_FUNCTIONS, TOOLS

logger = logging.getLogger(__name__)

# Status codes that are permanent failures — never retry (mirrors api_client.py)
_NO_RETRY_CODES = {400, 401, 403, 404, 413}
_MAX_RETRIES = 4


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


async def stream_with_tools(
    client: anthropic.AsyncAnthropic,
    messages: list[dict],
    system_block: list[dict],
    tools: list[dict],
    tool_functions: dict[str, callable],
    model: str,
    max_tokens: int = 1024,
    max_rounds: int = 5,
) -> AsyncGenerator[str, None]:
    """
    Async generator that streams a tool-use conversation as SSE events.

    Runs up to max_rounds of streaming + tool execution. Each round opens a
    streaming API call, yields text tokens as they arrive, then — if
    stop_reason is "tool_use" — executes each tool, appends results to the
    message history, and starts a new round. Yields a cumulative [USAGE]
    event and [DONE] when Claude produces a final text response.

    Retry logic applies only before the first byte of each streaming round.
    Once tokens are flowing, errors surface as [ERROR] events instead of
    retrying, to avoid duplicate output.

    Args:
        client: Initialised anthropic.AsyncAnthropic instance.
        messages: Conversation history in Anthropic message format. Not
            mutated; an internal copy is extended across rounds.
        system_block: System prompt as a list of content block dicts, e.g.
            [{"type": "text", "text": "...", "cache_control": {"type": "ephemeral"}}].
            Pass a plain string if caching is not needed — the API accepts both.
        tools: List of Anthropic tool definition dicts. Defaults available in
            modules.tool_assistant.TOOLS; callers may pass any subset/superset.
        tool_functions: Mapping from tool name to Python callable. Each
            callable is invoked with **block.input when Claude calls the tool.
            modules.tool_assistant.TOOL_FUNCTIONS is the canonical source.
        model: Model ID string, e.g. "claude-sonnet-4-5".
        max_tokens: Maximum tokens to generate per round.
        max_rounds: Maximum tool-use rounds before yielding [ERROR] and
            stopping. Prevents infinite loops if Claude does not converge.
            Default is 5.

    Yields:
        SSE-formatted strings, each ending with "\\n\\n":
            "data: <token>\\n\\n"                         — text token
            "data: [TOOL_USE] {...}\\n\\n"                — tool about to run
            "data: [TOOL_RESULT] {...}\\n\\n"             — tool result (≤500 chars)
            "data: [USAGE] <input>,<output>\\n\\n"        — cumulative token counts
            "data: [DONE]\\n\\n"                          — stream complete
            "data: [ERROR] <message>\\n\\n"               — unrecoverable error
    """
    working_messages = list(messages)
    cumulative_input = 0
    cumulative_output = 0

    for round_num in range(max_rounds):
        logger.debug(
            "stream_with_tools round=%d messages=%d",
            round_num + 1,
            len(working_messages),
        )

        final_message: anthropic.types.Message | None = None
        last_exc: Exception | None = None

        for attempt in range(_MAX_RETRIES):
            opened = False
            try:
                async with client.messages.stream(
                    model=model,
                    max_tokens=max_tokens,
                    system=system_block,
                    tools=tools,
                    messages=working_messages,
                ) as stream:
                    opened = True
                    async for text in stream.text_stream:
                        yield f"data: {text}\n\n"
                    final_message = await stream.get_final_message()

                # Stream completed successfully — break retry loop
                last_exc = None
                break

            except anthropic.RateLimitError as exc:
                if opened:
                    # Tokens already sent — cannot retry without duplicates
                    logger.error("RateLimitError mid-stream round=%d: %s", round_num + 1, exc)
                    yield f"data: [ERROR] Rate limit error mid-stream: {exc}\n\n"
                    return

                last_exc = exc
                retry_after = _parse_retry_after(exc)
                wait = retry_after if retry_after else (2 ** attempt) + random.random()
                logger.warning(
                    "RateLimitError on round=%d attempt=%d/%d — waiting %.2fs",
                    round_num + 1,
                    attempt + 1,
                    _MAX_RETRIES,
                    wait,
                )
                if attempt < _MAX_RETRIES - 1:
                    await asyncio.sleep(wait)

            except anthropic.APIStatusError as exc:
                if opened:
                    logger.error(
                        "APIStatusError %d mid-stream round=%d: %s",
                        exc.status_code,
                        round_num + 1,
                        exc,
                    )
                    yield f"data: [ERROR] API error mid-stream ({exc.status_code}): {exc}\n\n"
                    return

                if exc.status_code in _NO_RETRY_CODES:
                    logger.error(
                        "Non-retryable APIStatusError %d round=%d: %s",
                        exc.status_code,
                        round_num + 1,
                        exc,
                    )
                    yield f"data: [ERROR] API error ({exc.status_code}): {exc}\n\n"
                    return

                last_exc = exc
                wait = (2 ** attempt) + random.random()
                logger.warning(
                    "APIStatusError %d on round=%d attempt=%d/%d — waiting %.2fs",
                    exc.status_code,
                    round_num + 1,
                    attempt + 1,
                    _MAX_RETRIES,
                    wait,
                )
                if attempt < _MAX_RETRIES - 1:
                    await asyncio.sleep(wait)

            except anthropic.APIConnectionError as exc:
                if opened:
                    logger.error(
                        "APIConnectionError mid-stream round=%d: %s", round_num + 1, exc
                    )
                    yield f"data: [ERROR] Connection error mid-stream: {exc}\n\n"
                    return

                last_exc = exc
                wait = (2 ** attempt) + random.random()
                logger.warning(
                    "APIConnectionError on round=%d attempt=%d/%d — waiting %.2fs",
                    round_num + 1,
                    attempt + 1,
                    _MAX_RETRIES,
                    wait,
                )
                if attempt < _MAX_RETRIES - 1:
                    await asyncio.sleep(wait)

        if final_message is None:
            logger.error(
                "All %d retries exhausted on round=%d. Last error: %s",
                _MAX_RETRIES,
                round_num + 1,
                last_exc,
            )
            yield f"data: [ERROR] Stream failed after {_MAX_RETRIES} retries: {last_exc}\n\n"
            return

        # Accumulate token usage across rounds
        u = final_message.usage
        cumulative_input += u.input_tokens
        cumulative_output += (u.output_tokens or 0)
        logger.debug(
            "round=%d stop_reason=%s input=%d output=%d cumulative_in=%d cumulative_out=%d",
            round_num + 1,
            final_message.stop_reason,
            u.input_tokens,
            u.output_tokens,
            cumulative_input,
            cumulative_output,
        )

        if final_message.stop_reason != "tool_use":
            # Conversation complete — emit cumulative usage and finish
            yield f"data: [USAGE] {cumulative_input},{cumulative_output}\n\n"
            yield "data: [DONE]\n\n"
            return

        # ── Tool execution round ────────────────────────────────────────────
        tool_results: list[dict] = []

        for block in final_message.content:
            if not hasattr(block, "type") or block.type != "tool_use":
                continue

            yield f"data: [TOOL_USE] {json.dumps({'name': block.name, 'input': block.input})}\n\n"

            fn = tool_functions.get(block.name)
            if fn is None:
                result_str = f"Error: unknown tool '{block.name}'"
                logger.warning("Unknown tool requested: %s", block.name)
            else:
                logger.debug("tool_call name=%s input=%r", block.name, block.input)
                try:
                    result_str = str(fn(**block.input))
                except Exception as exc:
                    result_str = f"Error executing {block.name}: {exc}"
                    logger.warning(
                        "Tool execution failed name=%s: %s", block.name, exc, exc_info=True
                    )
                logger.debug("tool_result name=%s result=%r", block.name, result_str)

            # SSE event truncated to avoid flooding the event stream;
            # full result still goes to Claude via tool_results below
            truncated = result_str[:500]
            yield (
                f"data: [TOOL_RESULT] "
                f"{json.dumps({'name': block.name, 'result': truncated})}\n\n"
            )

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": result_str,  # full result — Claude needs context to reason
            })

        # Append assistant turn + all tool results in one user turn (API requirement)
        working_messages = working_messages + [
            {"role": "assistant", "content": final_message.content},
            {"role": "user", "content": tool_results},
        ]

    # Fell through all rounds without a terminal stop_reason
    logger.error("max_rounds=%d exceeded without converging", max_rounds)
    yield f"data: [ERROR] Too many tool-use rounds (max_rounds={max_rounds})\n\n"
