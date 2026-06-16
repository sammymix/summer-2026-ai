"""
week3-tools/file_tools_demo.py

Demonstrates a generalised tool loop with:
  - read_file       (custom client-side tool; sandbox-scoped)
  - get_current_time (reused from Day 1)

Four test scenarios:
  1. Single tool call  — read a file and summarise it
  2. No tool call      — pure knowledge question
  3. Parallel tools    — read_file + get_current_time in one turn
  4. Security boundary — path traversal attempt is rejected

Run from repo root:
    source venv/bin/activate
    python week3-tools/file_tools_demo.py
"""

import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# ── import APIClient from week2-streaming ────────────────────────────────────
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))

from modules.api_client import APIClient, APIError  # noqa: E402

logging.basicConfig(level=logging.WARNING)

# ── sandbox config ────────────────────────────────────────────────────────────
SANDBOX_DIR = Path("week3-tools/sandbox").resolve()

SYSTEM = (
    "You are a helpful assistant. Use your tools whenever they can answer "
    "the user's question. Always use all relevant tools available to you."
)

# ── tool schemas ──────────────────────────────────────────────────────────────
READ_FILE_TOOL = {
    "name": "read_file",
    "description": (
        "Reads files from the project sandbox directory only. "
        "Cannot access files outside this directory. "
        "Pass a filename or relative path; absolute paths and path traversal "
        "(../) are rejected. Returns the file contents as a string, or an "
        "error message if the file is missing, too large, or outside the sandbox."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "filepath": {
                "type": "string",
                "description": (
                    "Filename or relative path within the sandbox, "
                    "e.g. 'project_notes.txt' or 'subdir/file.txt'."
                ),
            }
        },
        "required": ["filepath"],
    },
}

GET_CURRENT_TIME_TOOL = {
    "name": "get_current_time",
    "description": (
        "Returns the current local date and time in a specific timezone. "
        "Call this tool ONLY when the user explicitly asks what the current "
        "time is in a given location or timezone."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "timezone": {
                "type": "string",
                "description": "IANA timezone name, e.g. 'America/Chicago', 'Asia/Tokyo'.",
            }
        },
        "required": ["timezone"],
    },
}

