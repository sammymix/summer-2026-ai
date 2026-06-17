"""
week3-tools/tool_failures_demo.py

Demonstrates graceful tool failure handling.
Three deliberately unreliable tools, each returning error STRINGS
(never raising) so Claude can read and react to failures via tool_result.

Four scenarios showing Claude's recovery behaviour.

Run from repo root:
    source venv/bin/activate
    python week3-tools/tool_failures_demo.py
"""

import os
import random
import sys
import time
from pathlib import Path

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))

from modules.api_client import APIClient, APIError  # noqa: E402

# ── Sandbox config ────────────────────────────────────────────────────────────

SANDBOX_DIR = Path("week3-tools/sandbox").resolve()

# ── System prompt ─────────────────────────────────────────────────────────────

SYSTEM = """\
You are a helpful assistant with access to three tools: flaky_api_call, slow_api_call, \
and read_file_safe.

If a tool returns an error message (a string starting with "Error:"), do NOT retry \
the same tool call more than once. Instead, explain the situation clearly to the user \
and either suggest an alternative approach or ask if they would like you to try again.

Be transparent: tell the user exactly what failed and why.
"""

# ── Tool definitions ──────────────────────────────────────────────────────────

TOOLS: list[dict] = [
    {
        "name": "flaky_api_call",
        "description": (
            "Searches an external API for information on a query. "
            "Warning: this API is unreliable and may fail with a 503 error. "
            "If it fails, report the error to the user."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query string.",
                }
            },
            "required": ["query"],
        },
    },
    {
        "name": "slow_api_call",
        "description": (
            "Performs a search that may take several seconds. "
            "May time out on complex or broad queries. "
            "Suggest a more specific query if a timeout occurs."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query string.",
                }
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_file_safe",
        "description": (
            "Reads a text file from the sandboxed directory (week3-tools/sandbox/). "
            "Pass the filename or relative path. Returns file contents or an error "
            "string if the file does not exist, is too large, or is outside the sandbox."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "Filename or relative path within the sandbox.",
                }
            },
            "required": ["filepath"],
        },
    },
]

# ── Tool implementations ──────────────────────────────────────────────────────


def flaky_api_call(query: str) -> str:
    """
    Simulates an unreliable external API — fails 50 % of the time.

    CRITICAL: never raises. Returns an error string on failure so Claude
    receives it as a tool_result and can reason about what to do next.

    Args:
        query: Search query string.

    Returns:
        Mock search results, or an error string on simulated failure.
    """
    if random.random() < 0.5:
        return (
            "Error: API request failed (503 Service Unavailable). "
            "The search service is temporarily down."
        )
    return (
        f"Search results for '{query}': "
        f"[Mock result — recent advances in {query} include several "
        f"papers published in 2025-2026 covering practical applications "
        f"and theoretical foundations.]"
    )


def slow_api_call(query: str) -> str:
    """
    Simulates a high-latency API with a 30 % chance of timing out.

    Uses time.sleep(0.5) for demo purposes; in production this would be 3+ seconds.
    Timeout is simulated randomly (30 % chance) rather than based on actual wall-clock
    time, keeping the demo fast while still showing the error path.

    Args:
        query: Search query string.

    Returns:
        Mock search results, or a timeout error string.
    """
    # In production: time.sleep(3+) and check elapsed vs deadline
    time.sleep(0.5)  # brief simulated latency (production would be 3+ seconds)
    if random.random() < 0.30:
        return (
            "Error: Request timed out after 3 seconds. "
            "Try a more specific query."
        )
    return (
        f"Slow search results for '{query}': "
        f"[Found 42 results after brief delay — top result: "
        f"'Understanding {query}: A Comprehensive Guide (2026)']"
    )


def read_file_safe(filepath: str) -> str:
    """
    Read a text file from the sandboxed directory.

    Enforces a strict path sandbox using Path.resolve() + is_relative_to().
    Never raises — returns descriptive error strings on all failure modes.

    Args:
        filepath: Filename or relative path within the sandbox.

    Returns:
        File contents as a string, or a descriptive error string.
    """
    try:
        resolved = (SANDBOX_DIR / filepath).resolve()
    except (ValueError, OSError):
        return f"Error: access denied — '{filepath}' is not a valid path."

    if not resolved.is_relative_to(SANDBOX_DIR):
        return (
            f"Error: access denied — '{filepath}' resolves outside the sandbox. "
            f"Only files within week3-tools/sandbox/ may be read."
        )
    if not resolved.exists():
        return f"Error: file not found — '{filepath}' does not exist in the sandbox."

    size = resolved.stat().st_size
    if size > 10_240:
        return (
            f"Error: file too large — '{filepath}' is {size} bytes "
            f"(limit is 10 240 bytes / 10 KB)."
        )
    return resolved.read_text(encoding="utf-8")


