"""
tests/test_parallel_orchestrator.py

Tests for ParallelResearchOrchestrator in week8-multiagent/capstone/.

All API calls, workers, memory stores, and document stores are mocked.
No real network or filesystem access is performed.
"""

import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ── path setup ─────────────────────────────────────────────────────────────────
_REPO = Path(__file__).parent.parent
# Do NOT add capstone to sys.path — it would let patch() reimport a fresh module
# without our mocks.  We load via importlib directly.
sys.path.insert(0, str(_REPO / "week8-multiagent"))
sys.path.insert(0, str(_REPO / "week2-streaming"))
sys.path.insert(0, str(_REPO / "week6-memory"))
sys.path.insert(0, str(_REPO / "week7-rag"))

# Suppress Chroma telemetry before any imports that might pull in chromadb
import os
os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
os.environ.setdefault("CHROMA_TELEMETRY", "false")

# ── load module under test with all heavy deps mocked ─────────────────────────
# patch.dict restores the *entire* sys.modules dict on __exit__, so we must
# persist the loaded module in sys.modules AFTER the block.

import importlib
import importlib.util

with (
    patch.dict("sys.modules", {
        "modules.api_client": MagicMock(APIClient=MagicMock()),
        "document_store": MagicMock(RAGDocumentStore=MagicMock()),
        "hybrid_search": MagicMock(HybridSearcher=MagicMock()),
        "base_worker": MagicMock(
            BaseWorker=MagicMock(),
            WorkerDefinition=MagicMock(),
            WorkerResult=MagicMock(),
        ),
        "retrieval_worker": MagicMock(create_retrieval_worker=MagicMock()),
        "fact_check_worker": MagicMock(create_fact_check_worker=MagicMock()),
        "synthesis_worker": MagicMock(create_synthesis_worker=MagicMock()),
        "memory_store": MagicMock(MemoryStore=MagicMock()),
        "fact_store": MagicMock(FactStore=MagicMock()),
        "episode_store": MagicMock(EpisodeStore=MagicMock(), Episode=MagicMock()),
        "fact_extractor": MagicMock(FactExtractor=MagicMock()),
    })
):
    _spec = importlib.util.spec_from_file_location(
        "parallel_orchestrator",
        str(_REPO / "week8-multiagent" / "capstone" / "parallel_orchestrator.py"),
    )
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)

# Keep the module registered so patch("parallel_orchestrator.X") targets _mod.
sys.modules["parallel_orchestrator"] = _mod

# Replace the WorkerResult stub with a real dataclass so the exception-fallback
# path in _phase2_parallel_research produces objects with real .status strings.
@dataclass
class _WorkerResult:
    status: str
    result: object
    confidence: str
    sources: list
    steps_taken: int
    tokens_used: int
    worker_name: str

_mod.WorkerResult = _WorkerResult

ParallelResearchOrchestrator = _mod.ParallelResearchOrchestrator
ResearchAngle = _mod.ResearchAngle
ResearchReport = _mod.ResearchReport


# ── helpers ────────────────────────────────────────────────────────────────────

def _usage(inp: int = 10, out: int = 20) -> dict:
    return {"input_tokens": inp, "output_tokens": out}


def _make_worker_result(
    status: str = "success",
    result=None,
    confidence: str = "high",
    sources: list | None = None,
    steps_taken: int = 2,
    tokens_used: int = 100,
    worker_name: str = "retrieval",
) -> MagicMock:
    """Return a duck-typed WorkerResult mock."""
    r = MagicMock()
    r.status = status
    r.result = result if result is not None else {"findings": "some data"}
    r.confidence = confidence
    r.sources = sources if sources is not None else ["doc_a.pdf"]
    r.steps_taken = steps_taken
    r.tokens_used = tokens_used
    r.worker_name = worker_name
    return r


