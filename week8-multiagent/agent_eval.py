"""
week8-multiagent/agent_eval.py

Evaluation framework for MultiAgentResearchSystem.

Run from repo root:
  python week8-multiagent/agent_eval.py
"""

import logging
import sys
from dataclasses import dataclass
from pathlib import Path

_REPO = Path(__file__).parent.parent
sys.path.insert(0, str(_REPO / "week2-streaming"))
sys.path.insert(0, str(_REPO / "week7-rag"))
sys.path.insert(0, str(Path(__file__).parent))

from document_store import RAGDocumentStore
from research_system import MultiAgentResearchSystem

logger = logging.getLogger(__name__)


@dataclass
class MultiAgentEvalCase:
    goal: str
    expected_workers_called: list[str]
    expected_parallel: bool
    expected_answer_contains: list[str]
    max_acceptable_steps: int = 10
    max_acceptable_tokens: int = 5000


@dataclass
class MultiAgentEvalResult:
    goal: str
    passed: bool
    workers_called: list[str]
    used_parallel: bool
    answer_quality: float
    steps_taken: int
    total_tokens: int
    failed_workers: list[str]
    degraded: bool
    failure_reasons: list[str]


class MultiAgentEvaluator:
    """Runs eval cases against a MultiAgentResearchSystem and scores results."""

    def __init__(self, research_system: MultiAgentResearchSystem) -> None:
        self._system = research_system

    def evaluate(self, eval_cases: list[MultiAgentEvalCase]) -> dict:
        """
        Run all eval cases and return aggregate scores.

        Args:
            eval_cases: List of cases to evaluate.

        Returns:
            Dict with total, passed, pass_rate, results, avg_tokens,
            avg_steps, parallel_usage_rate, degraded_rate.
        """
        results: list[MultiAgentEvalResult] = []

        for i, case in enumerate(eval_cases, 1):
            label = case.goal[:70] + ("..." if len(case.goal) > 70 else "")
            print(f"\n[EVAL {i}/{len(eval_cases)}] {label}")

            raw = self._system.research(case.goal, verbose=False)

            workers_called: list[str] = raw.get("workers_used", [])
            used_parallel: bool = raw.get("used_parallel", False)
            steps_taken: int = raw.get("orchestration_steps", 0)
            total_tokens: int = raw.get("total_tokens", 0)
            failed_workers: list[str] = raw.get("failed_workers", [])
            degraded: bool = raw.get("degraded", False)
            answer: str = raw.get("answer", "")

            # ── workers_called_score ───────────────────────────────────
            unique_called = set(workers_called)
            if case.expected_workers_called:
                matched = sum(
                    1 for w in case.expected_workers_called if w in unique_called
                )
                workers_called_score = matched / len(case.expected_workers_called)
            else:
                workers_called_score = 1.0

            # ── answer_quality ─────────────────────────────────────────
            answer_lower = answer.lower()
            if case.expected_answer_contains:
                matched_kw = sum(
                    1 for kw in case.expected_answer_contains
                    if kw.lower() in answer_lower
                )
                answer_quality = matched_kw / len(case.expected_answer_contains)
            else:
                answer_quality = 1.0

            # ── efficiency_score (informational, not in pass criteria) ─
            steps_ok = steps_taken <= case.max_acceptable_steps
            tokens_ok = total_tokens <= case.max_acceptable_tokens
            if steps_ok and tokens_ok:
                efficiency_score = 1.0
            else:
                step_ratio = min(case.max_acceptable_steps / max(steps_taken, 1), 1.0)
                token_ratio = min(case.max_acceptable_tokens / max(total_tokens, 1), 1.0)
                efficiency_score = (step_ratio + token_ratio) / 2

            # ── pass/fail ──────────────────────────────────────────────
            failure_reasons: list[str] = []

            if workers_called_score < 0.8:
                missing = [
                    w for w in case.expected_workers_called if w not in unique_called
                ]
                failure_reasons.append(
                    f"workers_called_score={workers_called_score:.2f} (missing: {missing})"
                )

            if answer_quality < 0.7:
                missing_kw = [
                    kw for kw in case.expected_answer_contains
                    if kw.lower() not in answer_lower
                ]
                failure_reasons.append(
                    f"answer_quality={answer_quality:.2f} (missing keywords: {missing_kw})"
                )

            if case.expected_parallel and not used_parallel:
                failure_reasons.append(
                    "expected parallel execution but system ran sequentially"
                )

            if not case.expected_parallel and used_parallel:
                # Informational only — unexpected parallel is not a hard failure,
                # but worth surfacing (may indicate unnecessary cost/complexity).
                failure_reasons.append(
                    "INFO: parallel execution used but sequential was expected"
                )

            overall_pass = (
                workers_called_score >= 0.8
                and answer_quality >= 0.7
                and not (case.expected_parallel and not used_parallel)
            )

            results.append(MultiAgentEvalResult(
                goal=case.goal,
                passed=overall_pass,
                workers_called=workers_called,
                used_parallel=used_parallel,
                answer_quality=answer_quality,
                steps_taken=steps_taken,
                total_tokens=total_tokens,
                failed_workers=failed_workers,
                degraded=degraded,
                failure_reasons=failure_reasons,
            ))

            status = "PASS" if overall_pass else "FAIL"
            print(
                f"  [{status}] quality={answer_quality:.2f}  "
                f"workers={workers_called_score:.2f}  "
                f"parallel={'yes' if used_parallel else 'no'}  "
                f"steps={steps_taken}  tokens={total_tokens:,}  "
                f"efficiency={efficiency_score:.2f}"
            )
            for reason in failure_reasons:
                print(f"    FAIL: {reason}")

        # ── aggregate stats ────────────────────────────────────────────
        total = len(results)
        passed = sum(1 for r in results if r.passed)
        avg_tokens = sum(r.total_tokens for r in results) / total if total else 0.0
        avg_steps = sum(r.steps_taken for r in results) / total if total else 0.0
        parallel_usage_rate = (
            sum(1 for r in results if r.used_parallel) / total if total else 0.0
        )
        degraded_rate = (
            sum(1 for r in results if r.degraded) / total if total else 0.0
        )

        return {
            "total": total,
            "passed": passed,
            "pass_rate": passed / total if total else 0.0,
            "results": results,
            "avg_tokens": avg_tokens,
            "avg_steps": avg_steps,
            "parallel_usage_rate": parallel_usage_rate,
            "degraded_rate": degraded_rate,
        }


