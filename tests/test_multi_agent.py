"""
tests/test_multi_agent.py

Tests for week8-multiagent: WorkerDefinition, WorkerResult, BaseWorker,
OrchestratorAgent, run_parallel, and SynthesisWorker.

All Claude API calls are mocked via unittest.mock.patch.
ThreadPoolExecutor is mocked where concurrency behaviour is under test.
"""

import json
import sys
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ── path setup ─────────────────────────────────────────────────────────────────
_REPO = Path(__file__).parent.parent
sys.path.insert(0, str(_REPO / "week8-multiagent"))
sys.path.insert(0, str(_REPO / "week2-streaming"))

from base_worker import BaseWorker, WorkerDefinition, WorkerResult
from orchestrator import OrchestratorAgent
from synthesis_worker import create_synthesis_worker


# ── shared helpers ─────────────────────────────────────────────────────────────

def _usage(inp: int = 10, out: int = 20) -> dict:
    return {"input_tokens": inp, "output_tokens": out}


def _simple_definition(name: str = "test_worker", max_steps: int = 3) -> WorkerDefinition:
    return WorkerDefinition(
        name=name,
        description=f"{name} description",
        system_prompt="You are a test worker.",
        tools=[],
        tool_functions={},
        max_steps=max_steps,
    )


def _result_response(
    status: str = "success",
    result=None,
    confidence: str = "high",
    sources: list | None = None,
) -> str:
    payload = json.dumps({
        "status": status,
        "result": result if result is not None else {"findings": "data"},
        "confidence": confidence,
        "sources": sources if sources is not None else [],
    })
    return f"<thought>Done.</thought><result>{payload}</result>"


# ══════════════════════════════════════════════════════════════════════════════
# 1. Dataclass initialisation
# ══════════════════════════════════════════════════════════════════════════════

class TestWorkerDefinition:

    def test_initializes_correctly(self):
        fn = lambda x: x
        defn = WorkerDefinition(
            name="retrieval",
            description="retrieves documents",
            system_prompt="You retrieve.",
            tools=[{"name": "search"}],
            tool_functions={"search": fn},
            model="claude-haiku-4-5-20251001",
            max_steps=4,
        )
        assert defn.name == "retrieval"
        assert defn.description == "retrieves documents"
        assert defn.system_prompt == "You retrieve."
        assert defn.tools == [{"name": "search"}]
        assert defn.tool_functions == {"search": fn}
        assert defn.model == "claude-haiku-4-5-20251001"
        assert defn.max_steps == 4

    def test_default_model_and_max_steps(self):
        defn = WorkerDefinition(
            name="w", description="d", system_prompt="s",
            tools=[], tool_functions={},
        )
        assert defn.model == "claude-sonnet-4-5"
        assert defn.max_steps == 6


class TestWorkerResult:

    def test_initializes_correctly(self):
        wr = WorkerResult(
            status="success",
            result={"key": "value"},
            confidence="high",
            sources=["doc1.pdf"],
            steps_taken=2,
            tokens_used=100,
            worker_name="retrieval",
        )
        assert wr.status == "success"
        assert wr.result == {"key": "value"}
        assert wr.confidence == "high"
        assert wr.sources == ["doc1.pdf"]
        assert wr.steps_taken == 2
        assert wr.tokens_used == 100
        assert wr.worker_name == "retrieval"


# ══════════════════════════════════════════════════════════════════════════════
# 2. BaseWorker.run()
# ══════════════════════════════════════════════════════════════════════════════