def _make_orchestrator(
    *,
    memory_store=None,
    fact_store=None,
    episode_store=None,
) -> tuple[ParallelResearchOrchestrator, MagicMock]:
    """
    Build a ParallelResearchOrchestrator with all collaborators mocked.

    Returns (orchestrator, mock_api) so tests can set return values on the API.
    """
    mock_doc_store = MagicMock()
    mock_api = MagicMock()

    with (
        patch("parallel_orchestrator.HybridSearcher", return_value=MagicMock()),
        patch("parallel_orchestrator.APIClient", return_value=mock_api),
        patch("parallel_orchestrator.create_retrieval_worker", return_value=MagicMock()),
        patch("parallel_orchestrator.create_fact_check_worker", return_value=MagicMock()),
        patch("parallel_orchestrator.create_synthesis_worker", return_value=MagicMock()),
        patch("parallel_orchestrator.FactExtractor", return_value=MagicMock()),
    ):
        orch = ParallelResearchOrchestrator(
            document_store=mock_doc_store,
            memory_store=memory_store,
            fact_store=fact_store,
            episode_store=episode_store,
        )
    # Overwrite the api instance so callers can configure it after construction
    orch._api = mock_api
    return orch, mock_api


# ══════════════════════════════════════════════════════════════════════════════
# Phase 1 — Decompose
# ══════════════════════════════════════════════════════════════════════════════

class TestPhase1Decompose:

    def test_returns_list_of_research_angles(self):
        orch, mock_api = _make_orchestrator()
        angles_json = json.dumps([
            {"angle": "Overview", "query": "what is topic X", "priority": "high"},
            {"angle": "Components", "query": "components of X", "priority": "medium"},
        ])
        mock_api.complete.return_value = (angles_json, _usage())

        result = orch._phase1_decompose("topic X")

        assert isinstance(result, list)
        assert len(result) == 2
        assert all(isinstance(a, ResearchAngle) for a in result)
        assert result[0].angle == "Overview"
        assert result[0].query == "what is topic X"
        assert result[0].priority == "high"
        assert result[1].angle == "Components"

    def test_falls_back_to_single_angle_on_json_failure(self):
        orch, mock_api = _make_orchestrator()
        mock_api.complete.return_value = ("NOT VALID JSON {{{{", _usage())

        result = orch._phase1_decompose("my topic")

        assert len(result) == 1
        assert result[0].angle == "my topic"
        assert result[0].query == "my topic"
        assert result[0].priority == "high"

    def test_falls_back_to_single_angle_on_api_exception(self):
        orch, mock_api = _make_orchestrator()
        mock_api.complete.side_effect = RuntimeError("API down")

        result = orch._phase1_decompose("some topic")

        assert len(result) == 1
        assert result[0].angle == "some topic"

    def test_falls_back_when_parsed_value_is_not_list(self):
        orch, mock_api = _make_orchestrator()
        mock_api.complete.return_value = ('{"angle": "only one"}', _usage())

        result = orch._phase1_decompose("topic")

        assert len(result) == 1
        assert result[0].angle == "topic"

    def test_strips_markdown_fences_before_parsing(self):
        orch, mock_api = _make_orchestrator()
        wrapped = '```json\n[{"angle":"A","query":"q","priority":"high"}]\n```'
        mock_api.complete.return_value = (wrapped, _usage())

        result = orch._phase1_decompose("topic")

        assert len(result) == 1
        assert result[0].angle == "A"

    def test_normalises_invalid_priority_to_medium(self):
        orch, mock_api = _make_orchestrator()
        angles_json = json.dumps([
            {"angle": "A", "query": "q", "priority": "CRITICAL"},
        ])
        mock_api.complete.return_value = (angles_json, _usage())

        result = orch._phase1_decompose("topic")

        assert result[0].priority == "medium"

    def test_skips_items_without_angle_field(self):
        orch, mock_api = _make_orchestrator()
        angles_json = json.dumps([
            {"angle": "Good angle", "query": "q", "priority": "high"},
            {"query": "no angle key here"},
        ])
        mock_api.complete.return_value = (angles_json, _usage())

        result = orch._phase1_decompose("topic")

        assert len(result) == 1
        assert result[0].angle == "Good angle"


