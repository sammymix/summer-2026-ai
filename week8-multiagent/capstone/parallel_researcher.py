"""
week8-multiagent/capstone/parallel_researcher.py

CLI entry point for the ParallelResearchOrchestrator.

Commands:
  /research <topic>  — run full parallel research pipeline
  /memory            — show what's been learned across sessions
  /sources           — show sources from last research
  /angles            — show angles investigated in last research
  /ingest <path>     — ingest a document (TXT or PDF)
  /documents         — list ingested documents
  /help              — show this message
  quit / exit / q    — exit

Regular input (no slash) is treated as /research <input>.

Usage:
  cd week8-multiagent/capstone
  python parallel_researcher.py [--data-dir <path>]
"""

import argparse
import logging
import os
import sys
from pathlib import Path

# ── Telemetry must be suppressed before any chromadb import ───────────────────
os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
os.environ.setdefault("CHROMA_TELEMETRY", "false")

# ── Path setup ────────────────────────────────────────────────────────────────
_CAPSTONE_DIR = Path(__file__).parent.resolve()
_WEEK8_DIR    = _CAPSTONE_DIR.parent.resolve()
_REPO_ROOT    = _WEEK8_DIR.parent.resolve()
_WEEK7_DIR    = _REPO_ROOT / "week7-rag"
_WEEK6_DIR    = _REPO_ROOT / "week6-memory"
_WEEK2_DIR    = _REPO_ROOT / "week2-streaming"

