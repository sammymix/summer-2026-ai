"""
week8-multiagent/failure_test.py

Tests for BaseWorker retry logic and orchestrator failure recovery.

Test 1: run_with_retry on a deliberately flaky worker (fails 2/3 calls).
Test 2: orchestrator with the flaky worker in the mix — confirms graceful
        degradation and gap acknowledgement in the final answer.

Run from the repo root:
  python week8-multiagent/failure_test.py
"""

import logging
import sys
from pathlib import Path

_REPO = Path(__file__).parent.parent
sys.path.insert(0, str(_REPO / "week2-streaming"))
sys.path.insert(0, str(Path(__file__).parent))

from base_worker import BaseWorker, WorkerDefinition
from orchestrator import OrchestratorAgent
from synthesis_worker import create_synthesis_worker

logging.basicConfig(level=logging.WARNING)

# ── Flaky search tool ─────────────────────────────────────────────────────────

flaky_call_count = 0


def flaky_search(query: str) -> str:
    global flaky_call_count
    flaky_call_count += 1
    if flaky_call_count % 3 != 0:  # fails 2 out of 3 times
        raise RuntimeError(f"Simulated API failure (call {flaky_call_count})")
    return f"Search results for: {query} — found relevant information about RAG systems."


flaky_worker_def = WorkerDefinition(
    name="flaky_retrieval",
    description="A retrieval worker that sometimes fails (for testing)",
    system_prompt="You are a retrieval worker. Search for the requested information.",
    tools=[{
        "name": "search",
        "description": "Search documents for relevant information",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    }],
    tool_functions={"search": flaky_search},
    model="claude-haiku-4-5-20251001",
    max_steps=3,
)

# ── Test 1: run_with_retry on the flaky worker ────────────────────────────────

print("=" * 60)
print("TEST 1: run_with_retry on flaky worker")
print("=" * 60)
print("Worker fails on calls 1, 2 — succeeds on call 3 (every 3rd call).")
print()

flaky_call_count = 0  # reset for test 1
worker = BaseWorker(flaky_worker_def, max_retries=2)
result = worker.run_with_retry("Find information about RAG")

print()
print(f"Final status:     {result.status}")
print(f"Final confidence: {result.confidence}")
print(f"Steps taken:      {result.steps_taken}")
print(f"Tokens used:      {result.tokens_used:,}")
print(f"Result snippet:   {str(result.result)[:120]}")

attempts_needed = flaky_call_count  # each run() makes at least one tool call
if result.status == "success":
    print(f"\nFlaky worker succeeded after {attempts_needed} tool call(s) across retries.")
else:
    print(f"\nFlaky worker failed after all retries ({worker._max_retries} retries attempted).")

# ── Test 2: orchestrator with flaky worker in the mix ─────────────────────────

print()
print("=" * 60)
print("TEST 2: Orchestrator with flaky worker + synthesizer")
print("=" * 60)
print("Orchestrator must handle flaky_retrieval failures and recover.")
print()

flaky_call_count = 0  # reset for test 2
synthesis_def = create_synthesis_worker()

orchestrator = OrchestratorAgent(
    workers=[flaky_worker_def, synthesis_def],
    model="claude-sonnet-4-5",
    max_orchestration_steps=8,
)

result = orchestrator.run(
    "What are the key components of a RAG system?",
    verbose=True,
)
orchestrator.shutdown()

print()
print("=" * 60)
print("ORCHESTRATOR RESULT")
print("=" * 60)
print(f"Confidence:  {result.get('confidence', 'N/A')}")
print(f"Gaps:        {result.get('gaps', [])}")
print(f"Workers:     {result.get('workers_used', [])}")
print(f"Steps:       {result.get('orchestration_steps', 0)}")
print(f"Tokens:      {result.get('total_tokens', 0):,}")
print()

answer = result.get("answer", "No answer.")
gaps = result.get("gaps", [])

if gaps:
    print(f"Flaky worker failed after retries — orchestrator recovered.")
    print(f"Gaps acknowledged in report: {gaps}")
else:
    print("Flaky worker eventually succeeded — orchestrator produced complete answer.")

print()
print("Answer preview:")
print(answer[:400] + ("..." if len(answer) > 400 else ""))
