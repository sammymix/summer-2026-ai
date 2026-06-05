"""
demo_conversation_store.py — Runnable demo of the ConversationStore module.

Usage:
    source venv/bin/activate
    python scripts/demo_conversation_store.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.conversation_store import ConversationStore

SEPARATOR = "-" * 60


def main() -> None:
    store = ConversationStore()

    print(SEPARATOR)
    print("ConversationStore Demo")
    print(SEPARATOR)

    # --- Session 1: short Q&A ---
    sid1 = store.create_session(
        "You are a concise Python tutor. Keep answers under 3 sentences."
    )
    print(f"\n[Session {sid1}] Created — Python tutor")

    store.add_message(sid1, "user", "What is a list comprehension?", 12, 0)
    store.add_message(
        sid1,
        "assistant",
        "A list comprehension builds a new list by applying an expression "
        "to each item in an iterable, optionally filtered by a condition. "
        "Example: [x**2 for x in range(5) if x % 2 == 0] → [0, 4, 16].",
        12,
        58,
    )
    store.add_message(sid1, "user", "Can you show a dict comprehension too?", 18, 0)
    store.add_message(
        sid1,
        "assistant",
        "{k: v for k, v in zip('abc', [1, 2, 3])} → {'a': 1, 'b': 2, 'c': 3}.",
        18,
        40,
    )
    print(f"  Added {len(store.get_session(sid1))} messages")

    # --- Session 2: debugging scenario ---
    sid2 = store.create_session("You are a senior Python debugger.")
    print(f"\n[Session {sid2}] Created — Debugger")

    store.add_message(sid2, "user", "I'm getting a KeyError on line 42.", 15, 0)
    store.add_message(
        sid2,
        "assistant",
        "KeyError means the key doesn't exist in the dict. "
        "Use .get(key, default) or check `key in d` first.",
        15,
        35,
    )
    print(f"  Added {len(store.get_session(sid2))} messages")

    # --- list_sessions ---
    print(f"\n{SEPARATOR}")
    print("All sessions:")
    print(SEPARATOR)
    for s in store.list_sessions():
        prompt_preview = s["system_prompt"][:50].replace("\n", " ")
        print(
            f"  id={s['id']}  msgs={s['message_count']:2d}  "
            f"in={s['total_input_tokens']:4d}  out={s['total_output_tokens']:4d}  "
            f'prompt="{prompt_preview}..."'
        )

    # --- get_session detail ---
    print(f"\n{SEPARATOR}")
    print(f"Messages in session {sid1}:")
    print(SEPARATOR)
    for msg in store.get_session(sid1):
        content_preview = msg["content"][:70].replace("\n", " ")
        print(
            f"  [{msg['role']:9s}] in={msg['input_tokens']:3d} "
            f"out={msg['output_tokens']:3d}  \"{content_preview}\""
        )

    # --- cost estimates ---
    print(f"\n{SEPARATOR}")
    print("Cost estimates:")
    print(SEPARATOR)
    for sid in (sid1, sid2):
        cost = store.get_total_cost_estimate(sid)
        print(f"  session {sid}: ${cost:.6f}")

    print(f"\n{SEPARATOR}")
    print("Demo complete. Database at: data/conversations.db")
    print(SEPARATOR)


if __name__ == "__main__":
    main()
