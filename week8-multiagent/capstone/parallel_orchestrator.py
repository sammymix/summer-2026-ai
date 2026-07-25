"""
week8-multiagent/capstone/parallel_orchestrator.py

ParallelResearchOrchestrator: four-phase parallel research pipeline.

Phase 1 — Decompose:   single Sonnet call → list[ResearchAngle]
Phase 2 — Research:    RetrievalWorker × N angles in parallel
Phase 3 — Fact-check:  FactCheckWorker × top claims in parallel
Phase 4 — Synthesize:  SynthesisWorker × all findings
Phase 5 — Memory:      FactExtractor → FactStore + MemoryStore + EpisodeStore
"""

import json
import logging
import os
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

# ── path setup ────────────────────────────────────────────────────────────────
_REPO_ROOT = Path(__file__).parent.parent.parent.resolve()
_WEEK8_DIR = Path(__file__).parent.parent.resolve()
_WEEK7_DIR = _REPO_ROOT / "week7-rag"
_WEEK6_DIR = _REPO_ROOT / "week6-memory"
_WEEK2_DIR = _REPO_ROOT / "week2-streaming"

for _p in [str(_WEEK8_DIR), str(_WEEK7_DIR), str(_WEEK6_DIR), str(_WEEK2_DIR)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Suppress Chroma telemetry before importing chromadb (via memory stores)
os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
os.environ.setdefault("CHROMA_TELEMETRY", "false")

from modules.api_client import APIClient  # noqa: E402

from document_store import RAGDocumentStore  # noqa: E402
from hybrid_search import HybridSearcher    # noqa: E402

from base_worker import BaseWorker, WorkerDefinition, WorkerResult  # noqa: E402
from retrieval_worker import create_retrieval_worker                 # noqa: E402
from fact_check_worker import create_fact_check_worker               # noqa: E402
from synthesis_worker import create_synthesis_worker                 # noqa: E402

from memory_store import MemoryStore    # noqa: E402
from fact_store import FactStore        # noqa: E402
from episode_store import Episode, EpisodeStore  # noqa: E402
from fact_extractor import FactExtractor         # noqa: E402

logger = logging.getLogger(__name__)

_HAIKU_MODEL = "claude-haiku-4-5-20251001"


# ── dataclasses ───────────────────────────────────────────────────────────────

@dataclass
class ResearchAngle:
    """One independently-researchable aspect of a broader topic."""
    angle: str
    query: str
    priority: str   # 'high' | 'medium' | 'low'


@dataclass
class ResearchReport:
    """Structured output of a full parallel research run."""
    topic: str
    angles_investigated: list[str]
    key_findings: list[str]
    verified_claims: list[dict]    # {"claim": str, "verdict": str, "evidence": str}
    unverified_claims: list[str]
    report_text: str
    sources: list[str]
    total_tokens: int
    facts_saved: int
    research_time_seconds: float


# ── orchestrator ──────────────────────────────────────────────────────────────

class ParallelResearchOrchestrator:
    """
    Four-phase parallel research pipeline backed by multi-agent workers.

    Decompose → parallel retrieve → parallel fact-check → synthesize → save.
    """

    def __init__(
        self,
        document_store: RAGDocumentStore,
        memory_store: MemoryStore | None = None,
        fact_store: FactStore | None = None,
        episode_store: EpisodeStore | None = None,
        model: str = "claude-sonnet-4-5",
    ) -> None:
        self._document_store = document_store
        self._hybrid_searcher = HybridSearcher(document_store)
        self._model = model
        self._api = APIClient(model=model)

        # Workers — share the same document_store reference
        self._retrieval_def: WorkerDefinition = create_retrieval_worker(document_store)
        self._fact_check_def: WorkerDefinition = create_fact_check_worker(document_store)
        self._synthesis_def: WorkerDefinition = create_synthesis_worker()

        # Memory components (all optional)
        self._memory_store = memory_store
        self._fact_store = fact_store
        self._episode_store = episode_store
        self._fact_extractor = FactExtractor(model=_HAIKU_MODEL) if fact_store else None

        self._last_report: ResearchReport | None = None

        logger.info(
            "ParallelResearchOrchestrator ready — model=%s memory=%s facts=%s episodes=%s",
            model,
            memory_store is not None,
            fact_store is not None,
            episode_store is not None,
        )

    # ── Phase 1 ───────────────────────────────────────────────────────────────

    def _phase1_decompose(self, topic: str) -> list[ResearchAngle]:
        """Single Sonnet call: decompose topic into 3-5 independent research angles."""
        prompt = (
            f"Decompose this research topic into 3-5 independent "
            f"research angles. Each angle should be a distinct "
            f"aspect of the topic that can be researched independently.\n\n"
            f"Topic: {topic}\n\n"
            f"Return ONLY raw JSON array. No code fences. Start with [.\n"
            f"[\n"
            f'  {{\n'
            f'    "angle": "Overview and core concepts",\n'
            f'    "query": "what is X and how does it work",\n'
            f'    "priority": "high"\n'
            f'  }},\n'
            f'  ...\n'
            f"]\n\n"
            f"Rules:\n"
            f"- 3-5 angles maximum\n"
            f"- Each angle must be researchable independently\n"
            f"- Queries should be specific enough to retrieve good chunks\n"
            f"- Cover different aspects: overview, components, tradeoffs, "
            f"use cases, limitations"
        )

        try:
            raw, usage = self._api.complete(
                system="You are a research planning assistant.",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1024,
                use_cache=False,
            )
            logger.debug(
                "_phase1_decompose() input=%d output=%d",
                usage.get("input_tokens", 0),
                usage.get("output_tokens", 0),
            )
        except Exception as exc:
            logger.warning("_phase1_decompose() API call failed: %s — using fallback", exc)
            return [ResearchAngle(angle=topic, query=topic, priority="high")]

        # Strip markdown fences if present
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.lstrip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:]
            cleaned = cleaned.rsplit("```", 1)[0].strip()

        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            logger.warning("_phase1_decompose() JSON parse failed — using fallback")
            return [ResearchAngle(angle=topic, query=topic, priority="high")]

        if not isinstance(parsed, list):
            return [ResearchAngle(angle=topic, query=topic, priority="high")]

        angles: list[ResearchAngle] = []
        for item in parsed:
            if not isinstance(item, dict):
                continue
            angle = item.get("angle", "")
            query = item.get("query", angle)
            priority = item.get("priority", "medium")
            if priority not in ("high", "medium", "low"):
                priority = "medium"
            if angle:
                angles.append(ResearchAngle(angle=angle, query=query, priority=priority))

        if not angles:
            angles = [ResearchAngle(angle=topic, query=topic, priority="high")]

        print(f"[PHASE 1] Decomposed into {len(angles)} research angles:")
        for a in angles:
            print(f"  • {a.angle}")

        return angles

    # ── Phase 2 ───────────────────────────────────────────────────────────────

    def _phase2_parallel_research(
        self, angles: list[ResearchAngle]
    ) -> dict[str, WorkerResult]:
        """Run RetrievalWorker for ALL angles simultaneously."""
        print(f"[PHASE 2] Researching {len(angles)} angles in parallel...")

        # Build per-angle task strings
        def _build_task(angle: ResearchAngle) -> str:
            return (
                f"Research this specific angle. Find the most relevant "
                f"information from the available documents.\n\n"
                f"Angle: {angle.angle}\n"
                f"Search query: {angle.query}\n"
                f"Priority: {angle.priority}\n\n"
                f"Return everything relevant you find, including specific "
                f"facts, numbers, and direct quotes from sources."
            )

        start = time.monotonic()

        # One fresh BaseWorker per thread (BaseWorker is not thread-safe for
        # shared _api state, so create one worker instance per future).
        future_to_angle: dict = {}
        with ThreadPoolExecutor(max_workers=len(angles)) as executor:
            for angle in angles:
                worker = BaseWorker(self._retrieval_def)
                future = executor.submit(worker.run_with_retry, _build_task(angle))
                future_to_angle[future] = angle

            results: dict[str, WorkerResult] = {}
            for future in as_completed(future_to_angle):
                angle = future_to_angle[future]
                try:
                    result: WorkerResult = future.result()
                except Exception as exc:
                    logger.exception(
                        "_phase2_parallel_research() angle '%s' raised: %s",
                        angle.angle,
                        exc,
                    )
                    result = WorkerResult(
                        status="failure",
                        result=str(exc),
                        confidence="low",
                        sources=[],
                        steps_taken=0,
                        tokens_used=0,
                        worker_name="retrieval",
                    )
                results[angle.angle] = result
                print(
                    f"[PHASE 2] ✓ '{angle.angle}' complete "
                    f"(status={result.status})"
                )

        elapsed = time.monotonic() - start
        # Sequential estimate: assume each angle takes its own share of
        # the wall time (a conservative lower bound for the sequential case).
        sequential_estimate = elapsed * len(angles)
        print(
            f"[PHASE 2] All angles complete in {elapsed:.1f}s "
            f"(sequential would take ~{sequential_estimate:.1f}s)"
        )
        return results

    # ── Phase 3 ───────────────────────────────────────────────────────────────

    def _phase3_fact_check(
        self, research_results: dict[str, WorkerResult]
    ) -> list[dict]:
        """Extract top factual claims from research and verify them in parallel."""
        # Combine research findings for claim extraction
        combined_findings = "\n\n".join(
            f"[{angle}]: {result.result}"
            for angle, result in research_results.items()
            if result.status == "success"
        )

        if not combined_findings.strip():
            logger.warning("_phase3_fact_check() no successful research results to check")
            return []

        # Use Haiku to identify claims worth checking
        extraction_prompt = (
            f"From these research findings, extract 3-5 specific "
            f"factual claims that should be verified.\n\n"
            f"Findings: {combined_findings[:2000]}\n\n"
            f"Return ONLY raw JSON array. No code fences. Start with [.\n"
            f'["specific claim 1", "specific claim 2", ...]\n\n'
            f"Only include specific, verifiable facts (numbers, names, "
            f"technical specifications). Not general statements."
        )

        claims: list[str] = []
        try:
            haiku_api = APIClient(model=_HAIKU_MODEL)
            raw, _ = haiku_api.complete(
                system="You are a fact extraction assistant.",
                messages=[{"role": "user", "content": extraction_prompt}],
                max_tokens=512,
                use_cache=False,
            )
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.lstrip("`")
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
                cleaned = cleaned.rsplit("```", 1)[0].strip()
            parsed = json.loads(cleaned)
            if isinstance(parsed, list):
                claims = [str(c) for c in parsed if c]
        except Exception as exc:
            logger.warning("_phase3_fact_check() claim extraction failed: %s", exc)
            return []

        if not claims:
            return []

        print(f"[PHASE 3] Fact-checking {len(claims)} claims in parallel...")

        # Run FactCheckWorker on each claim in parallel
        def _check_claim(claim: str) -> dict:
            worker = BaseWorker(self._fact_check_def)
            result = worker.run_with_retry(f"Verify this claim: {claim}")
            if result.status == "success" and isinstance(result.result, dict):
                return {
                    "claim": result.result.get("claim", claim),
                    "verdict": result.result.get("verdict", "UNVERIFIED"),
                    "evidence": result.result.get("evidence", ""),
                }
            return {"claim": claim, "verdict": "UNVERIFIED", "evidence": ""}

        fact_results: list[dict] = []
        with ThreadPoolExecutor(max_workers=len(claims)) as executor:
            future_to_claim = {
                executor.submit(_check_claim, claim): claim for claim in claims
            }
            for future in as_completed(future_to_claim):
                claim = future_to_claim[future]
                try:
                    fact_result = future.result()
                except Exception as exc:
                    logger.exception(
                        "_phase3_fact_check() claim '%s' raised: %s", claim, exc
                    )
                    fact_result = {
                        "claim": claim,
                        "verdict": "UNVERIFIED",
                        "evidence": "",
                    }
                fact_results.append(fact_result)
                print(
                    f"[PHASE 3] ✓ '{claim[:60]}' → {fact_result['verdict']}"
                )

        return fact_results

    # ── Phase 4 ───────────────────────────────────────────────────────────────

    def _phase4_synthesize(
        self,
        topic: str,
        research_results: dict[str, WorkerResult],
        fact_check_results: list[dict],
    ) -> str:
        """Run SynthesisWorker with all Phase 2+3 results to produce a report."""
        # Build research findings section
        findings_lines: list[str] = []
        for angle_name, result in research_results.items():
            findings_text = (
                str(result.result)[:500]
                if result.status == "success"
                else f"[{result.status.upper()}] {str(result.result)[:200]}"
            )
            findings_lines.append(f"### {angle_name}\n{findings_text}")
        findings_section = "\n\n".join(findings_lines)

        # Build fact-check sections
        verified_claims = [
            f for f in fact_check_results if f.get("verdict") == "VERIFIED"
        ]
        unverified_claims = [
            f for f in fact_check_results if f.get("verdict") != "VERIFIED"
        ]

        verified_lines = "\n".join(
            f"- {f['claim']} (Evidence: {f.get('evidence', 'N/A')[:100]})"
            for f in verified_claims
        )
        unverified_lines = "\n".join(
            f"- {f['claim']} ({f.get('verdict', 'UNVERIFIED')})"
            for f in unverified_claims
        )

        synthesis_task = (
            f"Synthesize a comprehensive research report on: {topic}\n\n"
            f"RESEARCH FINDINGS BY ANGLE:\n{findings_section}\n\n"
            f"VERIFIED FACTS:\n{verified_lines or '(none)'}\n\n"
            f"UNVERIFIED/CONTRADICTED:\n{unverified_lines or '(none)'}\n\n"
            f"REPORT FORMAT:\n"
            f"# {topic}\n\n"
            f"## Executive Summary\n"
            f"(2-3 sentences)\n\n"
            f"## Key Findings\n"
            f"(one bullet per research angle)\n\n"
            f"## Verified Facts\n"
            f"(facts with VERIFIED verdict)\n\n"
            f"## Limitations and Gaps\n"
            f"(what couldn't be found or was unverified)\n\n"
            f"## Sources\n"
            f"(list all document sources used)"
        )

        worker = BaseWorker(self._synthesis_def)
        result = worker.run_with_retry(synthesis_task)

        if result.status == "success" and isinstance(result.result, dict):
            return result.result.get("report", str(result.result))
        return str(result.result)

    # ── Phase 5 ───────────────────────────────────────────────────────────────

    def _phase5_save_to_memory(
        self, topic: str, report: ResearchReport
    ) -> int:
        """Save report to MemoryStore, extract facts to FactStore, save episode."""
        if self._memory_store is None and self._fact_store is None:
            return 0

        facts_saved = 0

        # Save report summary to MemoryStore
        if self._memory_store is not None:
            try:
                self._memory_store.save(
                    f"Research on '{topic}': {report.report_text[:500]}",
                    metadata={"type": "research_report", "topic": topic},
                )
            except Exception as exc:
                logger.warning("_phase5_save_to_memory() MemoryStore.save failed: %s", exc)

        # Extract and save facts from the report
        if self._fact_store is not None and self._fact_extractor is not None:
            try:
                facts = self._fact_extractor.extract_and_save(
                    report.report_text,
                    self._fact_store,
                    source=f"research_{topic[:30]}",
                )
                facts_saved = len(facts)
            except Exception as exc:
                logger.warning(
                    "_phase5_save_to_memory() fact extraction failed: %s", exc
                )

        # Save episode to EpisodeStore
        if self._episode_store is not None:
            try:
                episode = Episode(
                    episode_id=str(uuid.uuid4()),
                    goal=f"Research: {topic}",
                    timestamp=datetime.now(tz=timezone.utc).isoformat(),
                    steps_taken=len(report.angles_investigated),
                    tools_used=["retrieval", "fact_checker", "synthesizer"],
                    outcome=report.report_text[:500],
                    success=bool(report.report_text),
                    key_facts=[
                        f"{f['claim']} ({f['verdict']})"
                        for f in report.verified_claims
                    ],
                    duration_seconds=report.research_time_seconds,
                    total_tokens=report.total_tokens,
                )
                self._episode_store.save_episode(episode)
            except Exception as exc:
                logger.warning(
                    "_phase5_save_to_memory() EpisodeStore.save_episode failed: %s", exc
                )

        print(f"[MEMORY] Saved {facts_saved} facts from research")
        return facts_saved

    # ── Public API ────────────────────────────────────────────────────────────

    def research(self, topic: str, verbose: bool = True) -> ResearchReport:
        """
        Run the full four-phase parallel research pipeline.

        Args:
            topic:   The research topic or question.
            verbose: If True, print progress to stdout (default True).

        Returns:
            ResearchReport with all findings, verified claims, and report text.
        """
        start = time.time()
        total_tokens = 0

        # Phase 1 — Decompose
        angles = self._phase1_decompose(topic)

        # Phase 2 — Parallel retrieval
        research_results = self._phase2_parallel_research(angles)

        # Phase 3 — Parallel fact-checking
        fact_results = self._phase3_fact_check(research_results)

        # Phase 4 — Synthesis
        report_text = self._phase4_synthesize(topic, research_results, fact_results)

        # Collate report fields
        verified = [f for f in fact_results if f.get("verdict") == "VERIFIED"]
        unverified = [
            f["claim"]
            for f in fact_results
            if f.get("verdict") != "VERIFIED"
        ]

        sources = list(
            {
                s
                for r in research_results.values()
                for s in (r.sources or [])
            }
        )

        key_findings: list[str] = []
        for r in research_results.values():
            if r.status == "success":
                result_val = r.result
                if isinstance(result_val, dict):
                    finding = result_val.get("result", str(result_val))
                else:
                    finding = str(result_val)
                key_findings.append(finding)

        report = ResearchReport(
            topic=topic,
            angles_investigated=[a.angle for a in angles],
            key_findings=key_findings,
            verified_claims=verified,
            unverified_claims=unverified,
            report_text=report_text,
            sources=sources,
            total_tokens=total_tokens,
            facts_saved=0,
            research_time_seconds=time.time() - start,
        )

        # Phase 5 — Memory integration
        report.facts_saved = self._phase5_save_to_memory(topic, report)

        self._last_report = report

        if verbose:
            print(
                f"\n[COMPLETE] Research finished in "
                f"{report.research_time_seconds:.1f}s"
            )
            print(f"  Angles:  {len(angles)}")
            print(f"  Sources: {len(sources)}")
            print(f"  Facts:   {report.facts_saved} saved to memory")

        return report