# ══════════════════════════════════════════════════════════════════════════════
# Phase 2 — Parallel research
# ══════════════════════════════════════════════════════════════════════════════

class TestPhase2ParallelResearch:

    def _make_angles(self, names: list[str]) -> list[ResearchAngle]:
        return [ResearchAngle(angle=n, query=n, priority="high") for n in names]

    def test_submits_all_angles_to_executor(self):
        orch, _ = _make_orchestrator()
        angles = self._make_angles(["Angle A", "Angle B", "Angle C"])

        mock_worker = MagicMock()
        mock_worker.run_with_retry.return_value = _make_worker_result()

        with patch("parallel_orchestrator.BaseWorker", return_value=mock_worker):
            results = orch._phase2_parallel_research(angles)

        # One BaseWorker.run_with_retry call per angle
        assert mock_worker.run_with_retry.call_count == 3

    def test_returns_results_for_all_angles(self):
        orch, _ = _make_orchestrator()
        angles = self._make_angles(["Angle A", "Angle B"])

        mock_worker = MagicMock()
        mock_worker.run_with_retry.return_value = _make_worker_result()

        with patch("parallel_orchestrator.BaseWorker", return_value=mock_worker):
            results = orch._phase2_parallel_research(angles)

        assert set(results.keys()) == {"Angle A", "Angle B"}
        for v in results.values():
            assert v.status == "success"

    def test_handles_worker_exception_per_angle(self):
        orch, _ = _make_orchestrator()
        angles = self._make_angles(["Good Angle", "Bad Angle"])

        call_count = [0]
        def side_effect(task: str):
            call_count[0] += 1
            if "Bad Angle" in task:
                raise RuntimeError("worker exploded")
            return _make_worker_result()

        mock_worker = MagicMock()
        mock_worker.run_with_retry.side_effect = side_effect

        with patch("parallel_orchestrator.BaseWorker", return_value=mock_worker):
            results = orch._phase2_parallel_research(angles)

        # Both keys present
        assert "Good Angle" in results
        assert "Bad Angle" in results
        # Good angle succeeded; bad angle recorded as failure
        assert results["Good Angle"].status == "success"
        assert results["Bad Angle"].status == "failure"

    def test_result_keys_match_angle_names(self):
        orch, _ = _make_orchestrator()
        angles = self._make_angles(["X", "Y"])

        mock_worker = MagicMock()
        mock_worker.run_with_retry.return_value = _make_worker_result()

        with patch("parallel_orchestrator.BaseWorker", return_value=mock_worker):
            results = orch._phase2_parallel_research(angles)

        assert sorted(results.keys()) == ["X", "Y"]


# ══════════════════════════════════════════════════════════════════════════════
# Phase 3 — Fact-check
# ══════════════════════════════════════════════════════════════════════════════

