"""
week6-memory/capstone/assistant.py

Personal assistant with persistent memory across sessions.
Uses MemoryStore (semantic), EpisodeStore (episodic), and FactStore (structured).
"""

import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

# ── path setup ────────────────────────────────────────────────────────────────
_REPO_ROOT = Path(__file__).parent.parent.parent.resolve()
_WEEK6_DIR = Path(__file__).parent.parent.resolve()

sys.path.insert(0, str(_WEEK6_DIR))
sys.path.insert(0, str(_REPO_ROOT / "week2-streaming"))
sys.path.insert(0, str(_REPO_ROOT / "week5-agents"))

from memory_store import MemoryStore          # noqa: E402
from episode_store import EpisodeStore        # noqa: E402
from fact_store import FactStore, Fact        # noqa: E402
from fact_extractor import FactExtractor      # noqa: E402
from memory_agent import MemoryAgent          # noqa: E402


class PersonalAssistant:
    """
    CLI personal assistant with three-layer persistent memory.

    Maintains semantic, episodic, and structured fact memory across
    sessions. Conversation input runs through a memory-augmented ReAct
    agent. Slash commands expose the memory state directly.
    """

    def __init__(self, data_dir: str = "data/assistant") -> None:
        """
        Initialize stores, agent, and session state.

        Args:
            data_dir: Root directory for all three memory stores.
                Subdirectories memory/, episodes/, facts/ are created
                automatically.
        """
        abs_data = Path(data_dir).resolve()
        memory_path  = str(abs_data / "memory")
        episode_path = str(abs_data / "episodes")
        facts_path   = str(abs_data / "facts")

        for path in (memory_path, episode_path, facts_path):
            Path(path).mkdir(parents=True, exist_ok=True)

        self.memory_store  = MemoryStore(persist_directory=memory_path)
        self.episode_store = EpisodeStore(persist_directory=episode_path)
        self.fact_store    = FactStore(persist_directory=facts_path)
        self._fact_extractor = FactExtractor()

        self.memory_agent = MemoryAgent(
            memory_store=self.memory_store,
            episode_store=self.episode_store,
            fact_store=self.fact_store,
        )

        self.session_history: list[dict] = []

    # ── commands ──────────────────────────────────────────────────────────────

    def _handle_command(self, command: str) -> str | None:
        """
        Execute a slash command and print its output.

        Args:
            command: The raw user input starting with '/'.

        Returns:
            None always — commands print their own output.
            Returns None (not the command string) so chat() knows to
            skip printing a second time.
            Returns None for unrecognised commands too (prints a hint).
        """
        parts = command.split(maxsplit=2)
        cmd = parts[0].lower()

        # ── /memory ──────────────────────────────────────────────────────────
        if cmd == "/memory":
            facts      = self.fact_store.get_all_facts()
            recent_eps = self.episode_store.get_recent(3)
            mem_count  = self.memory_store.count()

            print("\n╔══════════════════════════════╗")
            print("║  MEMORY STATE                ║")
            print("╚══════════════════════════════╝")
            print(f"\nFACTS ({len(facts)} stored):")
            if facts:
                print(self.fact_store.format_facts_for_prompt(facts, group_by_entity=True))
            else:
                print("  (none)")

            print(f"\nRECENT EPISODES ({len(recent_eps)}):")
            if recent_eps:
                print(self.episode_store.format_episodes_for_prompt(recent_eps))
            else:
                print("  (none)")

            print(f"\nSEMANTIC MEMORIES: {mem_count} chunks stored\n")
            return None

        # ── /remember <text> ─────────────────────────────────────────────────
        if cmd == "/remember":
            if len(parts) < 2:
                print("Usage: /remember <text>")
                return None
            text = command[len("/remember"):].strip()
            self.memory_store.save(
                text,
                metadata={"source": "user", "timestamp": datetime.now(tz=timezone.utc).isoformat()},
            )
            self._fact_extractor.extract_and_save(text, self.fact_store, source="user_remember")
            print(f"Remembered: {text}")
            return None

        # ── /forget <entity> <attribute> ─────────────────────────────────────
        if cmd == "/forget":
            if len(parts) < 3:
                print("Usage: /forget <entity> <attribute>")
                return None
            entity    = parts[1]
            attribute = parts[2]
            existing  = self.fact_store.search_by_entity_attribute(entity, attribute)
            exact = [
                f for f in existing
                if f.entity == entity and f.attribute == attribute
            ]
            if not exact:
                print(f"No fact found for {entity}.{attribute}")
                return None
            # Supersede by saving a tombstone fact with the same entity+attribute.
            tombstone = Fact(
                fact_id=str(uuid.uuid4()),
                entity=entity,
                attribute=attribute,
                value="[deleted]",
                confidence="high",
                source="user_forget",
                timestamp=datetime.now(tz=timezone.utc).isoformat(),
                raw_context="",
            )
            self.fact_store.save_fact(tombstone)
            print(f"Forgot: {entity}.{attribute} (previously: {exact[0].value})")
            return None

        # ── /clear ───────────────────────────────────────────────────────────
        if cmd == "/clear":
            print("This will delete ALL memories. Type 'yes' to confirm:")
            try:
                confirm = input().strip()
            except (EOFError, KeyboardInterrupt):
                print("Cancelled.")
                return None
            if confirm.lower() == "yes":
                self.memory_store.clear()
                fact_ids = self.fact_store._collection.get(include=[])["ids"]
                if fact_ids:
                    self.fact_store._collection.delete(ids=fact_ids)
                ep_ids = self.episode_store._collection.get(include=[])["ids"]
                if ep_ids:
                    self.episode_store._collection.delete(ids=ep_ids)
                print("Memory cleared.")
            else:
                print("Cancelled.")
            return None

        # ── /stats ───────────────────────────────────────────────────────────
        if cmd == "/stats":
            fact_count = self.fact_store._collection.count()
            ep_count   = self.episode_store._collection.count()
            print("\nMemory Statistics:")
            print(f"  Facts:    {fact_count} stored")
            print(f"  Memories: {self.memory_store.count()} chunks")
            print(f"  Episodes: {ep_count} runs\n")
            return None

        # ── /help ─────────────────────────────────────────────────────────────
        if cmd == "/help":
            print(
                "\nCommands:\n"
                "  /memory                  — show all memory (facts + recent episodes)\n"
                "  /remember <text>         — manually save text to memory\n"
                "  /forget <entity> <attr>  — delete a specific fact\n"
                "  /clear                   — clear ALL memory (with confirmation)\n"
                "  /stats                   — show memory statistics\n"
                "  /help                    — show this list\n"
                "  quit / exit              — end session\n"
            )
            return None

        print(f"Unknown command: {cmd}  (type /help for a list)")
        return None

    # ── main API ──────────────────────────────────────────────────────────────

    def chat(self, user_input: str) -> str | None:
        """
        Route user input to a command handler or the memory agent.

        Args:
            user_input: Raw text from the user.

        Returns:
            The agent's response string, or None if a slash command
            handled the input (the command printed its own output).
        """
        if user_input.startswith("/"):
            return self._handle_command(user_input)
        return self.memory_agent.run(user_input)

    def run(self) -> None:
        """Start the interactive CLI loop."""
        facts_count = len(self.fact_store.get_all_facts())
        ep_count    = self.episode_store._collection.count()
        print(
            f"\nPersonal Assistant "
            f"(memory: {facts_count} facts, {ep_count} episodes)"
        )
        print("Type /help for commands, 'quit' to exit.\n")

        while True:
            try:
                user_input = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nSaving session... Goodbye.")
                break

            if not user_input:
                continue
            if user_input.lower() in ("quit", "exit"):
                print("Saving session... Goodbye.")
                break

            response = self.chat(user_input)
            if response:
                print(f"\nAssistant: {response}\n")


if __name__ == "__main__":
    os.environ["ANONYMIZED_TELEMETRY"] = "False"
    os.environ["CHROMA_TELEMETRY"] = "False"
    assistant = PersonalAssistant()
    assistant.run()
