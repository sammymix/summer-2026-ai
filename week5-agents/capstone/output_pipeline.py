"""
week5-agents/capstone/output_pipeline.py

Layer 3 of the Research Assistant capstone: OutputPipeline.

Transforms a list[StepResult] into a ResearchReport via three sequential
pipeline stages, each making one API call with JSON output and validation.

  Stage 1 — extract_findings  : Haiku  → one finding per step
  Stage 2 — assess_confidence : Haiku  → confidence level + limitations
  Stage 3 — write_report      : Sonnet → title + 2-3 sentence summary

Stages are deliberately separate API calls so each can be unit-tested and
so token costs per stage are visible.
"""

import importlib.util
import json
import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# ── shared path bootstrap ──────────────────────────────────────────────────────
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_W2_MODULES = _REPO_ROOT / "week2-streaming"
_CAPSTONE_DIR = Path(__file__).resolve().parent

for _p in (str(_W2_MODULES), str(_CAPSTONE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_API_CLIENT_PATH = _W2_MODULES / "modules" / "api_client.py"
if "week2_streaming.modules.api_client" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "week2_streaming.modules.api_client", _API_CLIENT_PATH
    )
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["week2_streaming.modules.api_client"] = _mod
    _spec.loader.exec_module(_mod)

APIClient = sys.modules["week2_streaming.modules.api_client"].APIClient

from executor import StepResult  # noqa: E402

logger = logging.getLogger(__name__)

_VALID_CONFIDENCE = {"high", "medium", "low"}


# ── data model ─────────────────────────────────────────────────────────────────

@dataclass
class ResearchReport:
    title: str
    summary: str
    findings: list[str]
    confidence: str        # 'high' | 'medium' | 'low'
    limitations: str
    total_tokens: int
    cost_usd: float


class PipelineError(Exception):
    """Raised when a pipeline stage produces output that fails validation."""


# ── system prompts ─────────────────────────────────────────────────────────────

_STAGE1_SYSTEM = """\
You are a research analyst. Extract one clear, self-contained finding from \
each step observation below.

Rules:
  - One finding per step — same count as the number of steps given.
  - Each finding is a single sentence stating the concrete result.
  - Do not invent information not present in the observations.
  - Return ONLY a JSON object with this exact structure:
    {"findings": ["finding for step 1", "finding for step 2", ...]}
  - No explanation, no markdown, no code fences — raw JSON only."""

_STAGE2_SYSTEM = """\
You are a research quality assessor. Given a list of research findings and \
whether each step succeeded, determine the overall confidence level and \
summarise what could not be answered.

Confidence levels:
  high   — all steps succeeded and findings are complete and consistent
  medium — most steps succeeded but some gaps or uncertainty remain
  low    — multiple steps failed or findings are contradictory/incomplete

Return ONLY a JSON object:
{"confidence": "high|medium|low", "limitations": "one sentence or empty string"}

No explanation, no markdown, no code fences — raw JSON only."""

_STAGE3_SYSTEM = """\
You are a research report writer. Given a research goal, its findings, and \
the confidence level, write a concise report title and a 2-3 sentence \
executive summary.

Rules:
  - Title: short, specific, descriptive (under 80 characters).
  - Summary: exactly 2-3 sentences that state what was done, what was found,
    and what the confidence level implies.
  - Return ONLY a JSON object:
    {"title": "...", "summary": "..."}
  - No explanation, no markdown, no code fences — raw JSON only."""


# ── pipeline ───────────────────────────────────────────────────────────────────

class OutputPipeline:
    """
    Layer 3: converts step results into a structured ResearchReport.

    Stage 1 (Haiku): extract one finding per step observation.
    Stage 2 (Haiku): assess overall confidence and note limitations.
    Stage 3 (Sonnet): write a title and 2-3 sentence summary.

    Args:
        sonnet_client: APIClient for Stage 3 (report writing).
        haiku_client:  APIClient for Stages 1-2 (extraction and scoring).
    """

    def __init__(self, sonnet_client: APIClient, haiku_client: APIClient) -> None:
        self._sonnet = sonnet_client
        self._haiku = haiku_client

    # ── public API ─────────────────────────────────────────────────────────────

    def run(self, goal: str, step_results: list[StepResult]) -> ResearchReport:
        """
        Run all three pipeline stages and assemble a ResearchReport.

        Args:
            goal:         The original research goal string.
            step_results: Ordered list of StepResult from Layer 2.

        Returns:
            ResearchReport with all fields populated.

        Raises:
            PipelineError: If any stage produces invalid output.
        """
        total_tokens = 0
        total_cost = 0.0

        print("\n=== OUTPUT PIPELINE ===")

        # ── Stage 1 ────────────────────────────────────────────────────────────
        print("Stage 1: extracting findings…")
        findings, s1_tokens, s1_cost = self._extract_findings(step_results)
        total_tokens += s1_tokens
        total_cost += s1_cost
        logger.info(
            "stage1 tokens=%d cost=$%.6f findings=%d",
            s1_tokens, s1_cost, len(findings),
        )

        # ── Stage 2 ────────────────────────────────────────────────────────────
        print("Stage 2: assessing confidence…")
        confidence, limitations, s2_tokens, s2_cost = self._assess_confidence(
            findings, step_results
        )
        total_tokens += s2_tokens
        total_cost += s2_cost
        logger.info(
            "stage2 tokens=%d cost=$%.6f confidence=%s",
            s2_tokens, s2_cost, confidence,
        )

        # ── Stage 3 ────────────────────────────────────────────────────────────
        print("Stage 3: writing report…")
        title, summary, s3_tokens, s3_cost = self._write_report(
            goal, findings, confidence, limitations
        )
        total_tokens += s3_tokens
        total_cost += s3_cost
        logger.info("stage3 tokens=%d cost=$%.6f", s3_tokens, s3_cost)

        print("======================")

        return ResearchReport(
            title=title,
            summary=summary,
            findings=findings,
            confidence=confidence,
            limitations=limitations,
            total_tokens=total_tokens,
            cost_usd=total_cost,
        )

    # ── stage 1 ────────────────────────────────────────────────────────────────

    def _extract_findings(
        self, step_results: list[StepResult]
    ) -> tuple[list[str], int, float]:
        """
        Stage 1: ask Haiku to distil one finding per step observation.

        Args:
            step_results: All step results from Layer 2.

        Returns:
            (findings, tokens_used, cost_usd)

        Raises:
            PipelineError: If findings list length does not match step count.
        """
        obs_block = "\n".join(
            f"Step {i + 1} ({sr.step.description}):\n  {sr.observation}"
            for i, sr in enumerate(step_results)
        )
        user_msg = f"Observations to extract findings from:\n\n{obs_block}"

        text, usage = self._haiku.complete(
            system=_STAGE1_SYSTEM,
            messages=[{"role": "user", "content": user_msg}],
            max_tokens=512,
            use_cache=False,
        )
        tokens = usage["input_tokens"] + usage["output_tokens"]
        cost = usage["estimated_cost_usd"]

        data = self._parse_json(text, stage="Stage 1")
        findings = data.get("findings")

        if not isinstance(findings, list):
            raise PipelineError(
                f"Stage 1: expected 'findings' to be a list, "
                f"got {type(findings).__name__}. Raw response:\n{text}"
            )
        if len(findings) != len(step_results):
            raise PipelineError(
                f"Stage 1: expected {len(step_results)} findings (one per step), "
                f"got {len(findings)}. Raw response:\n{text}"
            )

        findings = [str(f).strip() for f in findings]
        return findings, tokens, cost

    # ── stage 2 ────────────────────────────────────────────────────────────────

    def _assess_confidence(
        self,
        findings: list[str],
        step_results: list[StepResult],
    ) -> tuple[str, str, int, float]:
        """
        Stage 2: ask Haiku to assess overall confidence and note limitations.

        Args:
            findings:     Extracted findings from Stage 1.
            step_results: Step results used to surface sufficient flags.

        Returns:
            (confidence, limitations, tokens_used, cost_usd)

        Raises:
            PipelineError: If confidence is not one of 'high', 'medium', 'low'.
        """
        findings_block = "\n".join(
            f"  Step {i + 1} [{'OK' if sr.sufficient else 'FAILED'}]: {finding}"
            for i, (finding, sr) in enumerate(zip(findings, step_results))
        )
        user_msg = (
            f"Findings (with step success status):\n{findings_block}\n\n"
            f"Steps failed: {sum(1 for sr in step_results if not sr.sufficient)} "
            f"of {len(step_results)}"
        )

        text, usage = self._haiku.complete(
            system=_STAGE2_SYSTEM,
            messages=[{"role": "user", "content": user_msg}],
            max_tokens=256,
            use_cache=False,
        )
        tokens = usage["input_tokens"] + usage["output_tokens"]
        cost = usage["estimated_cost_usd"]

        data = self._parse_json(text, stage="Stage 2")
        confidence = str(data.get("confidence", "")).strip().lower()
        limitations = str(data.get("limitations", "")).strip()

        if confidence not in _VALID_CONFIDENCE:
            raise PipelineError(
                f"Stage 2: confidence must be one of {sorted(_VALID_CONFIDENCE)}, "
                f"got {confidence!r}. Raw response:\n{text}"
            )
        return confidence, limitations, tokens, cost

    # ── stage 3 ────────────────────────────────────────────────────────────────

    def _write_report(
        self,
        goal: str,
        findings: list[str],
        confidence: str,
        limitations: str,
    ) -> tuple[str, str, int, float]:
        """
        Stage 3: ask Sonnet to write a title and 2-3 sentence summary.

        Args:
            goal:         The original research goal.
            findings:     Distilled findings from Stage 1.
            confidence:   Assessed confidence level from Stage 2.
            limitations:  Limitations string from Stage 2.

        Returns:
            (title, summary, tokens_used, cost_usd)

        Raises:
            PipelineError: If title or summary are empty strings.
        """
        findings_block = "\n".join(f"  - {f}" for f in findings)
        user_msg = (
            f"Research goal: {goal}\n\n"
            f"Findings:\n{findings_block}\n\n"
            f"Confidence: {confidence}\n"
            f"Limitations: {limitations or 'none'}"
        )

        text, usage = self._sonnet.complete(
            system=_STAGE3_SYSTEM,
            messages=[{"role": "user", "content": user_msg}],
            max_tokens=512,
            use_cache=False,
        )
        tokens = usage["input_tokens"] + usage["output_tokens"]
        cost = usage["estimated_cost_usd"]

        data = self._parse_json(text, stage="Stage 3")
        title = str(data.get("title", "")).strip()
        summary = str(data.get("summary", "")).strip()

        if not title:
            raise PipelineError(
                f"Stage 3: 'title' is empty. Raw response:\n{text}"
            )
        if not summary:
            raise PipelineError(
                f"Stage 3: 'summary' is empty. Raw response:\n{text}"
            )
        return title, summary, tokens, cost

    # ── helpers ────────────────────────────────────────────────────────────────

    @staticmethod
    def _parse_json(text: str, stage: str) -> dict:
        """
        Extract and parse a JSON object from model output.

        Handles three common patterns:
          1. Raw JSON:             {"key": "value"}
          2. Fenced JSON:          ```json\\n{...}\\n```
          3. JSON embedded in prose: finds first { ... last }

        Args:
            text:  Raw text from the model.
            stage: Stage name used in error messages.

        Returns:
            Parsed dict.

        Raises:
            PipelineError: If no valid JSON object can be extracted.
        """
        # Strip ``` fences
        cleaned = re.sub(r"```(?:json)?\s*", "", text).strip()

        # Try 1: direct parse of the full cleaned string
        try:
            result = json.loads(cleaned)
            if isinstance(result, dict):
                return result
        except json.JSONDecodeError:
            pass

        # Try 2: extract substring from first { to last }
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                result = json.loads(cleaned[start : end + 1])
                if isinstance(result, dict):
                    return result
            except json.JSONDecodeError:
                pass

        raise PipelineError(
            f"{stage}: could not parse a JSON object from model output.\n"
            f"Raw response:\n{text}"
        )
