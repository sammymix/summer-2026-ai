import os
import sys
import json
import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from modules.conversation_store import ConversationStore

# week2-streaming/modules is where APIClient lives. Hyphenated directory names
# can't be imported as packages (see CLAUDE.md known mistakes), so we add the
# directory to sys.path and import the module directly.
sys.path.insert(0, str(Path(__file__).parent.parent / "week2-streaming"))
from modules.api_client import APIClient, APIError

SYSTEM_PROMPT = (
    "You are a sharp startup technical advisor. Be direct and actionable. "
    "Prefer Python examples. Think like a founder. Be concise — "
    "max 3 paragraphs unless the user asks for more detail."
)

# UX: fail fast with a clear message instead of a cryptic SDK error on first call
if not os.getenv("ANTHROPIC_API_KEY"):
    sys.exit("Error: ANTHROPIC_API_KEY is not set.")

client = APIClient()


def call_stream(history: list) -> tuple[str, dict]:
    """
    Stream one turn through APIClient.

    APIClient.stream() already retries with exponential backoff + jitter
    internally (see api_client.py._retry_with_backoff), so no retry loop is
    needed here — this function just consumes the generator. Per CLAUDE.md:
    mid-stream retry isn't meaningful, only the initial connection is retried.
    """
    print("Assistant: ", end="", flush=True)
    full_text = ""
    usage = None
    for item in client.stream(system=SYSTEM_PROMPT, messages=history):
        if isinstance(item, str):
            print(item, end="", flush=True)
            full_text += item
        else:
            usage = item  # final {"type": "usage", ...} dict
    print()
    return full_text, usage


def print_usage(usage: dict):
    print(
        f"[tokens] input={usage['input_tokens']} output={usage['output_tokens']} "
        f"cache_read={usage['cache_read_tokens']} cache_creation={usage['cache_write_tokens']} "
        f"total={usage['total_tokens']} | est. cost=${usage['estimated_cost_usd']:.6f}"
    )


def cmd_help():
    print(
        "/help     — list all commands\n"
        "/save     — save conversation to conversations/\n"
        "/history  — print all messages in this session\n"
        "/cost     — show token usage and estimated cost\n"
        "/quit     — print session summary and exit"
    )


def cmd_save(history: list):
    if not history:
        print("[Nothing to save.]")
        return
    try:
        save_dir = Path(__file__).parent / "conversations"
        save_dir.mkdir(exist_ok=True)
        ts   = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = save_dir / f"conversation_{ts}.json"
        with open(path, "w") as f:
            json.dump(history, f, indent=2)
        print(f"[Saved to {path}]")
    except OSError as e:
        print(f"[Save failed: {e}]")


def cmd_history(history: list):
    if not history:
        print("[No messages yet.]")
        return
    for msg in history:
        content = msg["content"]
        if isinstance(content, list):
            # Guard against tool-result / image blocks returning [{...}] verbatim
            content = " ".join(
                block.get("text", str(block)) if isinstance(block, dict) else str(block)
                for block in content
            )
        print(f"\n--- {msg['role'].upper()} ---\n{content}")
    print()


def cmd_cost(totals: dict):
    inp  = totals["input"]
    out  = totals["output"]
    cr   = totals["cache_read"]
    cw   = totals["cache_write"]
    print(
        f"Session totals:\n"
        f"  Input tokens:           {inp}\n"
        f"  Output tokens:          {out}\n"
        f"  Cache read tokens:      {cr}\n"
        f"  Cache creation tokens:  {cw}\n"
        f"  Total tokens:           {inp + out}\n"
        f"  Estimated cost:         ${totals['cost']:.6f}"
    )


def main():
    # Minor: wrap store init so a bad DB path gives a clean message, not a raw traceback
    try:
        store      = ConversationStore()
        session_id = store.create_session(SYSTEM_PROMPT)
    except Exception as e:
        sys.exit(f"Error: Could not initialize conversation store: {e}")

    history = []
    totals  = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "cost": 0.0}

    print("Startup Advisor ready. Type /help for commands.\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not user_input:
            continue

        if   user_input == "/help":    cmd_help();           continue
        elif user_input == "/save":    cmd_save(history);    continue
        elif user_input == "/history": cmd_history(history); continue
        elif user_input == "/cost":    cmd_cost(totals);     continue
        elif user_input == "/quit":
            cmd_cost(totals)
            print("Goodbye.")
            break

        history.append({"role": "user", "content": user_input})

        # "Assistant: " label is printed inside call_stream. APIClient.stream()
        # already retried internally before yielding anything, so a failure here
        # means retries are exhausted — surface it and drop the turn.
        try:
            full_text, usage = call_stream(history)
        except APIError as e:
            print(f"\n[Error: {e.message}]")
            history.pop()
            continue

        history.append({"role": "assistant", "content": full_text})

        inp = usage["input_tokens"]
        out = usage["output_tokens"]

        totals["input"]       += inp
        totals["output"]      += out
        totals["cache_read"]  += usage["cache_read_tokens"]
        totals["cache_write"] += usage["cache_write_tokens"]
        totals["cost"]        += usage["estimated_cost_usd"]

        print_usage(usage)

        # Critical: wrap store writes so a DB error doesn't kill the running session.
        # Token attribution: inp covers the entire history sent to the API, not just the
        # user message, so it belongs on the assistant turn. Cache tokens are attributed
        # the same way (they are part of the API call cost, not the user's message).
        try:
            store.add_message(session_id, "user",      user_input, 0,   0)
            store.add_message(session_id, "assistant", full_text,  inp, out)
        except Exception as e:
            print(f"[Warning: Could not save turn to conversation store: {e}]")


if __name__ == "__main__":
    main()