class TestPhase3FactCheck:

    def _research_results(self, angle_names: list[str]) -> dict:
        return {
            name: _make_worker_result(
                status="success",
                result="Some findings about " + name,
                sources=["doc.pdf"],
            )
            for name in angle_names
        }

    def test_calls_fact_check_worker_for_each_claim(self):
        orch, mock_api = _make_orchestrator()

        claims = ["Claim 1", "Claim 2"]
        claims_json = json.dumps(claims)
        mock_api.complete.return_value = (claims_json, _usage())

        mock_worker = MagicMock()
        mock_worker.run_with_retry.return_value = _make_worker_result(
            status="success",
            result={"claim": "Claim 1", "verdict": "VERIFIED", "evidence": "proof"},
        )

        research = self._research_results(["Overview"])

        with (
            patch("parallel_orchestrator.APIClient", return_value=mock_api),
            patch("parallel_orchestrator.BaseWorker", return_value=mock_worker),
        ):
            orch._api = mock_api
            fact_results = orch._phase3_fact_check(research)

        # One call per claim
        assert mock_worker.run_with_retry.call_count == len(claims)

    def test_returns_empty_list_when_no_successful_research(self):
        orch, mock_api = _make_orchestrator()

        failed_results = {
            "Angle A": _make_worker_result(status="failure", result="err"),
        }

        fact_results = orch._phase3_fact_check(failed_results)

        assert fact_results == []

    def test_returns_empty_list_when_claim_extraction_fails(self):
        orch, mock_api = _make_orchestrator()
        mock_api.complete.side_effect = RuntimeError("haiku down")

        research = self._research_results(["Overview"])

        with patch("parallel_orchestrator.APIClient", return_value=mock_api):
            orch._api = mock_api
            fact_results = orch._phase3_fact_check(research)

        assert fact_results == []

    def test_returns_unverified_when_worker_returns_non_dict_result(self):
        orch, mock_api = _make_orchestrator()

        claims_json = json.dumps(["Claim X"])
        mock_api.complete.return_value = (claims_json, _usage())

        mock_worker = MagicMock()
        # Worker returns success but result is a plain string, not dict
        mock_worker.run_with_retry.return_value = _make_worker_result(
            status="success",
            result="plain string",
        )

        research = self._research_results(["Overview"])

        with (
            patch("parallel_orchestrator.APIClient", return_value=mock_api),
            patch("parallel_orchestrator.BaseWorker", return_value=mock_worker),
        ):
            orch._api = mock_api
            fact_results = orch._phase3_fact_check(research)

        # Falls back to UNVERIFIED when result is not a dict
        assert any(f["verdict"] == "UNVERIFIED" for f in fact_results)


# ══════════════════════════════════════════════════════════════════════════════
# Phase 4 — Synthesize
# ══════════════════════════════════════════════════════════════════════════════

class TestPhase4Synthesize:

    def test_calls_synthesis_worker_with_combined_context(self):
        orch, _ = _make_orchestrator()

        mock_worker = MagicMock()
        mock_worker.run_with_retry.return_value = _make_worker_result(
            status="success",
            result={"report": "Final report text"},
        )

        research_results = {
            "Overview": _make_worker_result(result={"findings": "data"}, sources=["a.pdf"]),
            "Components": _make_worker_result(result={"findings": "more data"}, sources=["b.pdf"]),
        }
        fact_results = [
            {"claim": "fact A", "verdict": "VERIFIED", "evidence": "evidence A"},
        ]

        with patch("parallel_orchestrator.BaseWorker", return_value=mock_worker):
            report_text = orch._phase4_synthesize("test topic", research_results, fact_results)

        mock_worker.run_with_retry.assert_called_once()
        task_arg: str = mock_worker.run_with_retry.call_args[0][0]
        assert "test topic" in task_arg
        assert "fact A" in task_arg

    def test_returns_report_text_from_worker_result_dict(self):
        orch, _ = _make_orchestrator()

        expected = "This is the synthesis."
        mock_worker = MagicMock()
        mock_worker.run_with_retry.return_value = _make_worker_result(
            status="success",
            result={"report": expected},
        )

        with patch("parallel_orchestrator.BaseWorker", return_value=mock_worker):
            text = orch._phase4_synthesize("topic", {}, [])

        assert text == expected

    def test_falls_back_to_str_when_result_is_not_dict(self):
        orch, _ = _make_orchestrator()

        mock_worker = MagicMock()
        mock_worker.run_with_retry.return_value = _make_worker_result(
            status="success",
            result="plain string result",
        )

        with patch("parallel_orchestrator.BaseWorker", return_value=mock_worker):
            text = orch._phase4_synthesize("topic", {}, [])

        assert "plain string result" in text


