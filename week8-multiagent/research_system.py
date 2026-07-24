"""
week8-multiagent/research_system.py

MultiAgentResearchSystem: orchestrates retrieval, fact-checking,
and synthesis workers to answer research goals.
"""

import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_REPO = Path(__file__).parent.parent
sys.path.insert(0, str(_REPO / "week2-streaming"))
sys.path.insert(0, str(_REPO / "week7-rag"))
sys.path.insert(0, str(Path(__file__).parent))

from document_store import RAGDocumentStore
from orchestrator import OrchestratorAgent
from retrieval_worker import create_retrieval_worker
from fact_check_worker import create_fact_check_worker
from synthesis_worker import create_synthesis_worker

logger = logging.getLogger(__name__)


class MultiAgentResearchSystem:
    """
    Three-worker research pipeline: retrieval → fact-checking → synthesis.

    The orchestrator decides the sequence and can call workers in parallel
    via call_workers_parallel.  research_parallel() adds a second layer of
    parallelism at the goal level — multiple independent goals run
    concurrently via a system-level ThreadPoolExecutor.
    """

    def __init__(self, document_store: RAGDocumentStore) -> None:
        retrieval_def = create_retrieval_worker(document_store)
        fact_check_def = create_fact_check_worker(document_store)
        synthesis_def = create_synthesis_worker()

        self.orchestrator = OrchestratorAgent(
            workers=[retrieval_def, fact_check_def, synthesis_def],
            max_orchestration_steps=12,
        )
        # System-level executor for concurrent goals.
        # Separate from orchestrator._executor (which parallelises workers
        # within a single goal via call_workers_parallel).
        self._executor = ThreadPoolExecutor(max_workers=4)

    def research(self, goal: str, verbose: bool = True) -> dict:
        """
        Run a single research goal through the orchestration loop.

        Args:
            goal:    Research question or task to accomplish.
            verbose: Print step-by-step progress to stdout.

        Returns:
            Orchestrator result dict (answer, confidence, sources,
            workers_used, total_tokens, orchestration_steps).
        """
        return self.orchestrator.run(goal, verbose=verbose)

    def research_parallel(self, goals: list[str]) -> list[dict]:
        """
        Run multiple independent research goals simultaneously.

        Each goal is submitted to a thread pool and runs its own full
        orchestration loop.  orchestrator.run() is safe to call
        concurrently — all mutable state (history, workers_called,
        total_tokens) is local to each invocation.

        verbose is forced to False: interleaved output from concurrent
        goals is unreadable.

        Args:
            goals: List of independent research questions.

        Returns:
            List of result dicts in the same order as goals.
        """
        futures = [
            self._executor.submit(self.orchestrator.run, goal, False)
            for goal in goals
        ]
        return [f.result() for f in futures]

    def shutdown(self) -> None:
        """Drain the system executor and the orchestrator's worker executor."""
        self._executor.shutdown(wait=True)
        self.orchestrator.shutdown()


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)

    store = RAGDocumentStore(
        persist_directory=str(_REPO / "data" / "rag"),
    )

    if store._collection.count() == 0:
        docs_dir = _REPO / "week7-rag" / "documents"
        for txt_file in sorted(docs_dir.glob("*.txt")):
            store.ingest_file(str(txt_file))
        print()

    system = MultiAgentResearchSystem(store)

    # ── Test 1: single goal ───────────────────────────────────────────────────
    print("=" * 60)
    print("TEST 1: Single goal (sequential orchestration)")
    print("=" * 60)

    result = system.research(
        "What embedding model does this project use, "
        "verify that it produces 384 dimensions, and "
        "write a brief technical summary."
    )

    print("\nREPORT:")
    print(result.get("answer", "No answer produced."))
    print(f"\nWorkers used: {result.get('workers_used', [])}")
    print(f"Tokens:       {result.get('total_tokens', 0):,}")
    print(f"Steps:        {result.get('orchestration_steps', 0)}")

    # ── Test 2: parallel goals ────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("TEST 2: Parallel goals (system-level parallelism)")
    print("=" * 60)

    goals = [
        "What is retrieval augmented generation?",
        "What Python testing framework is recommended?",
        "What vector database does this project use?",
    ]
    results = system.research_parallel(goals)

    for goal, res in zip(goals, results):
        answer = res.get("answer", "No answer.")
        print(f"\nQ: {goal}")
        print(f"A: {answer[:200]}{'...' if len(answer) > 200 else ''}")

    system.shutdown()
