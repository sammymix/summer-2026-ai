"""
week8-multiagent/orchestrator.py

OrchestratorAgent: decomposes a research goal, delegates to specialized
workers, and synthesizes a final answer.
"""

import json
import logging
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "week2-streaming"))

from modules.api_client import APIClient
from modules.agent_utils import extract_tag, parse_action

from base_worker import BaseWorker, WorkerDefinition, WorkerResult

logger = logging.getLogger(__name__)


class OrchestratorAgent:
    """
    Coordinates a set of BaseWorker instances to answer a research goal.

    The orchestrator runs its own ReAct loop using XML tags.  On each step it
    either calls a worker (via <action>) or emits a <final> answer.
    """

    def __init__(
        self,
        workers: list[WorkerDefinition],
        model: str = "claude-sonnet-4-5",
        max_orchestration_steps: int = 10,
    ) -> None:
        self._workers: dict[str, BaseWorker] = {
            w.name: BaseWorker(w) for w in workers
        }
        self._worker_defs: list[WorkerDefinition] = workers
        self._api = APIClient(model=model)
        self._max_steps = max_orchestration_steps

        # Build tool definitions for documentation / future native tool-use
        self._tool_definitions: list[dict] = [
            {
                "name": f"call_{w.name}",
                "description": w.description,
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "task": {
                            "type": "string",
                            "description": "Specific task for this worker",
                        }
                    },
                    "required": ["task"],
                },
            }
            for w in workers
        ]

        # Build dispatch map  "call_{name}" → worker.run_with_retry
        self._tool_functions: dict[str, callable] = {
            f"call_{w.name}": self._workers[w.name].run_with_retry for w in workers
        }

        self._tool_definitions.append({
            "name": "call_workers_parallel",
            "description": (
                "Run multiple workers simultaneously and collect all results. "
                "Use when independent sub-tasks can be executed in parallel."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "tasks": {
                        "type": "array",
                        "description": 'List of {"worker": str, "task": str} objects',
                        "items": {"type": "object"},
                    }
                },
                "required": ["tasks"],
            },
        })

        self._executor = ThreadPoolExecutor(max_workers=5)
        self._failed_workers: list[str] = []

    def shutdown(self) -> None:
        """Shut down the thread pool executor."""
        self._executor.shutdown(wait=True)

    def run_parallel(self, tasks: list[dict]) -> dict[str, WorkerResult]:
        """
        Submit all tasks to the executor simultaneously and collect results.

        Args:
            tasks: List of dicts with keys "worker" (name) and "task" (str).

        Returns:
            Dict mapping worker_name → WorkerResult.

        Raises:
            ValueError: If any worker name is not registered.
        """
        for t in tasks:
            if t["worker"] not in self._workers:
                available = ", ".join(self._workers.keys())
                raise ValueError(
                    f"Unknown worker '{t['worker']}'. Available: {available}"
                )

        print(f"[PARALLEL] Started {len(tasks)} tasks")
        start = time.monotonic()

        future_to_worker: dict = {
            self._executor.submit(self._workers[t["worker"]].run, t["task"]): t["worker"]
            for t in tasks
        }

        results: dict[str, WorkerResult] = {}
        for future in as_completed(future_to_worker):
            worker_name = future_to_worker[future]
            try:
                result: WorkerResult = future.result()
            except Exception as exc:
                logger.exception("Worker '%s' raised unexpectedly in parallel: %s", worker_name, exc)
                result = WorkerResult(
                    status="failure",
                    result=str(exc),
                    confidence="low",
                    sources=[],
                    steps_taken=0,
                    tokens_used=0,
                    worker_name=worker_name,
                )
            results[worker_name] = result
            print(f"[PARALLEL] {worker_name} completed ({result.status})")

        elapsed = time.monotonic() - start
        print(f"[PARALLEL] All done in {elapsed:.2f}s")
        return results

    # ------------------------------------------------------------------
    # System prompt
    # ------------------------------------------------------------------

    def _build_orchestrator_system(self, goal: str) -> str:
        worker_lines = "\n".join(
            f"  <worker name='{w.name}'>{w.description}</worker>"
            for w in self._worker_defs
        )
        return f"""<role>Research orchestrator. Decompose the goal, delegate to workers, synthesize findings.</role>

<constraint>You have NO direct knowledge of the project documents. Every factual claim
in your final answer MUST come from a worker result received in this conversation.
Never answer from prior knowledge — always call workers first.</constraint>

<goal>{goal}</goal>

<workers>
{worker_lines}
</workers>

<step name="1_dependency_analysis">
Before calling any workers, output:
<analysis>
Subtasks needed:
1. [subtask]: depends on [none | subtask N]
2. [subtask]: depends on [none | subtask N]

Parallel group 1 (no dependencies): subtasks X, Y
Sequential after group 1: subtask Z
</analysis>
Then execute according to your dependency analysis.
</step>

<step name="2_execution">
PREFER call_workers_parallel whenever two or more subtasks have no dependency on each other.
Sequential calls are only appropriate when subtask B genuinely requires subtask A's output.
Single: <action>call_WORKERNAME("task")</action>
Parallel: <action>call_workers_parallel('[{{"worker":"name","task":"..."}}]')</action>
</step>

<step name="3_evaluate_results">
After each worker result, assess:
- status: success / partial / failure
- confidence: high / medium / low
- partial or low confidence: retry or proceed with uncertainty noted
- failure: retry or skip and mark the gap
</step>

<step name="4_sufficiency_check">
Before synthesizing, verify:
- Have I gathered information for ALL parts of the goal?
- Are there critical gaps or low-confidence findings?
- If yes: call additional workers before synthesizing.
- Only call synthesizer when coverage of the full goal is high-confidence.
</step>

<step name="5_final_answer">
When sufficient, emit:
<thought>brief reasoning</thought>
<final>
{{
  "answer": "complete answer to the goal",
  "confidence": "high|medium|low",
  "gaps": ["failed or low-confidence subtasks, or empty list"],
  "sources": ["documents used"],
  "workers_used": ["workers called"]
}}
</final>
If any subtask failed or returned low confidence, set confidence accordingly
and populate gaps — the synthesizer must acknowledge these explicitly.
</step>"""

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self, goal: str, verbose: bool = True) -> dict:
        """
        Run the orchestration loop and return a final answer dict.

        Args:
            goal:    Research question or task to accomplish.
            verbose: If True, prints step-by-step progress to stdout.

        Returns:
            Dict with keys: answer, confidence, sources, workers_used,
            total_tokens, orchestration_steps.  On partial completion,
            also includes status="partial".
        """
        self._failed_workers = []
        used_parallel = False
        history: list[dict] = [
            {"role": "user", "content": goal},
            # Pre-fill: forces the model to open with dependency analysis.
            # No trailing whitespace — API rejects it.
            {"role": "assistant", "content": "<analysis>\nSubtasks needed:"},
            # Follow-up: after the model completes its analysis in turn 1,
            # this turn blocks it from jumping straight to <final>.
            {"role": "user", "content": (
                "Good. Your analysis is noted. "
                "Now execute it — call the workers. "
                "Do NOT answer from prior knowledge."
            )},
        ]
        workers_called: list[str] = []
        total_tokens = 0

        for step in range(1, self._max_steps + 1):
            system = self._build_orchestrator_system(goal)

            text, usage = self._api.complete(
                system=system,
                messages=history,
                max_tokens=2048,
                use_cache=False,
            )
            total_tokens += usage.get("input_tokens", 0) + usage.get("output_tokens", 0)

            thought = extract_tag(text, "thought")
            action_tag = extract_tag(text, "action")
            final_tag = extract_tag(text, "final")
            # Note: <analysis> tag is intentionally not parsed.
            # Claude generates it to improve its own dependency reasoning
            # before deciding on actions. It is chain-of-thought scaffolding,
            # not structured data for this code to consume. The pre-filled
            # assistant turn in history forces Claude to open with the analysis
            # block; Python never reads what Claude wrote there.

            if verbose and thought:
                print(f"\n[ORCHESTRATOR step {step}]")
                print(f"THOUGHT: {thought}")

            # ── terminal: final answer ─────────────────────────────────
            if final_tag:
                result: dict | None = None
                try:
                    result = json.loads(final_tag)
                except json.JSONDecodeError:
                    m = re.search(r"\{.*\}", final_tag, re.DOTALL)
                    if m:
                        try:
                            result = json.loads(m.group())
                        except json.JSONDecodeError:
                            result = None
                if result is None:
                    logger.error("Orchestrator <final> tag contained unparseable JSON")
                    return {
                        "answer": "",
                        "status": "failure",
                        "error": "Orchestrator produced a <final> tag with unparseable JSON.",
                        "total_tokens": total_tokens,
                        "workers_used": workers_called,
                        "orchestration_steps": step,
                        "failed_workers": self._failed_workers,
                        "degraded": len(self._failed_workers) > 0,
                        "used_parallel": used_parallel,
                    }
                result["total_tokens"] = total_tokens
                result["workers_used"] = workers_called
                result["orchestration_steps"] = step
                result["failed_workers"] = self._failed_workers
                result["degraded"] = len(self._failed_workers) > 0
                result["used_parallel"] = used_parallel
                return result

            # ── action: delegate to a worker ───────────────────────────
            if action_tag:
                parsed = parse_action(action_tag)
                if parsed is None:
                    observation = f"ERROR: Could not parse action: {action_tag!r}"
                else:
                    tool_name, task = parsed

                    if verbose:
                        print(f"ACTION: {tool_name}('{task[:60]}')")

                    if tool_name == "call_workers_parallel":
                        try:
                            tasks_arg = json.loads(task)
                        except json.JSONDecodeError:
                            observation = f"ERROR: call_workers_parallel received invalid JSON: {task!r}"
                            history.append({"role": "assistant", "content": text})
                            history.append({"role": "user", "content": f"Worker result:\n{observation}"})
                            continue
                        if len(tasks_arg) >= 2:
                            used_parallel = True
                        try:
                            parallel_results = self.run_parallel(tasks_arg)
                        except ValueError as exc:
                            observation = f"ERROR: {exc}"
                            history.append({"role": "assistant", "content": text})
                            history.append({"role": "user", "content": f"Worker result:\n{observation}"})
                            continue
                        for wname in parallel_results:
                            workers_called.append(wname)
                        obs_dict = {}
                        for wname, r in parallel_results.items():
                            if r.status != "success":
                                print(f"  [WARNING] {wname} returned status={r.status}")
                                self._failed_workers.append(wname)
                                obs_dict[wname] = {
                                    "status": r.status,
                                    "result": r.result,
                                    "confidence": r.confidence,
                                    "failure_note": "This worker did not fully complete its task. Consider retrying or noting this gap.",
                                }
                            else:
                                obs_dict[wname] = {
                                    "status": r.status,
                                    "result": r.result,
                                    "confidence": r.confidence,
                                    "sources": r.sources,
                                }
                        observation = json.dumps(obs_dict)
                        if verbose:
                            print(
                                f"OBSERVATION: parallel results from "
                                f"{list(parallel_results)}"
                            )
                    else:
                        fn = self._tool_functions.get(tool_name)
                        if fn is not None:
                            worker_name = tool_name.replace("call_", "", 1)
                            worker_result: WorkerResult = fn(task)
                            workers_called.append(worker_name)
                            if worker_result.status != "success":
                                print(f"  [WARNING] {worker_name} returned status={worker_result.status}")
                                self._failed_workers.append(worker_name)
                                observation = json.dumps({
                                    "status": worker_result.status,
                                    "result": worker_result.result,
                                    "confidence": worker_result.confidence,
                                    "failure_note": "This worker did not fully complete its task. Consider retrying or noting this gap.",
                                })
                            else:
                                observation = json.dumps({
                                    "status": worker_result.status,
                                    "result": worker_result.result,
                                    "confidence": worker_result.confidence,
                                    "sources": worker_result.sources,
                                })
                            if verbose:
                                print(
                                    f"OBSERVATION: status={worker_result.status}, "
                                    f"confidence={worker_result.confidence}"
                                )
                        else:
                            available = ", ".join(self._tool_functions.keys()) or "(none)"
                            observation = f"Unknown worker '{tool_name}'. Available: {available}"

                history.append({"role": "assistant", "content": text})
                history.append({"role": "user", "content": f"Worker result:\n{observation}"})
                continue

            # ── no action and no final — orchestrator is done or stuck ──
            logger.warning("Orchestrator produced no <action> or <final> at step %d", step)
            break

        return {
            "answer": "Max orchestration steps reached without a complete answer.",
            "status": "partial",
            "total_tokens": total_tokens,
            "workers_used": workers_called,
            "orchestration_steps": self._max_steps,
            "failed_workers": self._failed_workers,
            "degraded": len(self._failed_workers) > 0,
            "used_parallel": used_parallel,
        }