class TestBaseWorkerRun:

    def test_parses_result_tag_and_returns_worker_result(self):
        """<result> JSON on step 1 → WorkerResult populated correctly."""
        response = _result_response(
            status="success",
            result={"findings": "lots of info"},
            confidence="high",
            sources=["doc_a.pdf"],
        )
        with patch("base_worker.APIClient") as MockAPI:
            MockAPI.return_value.complete.return_value = (response, _usage(10, 20))
            worker = BaseWorker(_simple_definition())
            wr = worker.run("test task")

        assert wr.status == "success"
        assert wr.result == {"findings": "lots of info"}
        assert wr.confidence == "high"
        assert wr.sources == ["doc_a.pdf"]
        assert wr.worker_name == "test_worker"
        assert wr.steps_taken == 1
        assert wr.tokens_used == 30   # 10 + 20

    def test_continues_loop_when_action_tag_found(self):
        """<action> on step 1 → tool is called, loop continues, <result> on step 2."""
        action_response = (
            "<thought>Need to search.</thought>"
            '<action>my_tool("query")</action>'
        )
        final_response = _result_response(
            result="found it", confidence="medium",
        )
        mock_tool = MagicMock(return_value="tool output")
        defn = WorkerDefinition(
            name="looping_worker", description="d", system_prompt="s",
            tools=[{"name": "my_tool", "description": "searches"}],
            tool_functions={"my_tool": mock_tool},
            max_steps=5,
        )
        with patch("base_worker.APIClient") as MockAPI:
            MockAPI.return_value.complete.side_effect = [
                (action_response, _usage()),
                (final_response, _usage()),
            ]
            worker = BaseWorker(defn)
            wr = worker.run("find something")

        assert wr.status == "success"
        assert wr.steps_taken == 2
        mock_tool.assert_called_once_with("query")

    def test_returns_partial_at_max_steps(self):
        """Exhausting max_steps without <result> → status='partial'."""
        # Always returns an action so the loop never resolves.
        action_response = (
            "<thought>Still searching.</thought>"
            '<action>my_tool("q")</action>'
        )
        defn = WorkerDefinition(
            name="partial_worker", description="d", system_prompt="s",
            tools=[{"name": "my_tool"}],
            tool_functions={"my_tool": lambda q: "result"},
            max_steps=2,
        )
        with patch("base_worker.APIClient") as MockAPI:
            MockAPI.return_value.complete.return_value = (action_response, _usage())
            worker = BaseWorker(defn)
            wr = worker.run("never-ending task")

        assert wr.status == "partial"
        assert wr.steps_taken == 2

    def test_returns_failure_on_exception(self):
        """Unhandled exception in complete() → status='failure', result contains message."""
        with patch("base_worker.APIClient") as MockAPI:
            MockAPI.return_value.complete.side_effect = RuntimeError("API exploded")
            worker = BaseWorker(_simple_definition())
            wr = worker.run("some task")

        assert wr.status == "failure"
        assert "API exploded" in str(wr.result)
        assert wr.confidence == "low"


# ══════════════════════════════════════════════════════════════════════════════
# 3. BaseWorker._execute_tool()
# ══════════════════════════════════════════════════════════════════════════════

class TestBaseWorkerExecuteTool:

    def test_returns_error_string_for_unknown_tool(self):
        """Unknown tool name → ERROR: string that names the unknown tool and lists known tools."""
        defn = WorkerDefinition(
            name="w", description="d", system_prompt="s",
            tools=[],
            tool_functions={"known_tool": lambda x: x},
        )
        with patch("base_worker.APIClient"):
            worker = BaseWorker(defn)

        result = worker._execute_tool('unknown_tool("arg")')

        assert result.startswith("ERROR:")
        assert "unknown_tool" in result
        assert "known_tool" in result


# ══════════════════════════════════════════════════════════════════════════════
# 4. OrchestratorAgent initialisation — tool list
# ══════════════════════════════════════════════════════════════════════════════

class TestOrchestratorAgentInit:

    def test_builds_correct_tool_list_from_worker_definitions(self):
        """Tool list must contain one entry per worker plus call_workers_parallel."""
        workers = [
            WorkerDefinition(
                name="retriever", description="retrieves docs",
                system_prompt="s", tools=[], tool_functions={},
            ),
            WorkerDefinition(
                name="fact_checker", description="checks facts",
                system_prompt="s", tools=[], tool_functions={},
            ),
        ]
        with patch("orchestrator.APIClient"), patch("base_worker.APIClient"):
            agent = OrchestratorAgent(workers)
            agent.shutdown()

        tool_names = [t["name"] for t in agent._tool_definitions]
        assert "call_retriever" in tool_names
        assert "call_fact_checker" in tool_names
        assert "call_workers_parallel" in tool_names

        retriever_def = next(t for t in agent._tool_definitions if t["name"] == "call_retriever")
        assert retriever_def["description"] == "retrieves docs"
        assert "task" in retriever_def["input_schema"]["properties"]
        assert "task" in retriever_def["input_schema"]["required"]