# ── Tool registry ─────────────────────────────────────────────────────────────

TOOL_FUNCTIONS: dict[str, callable] = {
    "flaky_api_call": flaky_api_call,
    "slow_api_call":  slow_api_call,
    "read_file_safe": read_file_safe,
}

# ── Conversation loop ─────────────────────────────────────────────────────────


def run_with_tool_failures(client: APIClient, user_message: str) -> str:
    """
    Run a single-turn conversation with the three unreliable tools.

    Implements the standard tool loop: call API → if tool_use, execute all
    tool functions and send results back → repeat until stop_reason != tool_use.
    Prints labelled steps so you can follow what Claude does at each stage.

    Args:
        client: Initialised APIClient instance.
        user_message: The user's question or instruction.

    Returns:
        Claude's final text response.
    """
    history: list[dict] = [{"role": "user", "content": user_message}]
    api_call = 0

    while True:
        api_call += 1
        print(f"  [API call #{api_call}]", flush=True)

        response = client._client.messages.create(
            model=client.model,
            max_tokens=1024,
            system=SYSTEM,
            tools=TOOLS,
            messages=history,
        )

        u = response.usage
        print(
            f"  [stop_reason={response.stop_reason}  "
            f"tokens: in={u.input_tokens} out={u.output_tokens}]",
            flush=True,
        )

        if response.stop_reason != "tool_use":
            history.append({"role": "assistant", "content": response.content})
            final_text = next(
                (b.text for b in response.content if hasattr(b, "text")),
                "(no text)",
            )
            return final_text

        # ── Execute all tool_use blocks ───────────────────────────────────
        tool_use_blocks = [b for b in response.content if b.type == "tool_use"]
        print(f"  [{len(tool_use_blocks)} tool call(s) requested]", flush=True)

        tool_results: list[dict] = []
        for block in tool_use_blocks:
            fn = TOOL_FUNCTIONS.get(block.name)
            if fn is None:
                result_str = f"Error: unknown tool '{block.name}'"
            else:
                print(f"  [tool] {block.name}({block.input})", flush=True)
                result_str = fn(**block.input)
                preview = result_str[:120] + ("..." if len(result_str) > 120 else "")
                print(f"  [result] {preview!r}", flush=True)

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": result_str,
            })

        history.append({"role": "assistant", "content": response.content})
        history.append({"role": "user", "content": tool_results})


# ── Scenarios ─────────────────────────────────────────────────────────────────


def run_scenario(client: APIClient, label: str, message: str, runs: int = 1) -> None:
    """Run a labelled scenario, optionally multiple times for random outcomes."""
    sep = "-" * 60
    print(f"\n{'=' * 60}")
    print(f"SCENARIO: {label}")
    if runs > 1:
        print(f"(running {runs} times to observe random outcomes)")
    print("=" * 60)

    for i in range(1, runs + 1):
        if runs > 1:
            print(f"\n  --- Run {i}/{runs} ---")
        print(f"  User: {message!r}\n")
        answer = run_with_tool_failures(client, message)
        print(f"\n  Claude: {answer}\n")
        if i < runs:
            print(sep)


def main() -> None:
    """Run all four tool-failure scenarios."""
    client = APIClient()

    # Scenario 1: Flaky API — 3 runs to observe both success and failure paths
    run_scenario(
        client,
        label="1. flaky_api_call (50% failure rate) — 3 runs",
        message="Search for information about quantum computing using flaky_api_call",
        runs=3,
    )

    # Scenario 2: Slow API with timeout risk — 3 runs
    run_scenario(
        client,
        label="2. slow_api_call (30% timeout rate) — 3 runs",
        message="Look up something using slow_api_call with query 'machine learning'",
        runs=3,
    )

    # Scenario 3: Nonexistent file — single run, deterministic failure
    run_scenario(
        client,
        label="3. read_file_safe — nonexistent file (deterministic failure)",
        message="Read the file sandbox/does_not_exist.txt",
        runs=1,
    )

    # Scenario 4: The agentic recovery test.
    # Claude should attempt does_not_exist.txt, see the error, then
    # try project_notes.txt on its own — two tool calls in one turn.
    run_scenario(
        client,
        label="4. read_file_safe — failure + within-turn recovery",
        message=(
            "Read sandbox/does_not_exist.txt, and if that doesn't work, "
            "read sandbox/project_notes.txt instead."
        ),
        runs=1,
    )

    print("\n" + "=" * 60)
    print("Key things to look for in the output above:")
    print("  Scenario 1: on failure — does Claude explain and offer to retry?")
    print("  Scenario 2: on timeout — does Claude suggest a more specific query?")
    print("  Scenario 3: does Claude describe the missing file error clearly?")
    print("  Scenario 4: did Claude call read_file_safe TWICE (fail then recover)?")
    print("=" * 60)


if __name__ == "__main__":
    main()