for _p in [str(_WEEK8_DIR), str(_WEEK7_DIR), str(_WEEK6_DIR), str(_WEEK2_DIR)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from document_store import RAGDocumentStore           # noqa: E402
from memory_store import MemoryStore                  # noqa: E402
from fact_store import FactStore                      # noqa: E402
from episode_store import EpisodeStore                # noqa: E402
from parallel_orchestrator import (                    # noqa: E402
    ParallelResearchOrchestrator,
    ResearchReport,
)

logging.basicConfig(
    level=logging.WARNING,
    format="%(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

_BANNER = """
╔══════════════════════════════════════════════════════╗
║       Parallel Research System  —  Week 8 Capstone  ║
║  Type /help for commands.  Type 'quit' to exit.     ║
╚══════════════════════════════════════════════════════╝
"""

_HELP = """
Commands:
  /research <topic>  — run full parallel research pipeline
  /angles            — show angles investigated in last research
  /sources           — show document sources from last research
  /memory            — show what's been learned across sessions
  /ingest <path>     — ingest a TXT or PDF document
  /documents         — list all ingested documents
  /help              — show this message
  quit / exit / q    — exit

Regular input (no leading slash) is treated as /research <input>.
"""


class ParallelResearcherCLI:
    """
    Command-line interface that wraps ParallelResearchOrchestrator.

    Handles document ingestion, command dispatching, and cross-session
    memory display.  All persisted data lives under data_dir.
    """

    def __init__(self, data_dir: str = "data/parallel_researcher") -> None:
        """
        Initialise stores and orchestrator.

        Args:
            data_dir: Root directory for all persisted data.
                Four subdirectories are created: rag/, memory/, facts/, episodes/.
        """
        rag_dir      = f"{data_dir}/rag"
        memory_dir   = f"{data_dir}/memory"
        facts_dir    = f"{data_dir}/facts"
        episodes_dir = f"{data_dir}/episodes"

        for d in (rag_dir, memory_dir, facts_dir, episodes_dir):
            Path(d).mkdir(parents=True, exist_ok=True)

        print("[INIT] Loading document store...")
        self._doc_store = RAGDocumentStore(persist_directory=rag_dir)

        print("[INIT] Loading memory stores...")
        self._memory_store   = MemoryStore(persist_directory=memory_dir)
        self._fact_store     = FactStore(persist_directory=facts_dir)
        self._episode_store  = EpisodeStore(persist_directory=episodes_dir)

        print("[INIT] Building orchestrator...")
        self._orchestrator = ParallelResearchOrchestrator(
            document_store=self._doc_store,
            memory_store=self._memory_store,
            fact_store=self._fact_store,
            episode_store=self._episode_store,
        )

        self._last_report: ResearchReport | None = None

    # ── command handlers ──────────────────────────────────────────────────────

    def _cmd_research(self, topic: str) -> None:
        """Run the full parallel research pipeline on topic."""
        if not topic.strip():
            print("Usage: /research <topic>")
            return

        print(f"\n[RESEARCH] Topic: {topic}")
        print("=" * 60)

        try:
            report = self._orchestrator.research(topic, verbose=True)
        except Exception as exc:
            logger.exception("research() raised unexpectedly")
            print(f"[ERROR] Research failed: {exc}")
            return

        self._last_report = report

        # Print the synthesized report
        print("\n" + "=" * 60)
        print(report.report_text)
        print("=" * 60)

        # Summary line
        verified_count   = len(report.verified_claims)
        unverified_count = len(report.unverified_claims)
        print(
            f"\nSummary: {len(report.angles_investigated)} angles | "
            f"{verified_count} verified claims | "
            f"{unverified_count} unverified | "
            f"{len(report.sources)} sources | "
            f"{report.facts_saved} facts saved | "
            f"{report.research_time_seconds:.1f}s"
        )

    def _cmd_angles(self) -> None:
        """Show the research angles from the last /research run."""
        if self._last_report is None:
            print("No research run yet. Use /research <topic> first.")
            return

        report = self._last_report
        print(f"\nAngles investigated for: '{report.topic}'")
        print(f"  ({len(report.angles_investigated)} angles in parallel)")
        for i, angle in enumerate(report.angles_investigated, 1):
            print(f"  {i}. {angle}")

    def _cmd_sources(self) -> None:
        """Show document sources from the last /research run."""
        if self._last_report is None:
            print("No research run yet. Use /research <topic> first.")
            return

        report = self._last_report
        sources = report.sources
        if not sources:
            print("No sources found in last research.")
            return

        print(f"\nSources from: '{report.topic}'")
        for s in sorted(sources):
            print(f"  • {s}")

        if report.verified_claims:
            print(f"\nVerified claims ({len(report.verified_claims)}):")
            for fc in report.verified_claims:
                print(f"  [VERIFIED] {fc.get('claim', '')}")

        if report.unverified_claims:
            print(f"\nUnverified claims ({len(report.unverified_claims)}):")
            for claim in report.unverified_claims:
                print(f"  [UNVERIFIED] {claim}")

    def _cmd_memory(self) -> None:
        """Display everything learned across sessions."""
        facts      = self._fact_store.get_all_facts()
        mem_count  = self._memory_store.count()
        episodes   = self._episode_store.get_recent(100)

        print(f"\n{'=' * 55}")
        print("  KNOWLEDGE BASE  (accumulated across sessions)")
        print(f"{'=' * 55}")

        print(f"\nFacts stored: {len(facts)}")
        if facts:
            formatted = self._fact_store.format_facts_for_prompt(facts)
            print(formatted)
        else:
            print("  (none yet)")

        print(f"\nSemantic memories: {mem_count} entries")

        print(f"\nResearch episodes: {len(episodes)}")
        for ep in episodes[:5]:
            print(f"  • [{ep.timestamp[:10]}] {ep.goal[:60]}")
            if ep.key_facts:
                for kf in ep.key_facts[:2]:
                    print(f"      — {kf}")

        print()

    def _cmd_ingest(self, path_str: str) -> None:
        """Ingest a TXT or PDF file into the document store."""
        if not path_str.strip():
            print("Usage: /ingest <filepath>")
            return

        filepath = Path(path_str.strip())
        if not filepath.exists():
            print(f"[ERROR] File not found: {filepath}")
            return

        try:
            ext = filepath.suffix.lower()
            if ext == ".pdf":
                doc_id = self._doc_store.ingest_pdf(str(filepath))
            elif ext in (".txt", ".md"):
                doc_id = self._doc_store.ingest_file(str(filepath))
            else:
                # Try generic ingest; store will raise if unsupported
                doc_id = self._doc_store.ingest_file(str(filepath))
            print(f"[OK] Ingested '{filepath.name}' → doc_id={doc_id}")
        except Exception as exc:
            print(f"[ERROR] Ingest failed: {exc}")

    def _cmd_documents(self) -> None:
        """List all ingested documents."""
        docs = self._doc_store.list_documents()
        if not docs:
            print("No documents ingested yet.")
            print("Tip: /ingest <path>  to add a TXT or PDF file.")
            return

        print(f"\nIngested documents ({len(docs)}):")
        for d in docs:
            print(f"  • {d['document_name']}  ({d['chunk_count']} chunks)")

    # ── dispatch ──────────────────────────────────────────────────────────────

    def _dispatch(self, raw: str) -> bool:
        """
        Parse and dispatch one line of user input.

        Args:
            raw: Raw input string from the user.

        Returns:
            False if the user wants to quit, True otherwise.
        """
        stripped = raw.strip()

        # Exit
        if stripped.lower() in ("quit", "exit", "q"):
            return False

        # Slash commands
        if stripped.startswith("/"):
            cmd, _, rest = stripped.partition(" ")
            cmd = cmd.lower()

            if cmd == "/research":
                self._cmd_research(rest.strip())
            elif cmd == "/angles":
                self._cmd_angles()
            elif cmd == "/sources":
                self._cmd_sources()
            elif cmd == "/memory":
                self._cmd_memory()
            elif cmd == "/ingest":
                self._cmd_ingest(rest.strip())
            elif cmd == "/documents":
                self._cmd_documents()
            elif cmd == "/help":
                print(_HELP)
            else:
                print(f"Unknown command: {cmd}")
                print("Type /help for a list of commands.")
        else:
            # Regular input → treat as research topic
            if stripped:
                self._cmd_research(stripped)

        return True

    # ── main loop ─────────────────────────────────────────────────────────────

    def run(self) -> None:
        """Start the interactive REPL."""
        print(_BANNER)

        docs = self._doc_store.list_documents()
        if docs:
            print(f"[READY] {len(docs)} document(s) already ingested.")
        else:
            print("[READY] No documents yet.  Use /ingest <path> to add one.")
            print("        Example: /ingest ../../week7-rag/documents/ai_concepts.txt")

        print()

        while True:
            try:
                user_input = input("research> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n[EXIT] Goodbye.")
                break

            if not user_input:
                continue

            keep_running = self._dispatch(user_input)
            if not keep_running:
                print("[EXIT] Goodbye.")
                break


# ── entry point ───────────────────────────────────────────────────────────────

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parallel Research System — Week 8 Capstone",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=_HELP,
    )
    parser.add_argument(
        "--data-dir",
        default="data/parallel_researcher",
        help=(
            "Root directory for all persisted data "
            "(default: data/parallel_researcher, relative to CWD)"
        ),
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    cli = ParallelResearcherCLI(data_dir=args.data_dir)
    cli.run()
