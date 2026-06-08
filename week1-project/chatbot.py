import os
import sys
import json
import time
import datetime
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).parent.parent))
from modules.conversation_store import ConversationStore

SYSTEM_PROMPT = (
    "You are a sharp startup technical advisor. Be direct and actionable. "
    "Prefer Python examples. Think like a founder. Be concise — "
    "max 3 paragraphs unless the user asks for more detail."
)

SYSTEM_BLOCK = [
    {
        "type": "text",
        "text": SYSTEM_PROMPT,
        "cache_control": {"type": "ephemeral"},
    }
]

_INPUT_COST  = 3.00  / 1_000_000
_OUTPUT_COST = 15.00 / 1_000_000
_CACHE_WRITE = 3.75  / 1_000_000
_CACHE_READ  = 0.30  / 1_000_000

# UX: fail fast with a clear message instead of a cryptic SDK error on first call
if not os.getenv("ANTHROPIC_API_KEY"):
    sys.exit("Error: ANTHROPIC_API_KEY is not set.")

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


def call_with_retry(history: list, max_retries: int = 3):
    last_exc = None
    for attempt in range(max_retries):
        try:
            # Reprint label on every attempt so output is never unlabeled after a retry
            print("Assistant: ", end="", flush=True)
            full_text = ""
            with client.messages.stream(
                model="claude-sonnet-4-5",
                max_tokens=1024,
                system=SYSTEM_BLOCK,
                messages=history,
            ) as stream:
                for text in stream.text_stream:
                    print(text, end="", flush=True)
                    full_text += text
                final = stream.get_final_message()
                usage = final.usage
            print()
            return full_text, usage
        except anthropic.RateLimitError as e:
            last_exc = e
            if attempt < max_retries - 1:
                wait = 2 ** attempt
                print(f"\n[Rate limited. Retrying in {wait}s...]")
                time.sleep(wait)
        except anthropic.APIStatusError as e:
            if e.status_code == 529:
                last_exc = e
                if attempt < max_retries - 1:
                    wait = 2 ** attempt
                    print(f"\n[API overloaded (529). Retrying in {wait}s...]")
                    time.sleep(wait)
            else:
                raise
        except (anthropic.APIConnectionError, anthropic.APITimeoutError) as e:
            last_exc = e
            if attempt < max_retries - 1:
                wait = 2 ** attempt
                print(f"\n[Network error. Retrying in {wait}s...]")
                time.sleep(wait)
    raise RuntimeError(f"API call failed after {max_retries} retries.") from last_exc


def _turn_cost(input_tokens, output_tokens, cache_read, cache_creation):
    return (
        input_tokens     * _INPUT_COST
        + output_tokens  * _OUTPUT_COST
        + cache_read     * _CACHE_READ
        + cache_creation * _CACHE_WRITE
    )


def print_usage(usage):
    inp  = usage.input_tokens
    out  = usage.output_tokens
    cr   = getattr(usage, "cache_read_input_tokens",     0) or 0
    cc   = getattr(usage, "cache_creation_input_tokens", 0) or 0
    cost = _turn_cost(inp, out, cr, cc)
    print(
        f"[tokens] input={inp} output={out} "
        f"cache_read={cr} cache_creation={cc} "
        f"total={inp + out} | est. cost=${cost:.6f}"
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
    cc   = totals["cache_creation"]
    cost = _turn_cost(inp, out, cr, cc)
    print(
        f"Session totals:\n"
        f"  Input tokens:           {inp}\n"
        f"  Output tokens:          {out}\n"
        f"  Cache read tokens:      {cr}\n"
        f"  Cache creation tokens:  {cc}\n"
        f"  Total tokens:           {inp + out}\n"
        f"  Estimated cost:         ${cost:.6f}"
    )


def main():
    # Minor: wrap store init so a bad DB path gives a clean message, not a raw traceback
    try:
        store      = ConversationStore()
        session_id = store.create_session(SYSTEM_PROMPT)
    except Exception as e:
        sys.exit(f"Error: Could not initialize conversation store: {e}")

    history = []
    totals  = {"input": 0, "output": 0, "cache_read": 0, "cache_creation": 0}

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

        # "Assistant: " label is now printed inside call_with_retry so it's reprinted on retry
        try:
            full_text, usage = call_with_retry(history)
        except Exception as e:
            print(f"\n[Error: {e}]")
            history.pop()
            continue

        history.append({"role": "assistant", "content": full_text})

        inp = usage.input_tokens
        out = usage.output_tokens
        cr  = getattr(usage, "cache_read_input_tokens",     0) or 0
        cc  = getattr(usage, "cache_creation_input_tokens", 0) or 0

        totals["input"]          += inp
        totals["output"]         += out
        totals["cache_read"]     += cr
        totals["cache_creation"] += cc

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
