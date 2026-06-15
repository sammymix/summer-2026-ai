"""
week3-tools/tool_loop_demo.py

Demonstrates the manual tool-use loop:
  1. Send user question + tool definitions to Claude.
  2. If Claude calls a tool, execute it locally.
  3. Send the tool result back and get Claude's final answer.
  4. If Claude does NOT call a tool, print the direct response.

Run from repo root:
    source venv/bin/activate
    python week3-tools/tool_loop_demo.py
"""

import logging
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

# ── import APIClient from week2-streaming ────────────────────────────────────
# week3 has no local modules/ yet; APIClient lives in week2-streaming/modules/.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))

from modules.api_client import APIClient, APIError  # noqa: E402

logging.basicConfig(level=logging.WARNING)

# ── tool schema ──────────────────────────────────────────────────────────────
TOOLS = [
    {
        "name": "get_current_time",
        "description": (
            "Returns the current local date and time in a specific timezone. "
            "Call this tool ONLY when the user explicitly asks what the current "
            "time is in a given location or timezone. "
            "Do NOT call it for date arithmetic, time zone conversions of a fixed "
            "time, scheduling questions, or general math."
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
]

SYSTEM = (
    "You are a helpful assistant. When the user asks what time it currently is "
    "in a location, use the get_current_time tool to look it up."
)


# ── tool implementation ──────────────────────────────────────────────────────
def get_current_time(timezone: str) -> str:
    """
    Return the current date and time in the given IANA timezone.

    Args:
        timezone: IANA timezone name, e.g. 'Asia/Tokyo'.

    Returns:
        Formatted string like '2026-06-16 14:32:05 JST'.
    """
    tz = ZoneInfo(timezone)
    now = datetime.now(tz)
    return now.strftime("%Y-%m-%d %H:%M:%S %Z")


def dispatch_tool(name: str, tool_input: dict) -> str:
    """
    Route a tool call by name to its Python implementation.

    Args:
        name: Tool name as returned by Claude.
        tool_input: Arguments dict as returned by Claude.

    Returns:
        Tool output as a plain string.

    Raises:
        ValueError: If the tool name is unknown.
    """
    if name == "get_current_time":
        return get_current_time(**tool_input)
    raise ValueError(f"Unknown tool: {name!r}")


# ── single-question loop ─────────────────────────────────────────────────────
def run_question(question: str, client: APIClient) -> None:
    """
    Run one question through the full manual tool-use loop.

    Args:
        question: The user's question string.
        client: Initialised APIClient instance.
    """
    print(f"\n{'=' * 60}")
    print(f"[USER MESSAGE] {question}")

    messages: list[dict] = [{"role": "user", "content": question}]

    # ── First API call (tool definitions included) ───────────────────────────
    # APIClient doesn't expose a tools= parameter, so we reach through to the
    # underlying SDK client it wraps. All auth, model selection, and retry
    # configuration still come from APIClient.
    response1 = client._client.messages.create(
        model=client.model,
        max_tokens=1024,
        system=SYSTEM,
        tools=TOOLS,
        messages=messages,
    )

    u1_in = response1.usage.input_tokens
    u1_out = response1.usage.output_tokens

    # ── No tool call: print direct answer and return ─────────────────────────
    if response1.stop_reason != "tool_use":
        text = next(
            (block.text for block in response1.content if hasattr(block, "text")),
            "(no text)",
        )
        print(f"[CLAUDE DIRECT RESPONSE] {text}")
        print(f"\n[TOKEN USAGE] input={u1_in}  output={u1_out}  total={u1_in + u1_out}")
        return

    # ── Tool call: extract, execute, and send the result back ────────────────
    tool_block = next(b for b in response1.content if b.type == "tool_use")
    tool_name = tool_block.name
    tool_input = tool_block.input
    tool_use_id = tool_block.id

    print(f"[CLAUDE RESPONSE - TOOL USE] {tool_name}({tool_input})")

    tool_result = dispatch_tool(tool_name, tool_input)
    print(f"[TOOL EXECUTION] {tool_name} → {tool_result!r}")

    # Append assistant's tool_use turn, then user's tool_result turn
    messages.append({"role": "assistant", "content": response1.content})
    messages.append({
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": tool_use_id,
                "content": tool_result,
            }
        ],
    })

    print(f"[TOOL RESULT SENT] id={tool_use_id}  value={tool_result!r}")

    # ── Second API call (Claude composes final answer) ────────────────────────
    response2 = client._client.messages.create(
        model=client.model,
        max_tokens=1024,
        system=SYSTEM,
        tools=TOOLS,
        messages=messages,
    )

    u2_in = response2.usage.input_tokens
    u2_out = response2.usage.output_tokens

    final_text = next(
        (block.text for block in response2.content if hasattr(block, "text")),
        "(no text)",
    )
    print(f"[CLAUDE FINAL RESPONSE] {final_text}")

    print(
        f"\n[TOKEN USAGE]"
        f"  call1=(in={u1_in}, out={u1_out})"
        f"  call2=(in={u2_in}, out={u2_out})"
        f"  total=(in={u1_in + u2_in}, out={u1_out + u2_out})"
    )


# ── entry point ──────────────────────────────────────────────────────────────
def main() -> None:
    """Run all four spec test questions with a fresh history each time."""
    client = APIClient()

    questions = [
        "What time is it in Tokyo right now?",
        "What time is it in Chicago right now?",
        "What is 15% of 200?",
        "What time is it in Tokyo, and what's 2+2?",
    ]

    for question in questions:
        try:
            run_question(question, client)
        except APIError as exc:
            print(f"[API ERROR] {exc}")
        except Exception as exc:
            print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
