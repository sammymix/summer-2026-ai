"""
week6-memory/knowledge_query.py

Interactive CLI for querying the agent's knowledge base.
Loads MemoryStore, EpisodeStore, and FactStore from their default
data directories and provides commands to inspect and clear each.

Run from repo root:
    source venv/bin/activate
    python week6-memory/knowledge_query.py
"""

import sys
from pathlib import Path

# ── path setup ────────────────────────────────────────────────────────────────
_REPO_ROOT = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(Path(__file__).parent.resolve()))

from memory_store import MemoryStore    # noqa: E402
from episode_store import EpisodeStore  # noqa: E402
from fact_store import FactStore        # noqa: E402

_HELP = """\
Commands:
  facts [entity]     — show all facts, optionally filtered by entity
  search <query>     — semantic search across facts and memories
  episodes [n]       — show last n episodes (default 5)
  entities           — list all unique entities in fact store
  clear facts        — clear all facts
  clear memory       — clear all memories
  clear episodes     — clear all episodes
  help               — show this message
  quit               — exit"""


def _cmd_facts(args: list[str], fact_store: FactStore) -> None:
    entity = args[0] if args else None
    facts = fact_store.get_all_facts(entity=entity)
    if not facts:
        label = f"for '{entity}'" if entity else "in store"
        print(f"No facts {label}.")
        return
    print(fact_store.format_facts_for_prompt(facts))
    print(f"\n({len(facts)} fact{'s' if len(facts) != 1 else ''})")


def _cmd_search(
    args: list[str],
    fact_store: FactStore,
    memory_store: MemoryStore,
) -> None:
    if not args:
        print("Usage: search <query>")
        return
    query = " ".join(args)

    facts = fact_store.search_facts(query, k=5)
    memories = memory_store.search(query, k=5) if memory_store.count() > 0 else []

    print("── Facts ──")
    if facts:
        print(fact_store.format_facts_for_prompt(facts, group_by_entity=False))
    else:
        print("(none)")

    print()

    print("── Memories ──")
    if memories:
        print(memory_store.format_for_prompt(memories))
    else:
        print("(none)")


def _cmd_episodes(args: list[str], episode_store: EpisodeStore) -> None:
    try:
        n = int(args[0]) if args else 5
    except ValueError:
        print(f"Invalid count: {args[0]!r} — using 5")
        n = 5

    episodes = episode_store.get_recent(n)
    if not episodes:
        print("No episodes stored.")
        return
    print(episode_store.format_episodes_for_prompt(episodes))
    print(f"\n({len(episodes)} episode{'s' if len(episodes) != 1 else ''})")


def _cmd_entities(fact_store: FactStore) -> None:
    facts = fact_store.get_all_facts()
    if not facts:
        print("No facts stored.")
        return
    entities = sorted({f.entity for f in facts})
    counts = {e: sum(1 for f in facts if f.entity == e) for e in entities}
    for entity in entities:
        n = counts[entity]
        print(f"  {entity}  ({n} fact{'s' if n != 1 else ''})")


def _clear_with_confirm(label: str, count: int, do_clear) -> None:
    if count == 0:
        print(f"No {label} to clear.")
        return
    try:
        confirm = input(f"Clear {count} {label}? [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.")
        return
    if confirm == "y":
        do_clear()
        print(f"Cleared {count} {label}.")
    else:
        print("Cancelled.")


def _clear_episodes(episode_store: EpisodeStore) -> None:
    count = episode_store._collection.count()
    if count == 0:
        print("No episodes to clear.")
        return
    try:
        confirm = input(f"Clear {count} episodes? [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.")
        return
    if confirm == "y":
        all_ids = episode_store._collection.get(include=[])["ids"]
        episode_store._collection.delete(ids=all_ids)
        print(f"Cleared {count} episodes.")
    else:
        print("Cancelled.")


def _clear_facts(fact_store: FactStore) -> None:
    count = fact_store._collection.count()
    if count == 0:
        print("No facts to clear.")
        return
    try:
        confirm = input(f"Clear {count} facts? [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.")
        return
    if confirm == "y":
        all_ids = fact_store._collection.get(include=[])["ids"]
        fact_store._collection.delete(ids=all_ids)
        print(f"Cleared {count} facts.")
    else:
        print("Cancelled.")


def main() -> None:
    """Run the interactive knowledge base query CLI."""
    persist_dir  = str(_REPO_ROOT / "data" / "memory")
    episodes_dir = str(_REPO_ROOT / "data" / "episodes")
    facts_dir    = str(_REPO_ROOT / "data" / "facts")

    memory_store  = MemoryStore(persist_directory=persist_dir)
    episode_store = EpisodeStore(persist_directory=episodes_dir)
    fact_store    = FactStore(persist_directory=facts_dir)

    n_facts    = fact_store._collection.count()
    n_memories = memory_store.count()
    n_episodes = episode_store._collection.count()
    print(f"Knowledge base: {n_facts} facts, {n_memories} memories, {n_episodes} episodes")
    print('Type "help" for commands.\n')

    while True:
        try:
            line = input("kb> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not line:
            continue

        parts = line.split()
        cmd   = parts[0].lower()
        args  = parts[1:]

        if cmd in ("quit", "exit"):
            break
        elif cmd == "help":
            print(_HELP)
        elif cmd == "facts":
            _cmd_facts(args, fact_store)
        elif cmd == "search":
            _cmd_search(args, fact_store, memory_store)
        elif cmd == "episodes":
            _cmd_episodes(args, episode_store)
        elif cmd == "entities":
            _cmd_entities(fact_store)
        elif cmd == "clear":
            if not args:
                print("Usage: clear facts | clear memory | clear episodes")
            elif args[0] == "facts":
                _clear_facts(fact_store)
            elif args[0] == "memory":
                _clear_with_confirm(
                    "memories",
                    memory_store.count(),
                    memory_store.clear,
                )
            elif args[0] == "episodes":
                _clear_episodes(episode_store)
            else:
                print(f"Unknown target: '{args[0]}'. Use: facts, memory, episodes")
        else:
            print(f"Unknown command: '{cmd}'. Type 'help' for commands.")


if __name__ == "__main__":
    main()