# ══════════════════════════════════════════════════════════════════════════════
# 5. OrchestratorAgent.run()
# ══════════════════════════════════════════════════════════════════════════════

class TestOrchestratorAgentRun:

    def _one_worker_setup(self):
        return [
            WorkerDefinition(
                name="retriever", description="retrieves docs",
                system_prompt="s", tools=[], tool_functions={},
            )
        ]

    def test_returns_result_when_final_found(self):
        """<final> JSON on step 1 → dict with answer, total_tokens, orchestration_steps."""
        final_payload = json.dumps({
            "answer": "The answer is 42.",
            "confidence": "high",
            "sources": ["doc.pdf"],
        })
        response = f"<thought>I know.</thought><final>{final_payload}</final>"

        with patch("orchestrator.APIClient") as MockOrcAPI, \
             patch("base_worker.APIClient"):
            MockOrcAPI.return_value.complete.return_value = (response, _usage(50, 100))
            agent = OrchestratorAgent(self._one_worker_setup(), max_orchestration_steps=5)
            result = agent.run("What is 6×7?", verbose=False)
            agent.shutdown()

        assert result["answer"] == "The answer is 42."
        assert result["confidence"] == "high"
        assert result["orchestration_steps"] == 1
        assert result["total_tokens"] == 150

    def test_calls_worker_when_action_found(self):
        """<action> on step 1 → worker.run called; <final> on step 2 → result returned."""
        action_response = (
            '<thought>Ask retriever.</thought>'
            '<action>call_retriever("find docs about X")</action>'
        )
        final_payload = json.dumps({
            "answer": "X is Y.",
            "confidence": "medium",
            "sources": ["x.pdf"],
        })
        final_response = f"<thought>Synthesized.</thought><final>{final_payload}</final>"

        mock_worker_result = WorkerResult(
            status="success", result={"text": "X is Y"}, confidence="high",
            sources=["x.pdf"], steps_taken=1, tokens_used=50, worker_name="retriever",
        )

        with patch("orchestrator.APIClient") as MockOrcAPI, \
             patch("base_worker.APIClient"):
            MockOrcAPI.return_value.complete.side_effect = [
                (action_response, _usage()),
                (final_response, _usage()),
            ]
            agent = OrchestratorAgent(self._one_worker_setup(), max_orchestration_steps=5)
            # _tool_functions stores the bound-method reference captured at __init__,
            # so we must patch both _workers and _tool_functions together.
            mock_run = MagicMock(return_value=mock_worker_result)
            agent._workers["retriever"].run = mock_run
            agent._tool_functions["call_retriever"] = mock_run
            result = agent.run("Find info about X", verbose=False)
            agent.shutdown()

        mock_run.assert_called_once_with("find docs about X")
        assert result["answer"] == "X is Y."
        assert "retriever" in result["workers_used"]

    def test_returns_partial_when_max_steps_reached(self):
        """Orchestrator never emits <action> or <final> → status='partial'."""
        stuck_response = "<thought>I am stuck thinking...</thought>"

        with patch("orchestrator.APIClient") as MockOrcAPI, \
             patch("base_worker.APIClient"):
            MockOrcAPI.return_value.complete.return_value = (stuck_response, _usage())
            agent = OrchestratorAgent(self._one_worker_setup(), max_orchestration_steps=2)
            result = agent.run("Unanswerable?", verbose=False)
            agent.shutdown()

        assert result.get("status") == "partial"
        assert result["orchestration_steps"] == 2


# ══════════════════════════════════════════════════════════════════════════════
# 6. run_parallel()
# ══════════════════════════════════════════════════════════════════════════════