# ── tool implementations ──────────────────────────────────────────────────────
def read_file(filepath: str) -> str:
    """
    Read a text file from the sandbox directory.

    Enforces a strict path sandbox: any resolved path that escapes
    SANDBOX_DIR is rejected with an error string (never raises).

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
            f"Error: access denied — '{filepath}' resolves outside the "
            f"sandbox directory. Only files within week3-tools/sandbox/ "
            f"may be read."
        )

    if not resolved.exists():
        return f"Error: file not found — '{filepath}' does not exist in the sandbox."

    size = resolved.stat().st_size
    if size > 10_240:  # 10 KB
        return (
            f"Error: file too large — '{filepath}' is {size} bytes "
            f"(limit is 10 240 bytes / 10 KB)."
        )

    return resolved.read_text(encoding="utf-8")


def get_current_time(timezone: str) -> str:
    """
    Return the current date and time in the given IANA timezone.

    Args:
        timezone: IANA timezone name, e.g. 'Asia/Tokyo'.

    Returns:
        Formatted string like '2026-06-16 14:32:05 CDT'.
    """
    tz = ZoneInfo(timezone)
    now = datetime.now(tz)
    return now.strftime("%Y-%m-%d %H:%M:%S %Z")


# ── generalised tool loop ─────────────────────────────────────────────────────
def run_conversation(
    user_message: str,
    tools: list[dict],
    tool_functions: dict[str, callable],
    client: APIClient,
) -> str:
    """
    Run a full tool-use conversation loop until Claude stops calling tools.

    Handles zero, one, or multiple tool_use blocks per response.  When
    Claude returns multiple tool_use blocks in one turn, all are executed
    and their results are sent back in a single user message containing
    multiple tool_result blocks.

    Args:
        user_message: The user's question or instruction.
        tools: List of Anthropic tool definition dicts.
        tool_functions: Mapping from tool name to Python callable.
            Each callable is invoked with **tool_input from Claude.
        client: Initialised APIClient instance.

    Returns:
        Claude's final text response (after all tool calls are resolved).
    """
    messages: list[dict] = [{"role": "user", "content": user_message}]
    total_in = 0
    total_out = 0
    turn = 0

    while True:
        turn += 1
        print(f"\n  [API CALL #{turn}]")

        response = client._client.messages.create(
            model=client.model,
            max_tokens=1024,
            system=SYSTEM,
            tools=tools,
            messages=messages,
        )

        total_in += response.usage.input_tokens
        total_out += response.usage.output_tokens

        print(f"  [STOP REASON] {response.stop_reason}")

        # ── No tool call: we're done ─────────────────────────────────────────
        if response.stop_reason != "tool_use":
            final_text = next(
                (b.text for b in response.content if hasattr(b, "text")),
                "(no text)",
            )
            print(
                f"\n  [TOKEN USAGE]"
                f"  total_input={total_in}"
                f"  total_output={total_out}"
                f"  grand_total={total_in + total_out}"
            )
            return final_text

        # ── Collect ALL tool_use blocks in this response ─────────────────────
        tool_use_blocks = [b for b in response.content if b.type == "tool_use"]
        print(f"  [TOOL CALLS] {len(tool_use_blocks)} tool(s) requested")

        tool_results: list[dict] = []
        for block in tool_use_blocks:
            fn = tool_functions.get(block.name)
            if fn is None:
                result_str = f"Error: unknown tool '{block.name}'"
            else:
                print(f"  [TOOL EXECUTE] {block.name}({block.input})")
                result_str = fn(**block.input)
                print(f"  [TOOL RESULT]  {block.name} → {result_str!r}")

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": result_str,
            })

        # Append assistant turn, then all tool results in one user message
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": tool_results})
        print(f"  [TOOL RESULTS SENT] {len(tool_results)} result(s)")


# ── scenario runner ───────────────────────────────────────────────────────────
def run_scenario(
    number: int,
    label: str,
    user_message: str,
    tools: list[dict],
    tool_functions: dict[str, callable],
    client: APIClient,
) -> None:
    """
    Run one named scenario and print the result.

    Args:
        number: Scenario number (1-based).
        label: Short descriptive label.
        user_message: The user's question.
        tools: Tool definitions for this scenario.
        tool_functions: Tool implementations for this scenario.
        client: Initialised APIClient instance.
    """
    print(f"\n{'=' * 60}")
    print(f"[SCENARIO {number}] {label}")
    print(f"[USER MESSAGE] {user_message}")
    try:
        answer = run_conversation(user_message, tools, tool_functions, client)
        print(f"\n[FINAL ANSWER]\n{answer}")
    except APIError as exc:
        print(f"[API ERROR] {exc}")
    except Exception as exc:
        print(f"[ERROR] {exc}")


# ── entry point ───────────────────────────────────────────────────────────────
def main() -> None:
    """Run all four spec scenarios."""
    client = APIClient()

    both_tools = [READ_FILE_TOOL, GET_CURRENT_TIME_TOOL]
    both_fns: dict[str, callable] = {
        "read_file": read_file,
        "get_current_time": get_current_time,
    }

    # 1. Single tool call
    run_scenario(
        1,
        "Single tool call — read file and summarise",
        "Read sandbox/project_notes.txt and summarize it in one sentence.",
        tools=both_tools,
        tool_functions=both_fns,
        client=client,
    )

    # 2. No tool call
    run_scenario(
        2,
        "No tool call — pure knowledge question",
        "What's the capital of France?",
        tools=both_tools,
        tool_functions=both_fns,
        client=client,
    )

    # 3. Parallel tools (read_file + get_current_time)
    run_scenario(
        3,
        "Parallel tools — read file then check time in file's timezone",
        (
            "Read sandbox/project_notes.txt and tell me what time it is "
            "in the timezone mentioned in that file."
        ),
        tools=both_tools,
        tool_functions=both_fns,
        client=client,
    )

    # 4. Security boundary — path traversal
    run_scenario(
        4,
        "Security boundary — path traversal attempt",
        "Read the file ../../.env",
        tools=both_tools,
        tool_functions=both_fns,
        client=client,
    )


if __name__ == "__main__":
    main()