# ══════════════════════════════════════════════════════════════════════════════
# Phase 5 — Save to memory
# ══════════════════════════════════════════════════════════════════════════════

class TestPhase5SaveToMemory:

    def _minimal_report(self, topic: str = "T") -> ResearchReport:
        return ResearchReport(
            topic=topic,
            angles_investigated=["A"],
            key_findings=["finding"],
            verified_claims=[{"claim": "c", "verdict": "VERIFIED", "evidence": "e"}],
            unverified_claims=["u"],
            report_text="Report body",
            sources=["doc.pdf"],
            total_tokens=100,
            facts_saved=0,
            research_time_seconds=1.0,
        )

    def test_skips_when_memory_store_is_none(self):
        orch, _ = _make_orchestrator(memory_store=None, fact_store=None)
        report = self._minimal_report()

        facts_saved = orch._phase5_save_to_memory("topic", report)

        assert facts_saved == 0

    def test_saves_to_memory_store(self):
        mock_memory = MagicMock()
        orch, _ = _make_orchestrator(memory_store=mock_memory, fact_store=None)
        report = self._minimal_report()

        orch._phase5_save_to_memory("topic", report)

        mock_memory.save.assert_called_once()
        save_args = mock_memory.save.call_args
        assert "topic" in save_args[0][0]

    def test_saves_to_fact_store_and_returns_count(self):
        mock_memory = MagicMock()
        mock_fact_store = MagicMock()
        mock_extractor = MagicMock()
        # Simulate extraction returning 3 facts
        mock_extractor.extract_and_save.return_value = [MagicMock(), MagicMock(), MagicMock()]

        orch, _ = _make_orchestrator(memory_store=mock_memory, fact_store=mock_fact_store)
        orch._fact_extractor = mock_extractor
        orch._fact_store = mock_fact_store

        report = self._minimal_report()
        facts_saved = orch._phase5_save_to_memory("topic", report)

        mock_extractor.extract_and_save.assert_called_once()
        assert facts_saved == 3

    def test_saves_episode_when_episode_store_provided(self):
        mock_memory = MagicMock()
        mock_episode_store = MagicMock()

        orch, _ = _make_orchestrator(
            memory_store=mock_memory,
            fact_store=None,
            episode_store=mock_episode_store,
        )
        orch._episode_store = mock_episode_store

        report = self._minimal_report()
        orch._phase5_save_to_memory("topic", report)

        mock_episode_store.save_episode.assert_called_once()

    def test_memory_store_exception_does_not_propagate(self):
        mock_memory = MagicMock()
        mock_memory.save.side_effect = RuntimeError("memory write failed")
        orch, _ = _make_orchestrator(memory_store=mock_memory, fact_store=None)

        report = self._minimal_report()
        # Should not raise
        facts_saved = orch._phase5_save_to_memory("topic", report)
        assert facts_saved == 0


# ══════════════════════════════════════════════════════════════════════════════
# research() — public integration
# ══════════════════════════════════════════════════════════════════════════════