class TestRunParallel:

    def _two_worker_agent(self):
        workers = [
            WorkerDefinition(
                name="worker_a", description="a", system_prompt="s",
                tools=[], tool_functions={},
            ),
            WorkerDefinition(
                name="worker_b", description="b", system_prompt="s",
                tools=[], tool_functions={},
            ),
        ]
        with patch("orchestrator.APIClient"), patch("base_worker.APIClient"):
            return OrchestratorAgent(workers)

    def test_returns_results_from_all_workers(self):
        """run_parallel() should return one WorkerResult per submitted worker."""
        agent = self._two_worker_agent()
        result_a = WorkerResult("success", "result_a", "high", [], 1, 10, "worker_a")
        result_b = WorkerResult("success", "result_b", "high", [], 1, 10, "worker_b")

        agent._workers["worker_a"].run = MagicMock(return_value=result_a)
        agent._workers["worker_b"].run = MagicMock(return_value=result_b)

        tasks = [
            {"worker": "worker_a", "task": "do A"},
            {"worker": "worker_b", "task": "do B"},
        ]
        results = agent.run_parallel(tasks)
        agent.shutdown()

        assert set(results.keys()) == {"worker_a", "worker_b"}
        assert results["worker_a"].result == "result_a"
        assert results["worker_b"].result == "result_b"

    def test_executes_workers_concurrently(self):
        """run_parallel() submits every task to the executor before waiting."""
        agent = self._two_worker_agent()

        result_a = WorkerResult("success", "a", "high", [], 1, 10, "worker_a")
        result_b = WorkerResult("success", "b", "high", [], 1, 10, "worker_b")

        agent._workers["worker_a"].run = MagicMock(return_value=result_a)
        agent._workers["worker_b"].run = MagicMock(return_value=result_b)

        future_a: Future = Future()
        future_a.set_result(result_a)
        future_b: Future = Future()
        future_b.set_result(result_b)

        mock_executor = MagicMock()
        mock_executor.submit.side_effect = [future_a, future_b]
        agent._executor = mock_executor

        tasks = [
            {"worker": "worker_a", "task": "do A"},
            {"worker": "worker_b", "task": "do B"},
        ]
        with patch("orchestrator.as_completed", return_value=iter([future_a, future_b])):
            results = agent.run_parallel(tasks)

        assert mock_executor.submit.call_count == 2
        assert "worker_a" in results
        assert "worker_b" in results

    def test_raises_for_unknown_worker(self):
        """Passing a worker name that was not registered → ValueError."""
        agent = self._two_worker_agent()
        with pytest.raises(ValueError, match="Unknown worker"):
            agent.run_parallel([{"worker": "nonexistent", "task": "t"}])
        agent.shutdown()


# ══════════════════════════════════════════════════════════════════════════════
# 7. SynthesisWorker — no tools, exits on step 1
# ══════════════════════════════════════════════════════════════════════════════

class TestSynthesisWorker:

    def test_exits_loop_on_first_result(self):
        """SynthesisWorker (max_steps=1, tool_functions={}) resolves on step 1."""
        result_payload = {
            "status": "success",
            "result": {
                "report": "This is the report.",
                "section_count": 3,
                "word_count": 100,
            },
            "confidence": "high",
            "sources": ["doc1.pdf", "doc2.pdf"],
        }
        response = (
            "<thought>I have synthesized the findings.</thought>"
            f"<result>{json.dumps(result_payload)}</result>"
        )

        with patch("base_worker.APIClient") as MockAPI:
            MockAPI.return_value.complete.return_value = (response, _usage())
            defn = create_synthesis_worker()
            worker = BaseWorker(defn)
            wr = worker.run("Synthesize these findings: ...")

        assert wr.status == "success"
        assert wr.steps_taken == 1
        assert wr.confidence == "high"
        assert "report" in wr.result
        assert wr.sources == ["doc1.pdf", "doc2.pdf"]
        MockAPI.return_value.complete.assert_called_once()
