"""
week7-rag/capstone/research_assistant.py

DocumentResearchAssistant: CLI research tool combining AgenticRAG (hybrid
search + iterative retrieval) with Week 6 memory (MemoryStore + FactStore +
EpisodeStore) for cross-session knowledge accumulation.
"""

import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Telemetry must be suppressed before any chromadb import
# ---------------------------------------------------------------------------
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ.setdefault("CHROMA_TELEMETRY", "False")

# ---------------------------------------------------------------------------
# Path setup — capstone/ is two levels below the repo root
# ---------------------------------------------------------------------------
_CAPSTONE_DIR  = Path(__file__).parent
_WEEK7_DIR     = _CAPSTONE_DIR.parent
_REPO_ROOT     = _WEEK7_DIR.parent
_WEEK6_DIR     = _REPO_ROOT / "week6-memory"
_WEEK2_MODULES = _REPO_ROOT / "week2-streaming" / "modules"

# week7 must be first so its modules shadow same-named modules from other dirs.
# Insert in reverse priority order (lowest first) so the last insert wins.
for _p in [str(_WEEK2_MODULES), str(_WEEK6_DIR), str(_WEEK7_DIR)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from document_store import RAGDocumentStore   # noqa: E402
from hybrid_search import HybridSearcher      # noqa: E402
from reranker import Reranker                 # noqa: E402
from agentic_rag import AgenticRAG            # noqa: E402
from memory_store import MemoryStore          # noqa: E402
from fact_store import FactStore              # noqa: E402
from episode_store import EpisodeStore        # noqa: E402
from fact_extractor import FactExtractor      # noqa: E402

logger = logging.getLogger(__name__)


class DocumentResearchAssistant:
    """
    Single-entry-point CLI research assistant.

    Combines AgenticRAG (hybrid vector+BM25 retrieval with iterative
    sufficiency evaluation) with Week 6 persistent memory (MemoryStore,
    FactStore, EpisodeStore) so research findings accumulate across sessions.
    """

    def __init__(self, data_dir: str = "data/research_assistant") -> None:
        """
        Initialise all components, creating subdirectories as needed.

        Args:
            data_dir: Root directory for all persisted data.  Four
                subdirectories are created under it: rag/, memory/,
                facts/, episodes/.
        """
        rag_dir      = f"{data_dir}/rag"
        memory_dir   = f"{data_dir}/memory"
        facts_dir    = f"{data_dir}/facts"
        episodes_dir = f"{data_dir}/episodes"

        for d in (rag_dir, memory_dir, facts_dir, episodes_dir):
            Path(d).mkdir(parents=True, exist_ok=True)

        self.doc_store     = RAGDocumentStore(persist_directory=rag_dir)
        self.searcher      = HybridSearcher(self.doc_store)
        self.reranker      = Reranker()
        self.agent         = AgenticRAG(
            self.doc_store,
            use_hybrid=True,
            max_retrieval_steps=4,
        )
        self.memory        = MemoryStore(persist_directory=memory_dir)
        self.fact_store    = FactStore(persist_directory=facts_dir)
        self.episode_store = EpisodeStore(persist_directory=episodes_dir)
        self.fact_extractor = FactExtractor()

        self._last_result: dict | None = None
        self._session_questions: int   = 0
        self._session_start: float     = time.time()

    # ------------------------------------------------------------------
    # Command handling
    # ------------------------------------------------------------------

    def _handle_command(self, cmd: str) -> bool:
        """
        Dispatch a slash command.

        Args:
            cmd: Raw user input string, potentially starting with '/'.

        Returns:
            True if the input was recognised as a command (and handled),
            False if it should be treated as a research question.
        """
        if cmd.startswith("/ingest"):
            filepath = cmd[7:].strip()
            if not filepath:
                print("Usage: /ingest <filepath>")
                return True
            try:
                doc_id = self.searcher.add_document_file(filepath)
                print(f"✓ Ingested: {os.path.basename(filepath)}")
            except FileNotFoundError:
                print(f"✗ File not found: {filepath}")
            except ValueError as e:
                print(f"✗ {e}")
            return True

        if cmd == "/documents":
            docs = self.doc_store.list_documents()
            if not docs:
                print("No documents ingested yet.")
            else:
                print(f"Ingested documents ({len(docs)}):")
                for d in docs:
                    print(f"  • {d['document_name']} ({d['chunk_count']} chunks)")
            return True

        if cmd.startswith("/search"):
            query = cmd[7:].strip()
            if not query:
                print("Usage: /search <query>")
                return True
            chunks = self.searcher.search(query, k=5)
            if not chunks:
                print("No results found.")
            else:
                print(f"Top {len(chunks)} results:")
                for i, c in enumerate(chunks, 1):
                    print(f"  [{i}] {c.document_name}: {c.content[:100]}...")
            return True

        if cmd == "/memory":
            facts     = self.fact_store.get_all_facts()
            mem_count = self.memory.count()
            ep_count  = len(self.episode_store.get_recent(1000))
            print(f"\n{'='*50}")
            print(f"  KNOWLEDGE BASE")
            print(f"{'='*50}")
            print(f"Facts: {len(facts)}")
            if facts:
                print(self.fact_store.format_facts_for_prompt(facts))
            print(f"\nSemantic memories: {mem_count} chunks")
            print(f"Research episodes: {ep_count} sessions")
            return True

        if cmd == "/sources":
            if not self._last_result:
                print("No previous answer to show sources for.")
            else:
                sources = self._last_result.get("sources", [])
                queries = self._last_result.get("queries_used", [])
                print(f"\nQueries used: {queries}")
                print(f"Sources ({len(sources)}):")
                for s in sources:
                    print(f"  • {s}")
            return True

        if cmd == "/help":
            print("""
Commands:
  /ingest <filepath>  — ingest a document (PDF or TXT)
  /documents          — list all ingested documents
  /search <query>     — direct keyword+vector search
  /memory             — show knowledge base (facts + memories)
  /sources            — show sources from last answer
  /help               — show this message
  quit / exit         — end session
            """)
            return True

        return False

    # ------------------------------------------------------------------
    # Memory augmentation
    # ------------------------------------------------------------------

    def _augment_with_memory(self, question: str) -> str:
        """
        Search FactStore and MemoryStore for context relevant to question.

        Args:
            question: The user's research question.

        Returns:
            Formatted context string ready for prompt injection, or ""
            if no relevant prior knowledge is found.
        """
        facts    = self.fact_store.search_facts(question, k=5)
        memories = self.memory.search(question, k=3)

        if not facts and not memories:
            return ""

        parts: list[str] = []
        if facts:
            parts.append(
                "Known facts:\n"
                + self.fact_store.format_facts_for_prompt(facts)
            )
        if memories:
            parts.append(
                "Relevant memories:\n"
                + self.memory.format_for_prompt(memories)
            )
        return "\n\n".join(parts)

    # ------------------------------------------------------------------
    # Post-answer persistence
    # ------------------------------------------------------------------

    def _save_research_findings(
        self,
        question: str,
        answer: str,
        chunks: list,
    ) -> None:
        """
        Persist the answer as a semantic memory and extract typed facts.

        Args:
            question: The original research question.
            answer: The generated answer text.
            chunks: Retrieved document chunks (currently unused; reserved
                for future citation-level storage).
        """
        self.memory.save(
            f"Q: {question}\nA: {answer[:500]}",
            metadata={
                "type": "research_finding",
                "timestamp": datetime.utcnow().isoformat(),
            },
        )

        facts = self.fact_extractor.extract_and_save(
            answer,
            self.fact_store,
            source=f"research_{question[:30]}",
        )
        if facts:
            print(f"  [MEMORY] Saved {len(facts)} facts from answer")

    # ------------------------------------------------------------------
    # Answer formatting
    # ------------------------------------------------------------------

    def _format_answer(self, result: dict) -> str:
        """
        Format an AgenticRAG result dict into a human-readable string.

        Args:
            result: Dict as returned by AgenticRAG.query(), with keys
                answer, sources, queries_used, retrieval_steps.

        Returns:
            Multi-line formatted string including answer, sources,
            retrieval diagnostics, and confidence rating.
        """
        answer  = result["answer"]
        sources = result.get("sources", [])
        queries = result.get("queries_used", [])
        steps   = result.get("retrieval_steps", 1)

        confidence = "high"
        if steps > 2:
            confidence = "medium"
        if "don't have" in answer.lower() or "not found" in answer.lower():
            confidence = "low"

        output = f"\n{answer}\n"

        if sources:
            output += f"\nSOURCES ({len(sources)} documents):\n"
            for s in sources:
                output += f"  • {s}\n"

        if queries and len(queries) > 1:
            output += f"\nRETRIEVAL: {steps} steps, {len(queries)} queries\n"

        output += f"CONFIDENCE: {confidence}\n"
        return output

    # ------------------------------------------------------------------
    # Answer pipeline
    # ------------------------------------------------------------------

    def answer(self, question: str) -> str:
        """
        Answer a research question using AgenticRAG with memory injection.

        Pipeline:
        1. Search FactStore + MemoryStore for prior knowledge.
        2. Inject prior knowledge into the question if found.
        3. Run AgenticRAG (hybrid search + iterative retrieval).
        4. Persist the answer as a memory and extract facts.
        5. Return the formatted answer string.

        Args:
            question: The user's research question.

        Returns:
            Formatted answer string with sources and confidence rating.
        """
        memory_context = self._augment_with_memory(question)

        augmented_question = question
        if memory_context:
            print("[MEMORY] Using prior knowledge...")
            augmented_question = (
                f"{question}\n\n"
                f"Prior knowledge (use if relevant):\n{memory_context}"
            )

        result = self.agent.query(augmented_question)
        self._last_result = result
        self._session_questions += 1

        self._save_research_findings(question, result["answer"], [])

        return self._format_answer(result)

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Start the interactive CLI research session."""
        docs  = self.doc_store.list_documents()
        facts = self.fact_store.get_all_facts()

        print(f"\n{'='*55}")
        print(f"  Document Research Assistant")
        print(f"{'='*55}")
        print(f"  Documents: {len(docs)} ingested")
        print(f"  Knowledge: {len(facts)} facts in memory")
        print(f"  Type /help for commands, quit to exit\n")

        while True:
            try:
                user_input = input("Research> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                break

            if not user_input:
                continue

            if user_input.lower() in ("quit", "exit"):
                duration = time.time() - self._session_start
                print(
                    f"\nSession: {self._session_questions} questions "
                    f"in {duration:.0f}s"
                )
                break

            if self._handle_command(user_input):
                continue

            print()
            response = self.answer(user_input)
            print(response)


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    assistant = DocumentResearchAssistant()
    assistant.run()
