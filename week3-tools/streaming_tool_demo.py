"""
week3-tools/streaming_tool_demo.py

Standalone demo of modules/streaming_tool_loop.stream_with_tools().

Runs three test conversations against an AsyncAnthropic client, printing
every SSE event as it arrives so you can see streaming happen in real time.

Test cases:
    1. "What time is it in Tokyo?"
       — one tool round (get_current_time), then final answer
    2. "Read project_notes.txt and tell me what time it is in the timezone mentioned there"
       — two tool rounds: read_file → get_current_time → final answer
    3. "What's 2+2?"
       — zero tool rounds; Claude answers directly with no [TOOL_USE] events

Usage (from repo root):
    source venv/bin/activate
    python week3-tools/streaming_tool_demo.py
"""

import asyncio
import os
import sys
from pathlib import Path

import anthropic

# Make top-level modules/ importable when run from any directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.tool_assistant import TOOL_FUNCTIONS, TOOLS
from modules.streaming_tool_loop import stream_with_tools

MODEL = "claude-sonnet-4-5"
SYSTEM_BLOCK = [
    {
        "type": "text",
        "text": (
            "You are a helpful assistant with access to tools. "
            "Use tools when needed to answer accurately. "
            "Be concise."
        ),
    }
]

# ── Event display ─────────────────────────────────────────────────────────────

# ANSI colour codes for readability in the terminal
_RESET  = "\033[0m"
_GREY   = "\033[90m"
_CYAN   = "\033[96m"
_YELLOW = "\033[93m"
_GREEN  = "\033[92m"
_RED    = "\033[91m"
_BOLD   = "\033[1m"


def _colour_event(raw: str) -> str:
    """Return a coloured representation of one SSE line for terminal display."""
    # raw is e.g. "data: [TOOL_USE] {...}" or "data: hello"
    payload = raw.removeprefix("data: ")

    if payload.startswith("[TOOL_USE]"):
        return f"{_YELLOW}{raw}{_RESET}"
    if payload.startswith("[TOOL_RESULT]"):
        return f"{_CYAN}{raw}{_RESET}"
    if payload.startswith("[USAGE]"):
        return f"{_GREEN}{raw}{_RESET}"
    if payload.startswith("[DONE]"):
        return f"{_BOLD}{_GREEN}{raw}{_RESET}"
    if payload.startswith("[ERROR]"):
        return f"{_RED}{raw}{_RESET}"
    # Plain text token — dim so you can distinguish from metadata
    return f"{_GREY}{raw}{_RESET}"


# ── Conversation runner ───────────────────────────────────────────────────────

async def run_conversation(
    client: anthropic.AsyncAnthropic,
    label: str,
    user_message: str,
) -> None:
    """
    Run one test conversation and print each SSE event as it arrives.

    Args:
        client: Initialised AsyncAnthropic instance.
        label: Short description printed as a header before the conversation.
        user_message: The user turn to send.
    """
    separator = "─" * 60
    print(f"\n{_BOLD}{separator}{_RESET}")
    print(f"{_BOLD}Conversation: {label}{_RESET}")
    print(f"User: {user_message}")
    print(separator)

    messages = [{"role": "user", "content": user_message}]

    cumulative_input = 0
    cumulative_output = 0
    round_count = 0
    tool_use_seen = False

    async for event in stream_with_tools(
        client=client,
        messages=messages,
        system_block=SYSTEM_BLOCK,
        tools=TOOLS,
        tool_functions=TOOL_FUNCTIONS,
        model=MODEL,
        max_tokens=1024,
        max_rounds=5,
    ):
        # event is "data: ...\n\n"
        # Strip trailing newlines for clean single-line display
        display_line = event.rstrip("\n")
        print(_colour_event(display_line), flush=True)

        payload = event.removeprefix("data: ").strip()

        if payload.startswith("[TOOL_USE]"):
            tool_use_seen = True
            round_count += 1

        if payload.startswith("[USAGE]"):
            # Format: "input,output"
            try:
                inp_str, out_str = payload.removeprefix("[USAGE] ").split(",")
                cumulative_input = int(inp_str)
                cumulative_output = int(out_str)
            except ValueError:
                pass

    print(separator)
    print(f"  Tool rounds : {round_count}")
    print(f"  Tool use    : {'yes' if tool_use_seen else 'no (direct answer)'}")
    print(f"  Input tokens: {cumulative_input}")
    print(f"  Output tokens: {cumulative_output}")
    print(f"  Total tokens: {cumulative_input + cumulative_output}")


# ── Entry point ───────────────────────────────────────────────────────────────

async def main() -> None:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print(f"{_RED}Error: ANTHROPIC_API_KEY is not set.{_RESET}", file=sys.stderr)
        sys.exit(1)

    client = anthropic.AsyncAnthropic(api_key=api_key)

    print(f"\n{_BOLD}=== streaming_tool_loop demo ==={_RESET}")
    print(f"Model : {MODEL}")
    print(f"Tools : {[t['name'] for t in TOOLS]}")

    await run_conversation(
        client,
        label="1 — Single tool round",
        user_message="What time is it in Tokyo?",
    )

    await run_conversation(
        client,
        label="2 — Multi-round (read file → get time)",
        user_message=(
            "Read project_notes.txt and tell me what time it is "
            "in the timezone mentioned there."
        ),
    )

    await run_conversation(
        client,
        label="3 — Zero tool rounds (direct answer)",
        user_message="What's 2+2?",
    )


if __name__ == "__main__":
    asyncio.run(main())