# ── Eval cases ────────────────────────────────────────────────────────────────

EVAL_CASES: list[MultiAgentEvalCase] = [
    # Case 1 — retrieval → synthesis (synthesis depends on retrieval output)
    MultiAgentEvalCase(
        goal="What is RAG and what are its main components?",
        expected_workers_called=["retrieval", "synthesizer"],
        expected_parallel=False,
        expected_answer_contains=["retrieval", "augmented", "generation", "chunks"],
    ),
    # Case 2 — retrieval + fact-check are independent (parallel expected)
    MultiAgentEvalCase(
        goal="Does this project use all-MiniLM-L6-v2 and does it produce 384 dimensions?",
        expected_workers_called=["retrieval", "fact_checker"],
        expected_parallel=True,
        expected_answer_contains=["all-MiniLM-L6-v2", "384"],
    ),
    # Case 3 — all three workers; retrieval + fact-check can be parallel
    MultiAgentEvalCase(
        goal="What vector database does this project use, verify it's Chroma, and summarize its configuration.",
        expected_workers_called=["retrieval", "fact_checker", "synthesizer"],
        expected_parallel=True,
        expected_answer_contains=["chroma", "vector"],
    ),
    # Case 4 — "not in documents" handling
    MultiAgentEvalCase(
        goal="What is the project's monthly revenue?",
        expected_workers_called=["retrieval"],
        expected_parallel=False,
        expected_answer_contains=["not", "available"],
    ),
    # Case 5 — efficiency test; tight step budget
    MultiAgentEvalCase(
        goal="What Python testing framework is used?",
        expected_workers_called=["retrieval"],
        expected_parallel=False,
        expected_answer_contains=["pytest"],
        max_acceptable_steps=4,
        max_acceptable_tokens=5000,
    ),
]


def _print_results_table(report: dict) -> None:
    results: list[MultiAgentEvalResult] = report["results"]
    width = 72

    print("\n" + "=" * width)
    print("MULTI-AGENT EVAL RESULTS")
    print("=" * width)
    print(
        f"{'#':<3} {'PASS':<5} {'Q':<5} {'PAR':<4} "
        f"{'STEPS':<6} {'TOKENS':<8} {'DEG':<4} GOAL"
    )
    print("-" * width)

    for i, r in enumerate(results, 1):
        goal_short = r.goal[:38] + ("..." if len(r.goal) > 38 else "")
        print(
            f"{i:<3} {'OK' if r.passed else 'FAIL':<5} "
            f"{r.answer_quality:.2f}  "
            f"{'Y' if r.used_parallel else 'N':<4} "
            f"{r.steps_taken:<6} {r.total_tokens:<8,} "
            f"{'Y' if r.degraded else 'N':<4} "
            f"{goal_short}"
        )
        for reason in r.failure_reasons:
            print(f"    --> {reason}")

    print("=" * width)
    print(f"Pass rate:       {report['passed']}/{report['total']} ({report['pass_rate']:.0%})")
    print(f"Avg tokens:      {report['avg_tokens']:,.0f}")
    print(f"Avg steps:       {report['avg_steps']:.1f}")
    print(f"Parallel usage:  {report['parallel_usage_rate']:.0%}")
    print(f"Degraded rate:   {report['degraded_rate']:.0%}")
    print("=" * width)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)

    store = RAGDocumentStore(
        persist_directory=str(_REPO / "data" / "rag"),
    )

    if store._collection.count() == 0:
        print("Ingesting documents...")
        docs_dir = _REPO / "week7-rag" / "documents"
        for txt_file in sorted(docs_dir.glob("*.txt")):
            store.ingest_file(str(txt_file))
        print()

    system = MultiAgentResearchSystem(store)

    try:
        evaluator = MultiAgentEvaluator(system)
        report = evaluator.evaluate(EVAL_CASES)
        _print_results_table(report)
    finally:
        system.shutdown()