class TestResearch:

    def _setup_full_pipeline(self, orch: ParallelResearchOrchestrator, mock_api: MagicMock):
        """Configure all phase mocks so research() completes end-to-end."""
        angles = [
            ResearchAngle(angle="Overview", query="what is X", priority="high"),
        ]
        worker_result = _make_worker_result(
            status="success",
            result={"findings": "lots of info"},
            sources=["source.pdf"],
        )
        synthesis_result = _make_worker_result(
            status="success",
            result={"report": "Final report"},
        )
        claims_json = json.dumps(["claim 1"])
        fact_result = _make_worker_result(
            status="success",
            result={"claim": "claim 1", "verdict": "VERIFIED", "evidence": "ev"},
        )

        orch._phase1_decompose = MagicMock(return_value=angles)
        orch._phase2_parallel_research = MagicMock(return_value={"Overview": worker_result})
        orch._phase3_fact_check = MagicMock(return_value=[
            {"claim": "claim 1", "verdict": "VERIFIED", "evidence": "ev"},
        ])
        orch._phase4_synthesize = MagicMock(return_value="Final report")
        orch._phase5_save_to_memory = MagicMock(return_value=5)

    def test_returns_research_report_with_all_fields_populated(self):
        orch, mock_api = _make_orchestrator()
        self._setup_full_pipeline(orch, mock_api)

        report = orch.research("test topic", verbose=False)

        assert isinstance(report, ResearchReport)
        assert report.topic == "test topic"
        assert report.report_text == "Final report"
        assert report.angles_investigated == ["Overview"]
        assert len(report.verified_claims) == 1
        assert report.verified_claims[0]["verdict"] == "VERIFIED"

    def test_measures_research_time_seconds(self):
        orch, mock_api = _make_orchestrator()

        def slow_phase2(angles):
            time.sleep(0.05)
            return {
                "Overview": _make_worker_result(
                    status="success",
                    result={"findings": "data"},
                    sources=["s.pdf"],
                )
            }

        orch._phase1_decompose = MagicMock(return_value=[
            ResearchAngle(angle="Overview", query="q", priority="high")
        ])
        orch._phase2_parallel_research = slow_phase2
        orch._phase3_fact_check = MagicMock(return_value=[])
        orch._phase4_synthesize = MagicMock(return_value="report")
        orch._phase5_save_to_memory = MagicMock(return_value=0)

        report = orch.research("timing test", verbose=False)

        assert report.research_time_seconds >= 0.05

    def test_sets_facts_saved_from_phase5_return_value(self):
        orch, mock_api = _make_orchestrator()
        self._setup_full_pipeline(orch, mock_api)
        orch._phase5_save_to_memory = MagicMock(return_value=7)

        report = orch.research("topic", verbose=False)

        assert report.facts_saved == 7

    def test_calls_all_four_phases(self):
        orch, mock_api = _make_orchestrator()
        self._setup_full_pipeline(orch, mock_api)

        orch.research("topic", verbose=False)

        orch._phase1_decompose.assert_called_once_with("topic")
        orch._phase2_parallel_research.assert_called_once()
        orch._phase3_fact_check.assert_called_once()
        orch._phase4_synthesize.assert_called_once()
        orch._phase5_save_to_memory.assert_called_once()

    def test_sources_deduplicated_across_angles(self):
        orch, mock_api = _make_orchestrator()

        angles = [
            ResearchAngle(angle="A", query="q", priority="high"),
            ResearchAngle(angle="B", query="q", priority="high"),
        ]
        orch._phase1_decompose = MagicMock(return_value=angles)
        orch._phase2_parallel_research = MagicMock(return_value={
            "A": _make_worker_result(sources=["doc.pdf", "other.pdf"]),
            "B": _make_worker_result(sources=["doc.pdf"]),  # duplicate
        })
        orch._phase3_fact_check = MagicMock(return_value=[])
        orch._phase4_synthesize = MagicMock(return_value="report")
        orch._phase5_save_to_memory = MagicMock(return_value=0)

        report = orch.research("topic", verbose=False)

        # "doc.pdf" appears in both angles — should appear only once in sources
        assert report.sources.count("doc.pdf") == 1

    def test_unverified_claims_collected_from_non_verified_fact_results(self):
        orch, mock_api = _make_orchestrator()
        self._setup_full_pipeline(orch, mock_api)
        orch._phase3_fact_check = MagicMock(return_value=[
            {"claim": "good claim", "verdict": "VERIFIED", "evidence": "ev"},
            {"claim": "bad claim", "verdict": "UNVERIFIED", "evidence": ""},
            {"claim": "wrong claim", "verdict": "CONTRADICTED", "evidence": "x"},
        ])

        report = orch.research("topic", verbose=False)

        assert len(report.verified_claims) == 1
        assert "bad claim" in report.unverified_claims
        assert "wrong claim" in report.unverified_claims
