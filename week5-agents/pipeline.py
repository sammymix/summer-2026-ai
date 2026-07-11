"""
week5-agents/pipeline.py

Document analysis pipeline — three sequential stages:
  Stage 1 — extract_information: structured JSON extraction from raw text
  Stage 2 — assess_project:      health assessment JSON from extracted data
  Stage 3 — write_report:        executive summary prose from both prior outputs

Run from repo root:
    source venv/bin/activate
    python week5-agents/pipeline.py
"""

import json
import logging
import os
import sys
from pathlib import Path

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))

from modules.api_client import APIClient, APIError  # noqa: E402

logger = logging.getLogger(__name__)


# ── custom exception ──────────────────────────────────────────────────────────

class PipelineStageError(Exception):
    """Raised when a pipeline stage fails validation after all retries."""

    def __init__(self, stage: str, validation_error: str) -> None:
        super().__init__(f"Stage '{stage}' failed: {validation_error}")
        self.stage = stage
        self.validation_error = validation_error


# ── temperature-aware API client subclass ─────────────────────────────────────

class _TemperatureAPIClient(APIClient):
    """APIClient subclass that adds temperature control to complete()."""

    def complete_at(
        self,
        system: str,
        messages: list[dict],
        max_tokens: int = 1024,
        temperature: float = 1.0,
        use_cache: bool = True,
    ) -> tuple[str, dict]:
        """
        Non-streaming API call with explicit temperature control.

        Inherits retry logic, usage dict construction, and cache support
        from APIClient. temperature=0.0 produces deterministic output.

        Args:
            system: System prompt text.
            messages: Conversation history in Anthropic message format.
            max_tokens: Maximum tokens to generate.
            temperature: Sampling temperature (0.0 = fully deterministic).
            use_cache: If True, attaches cache_control to the system block.

        Returns:
            (response_text, usage_dict)
        """
        system_block = self._build_system_block(system, use_cache)

        def _call():
            return self._client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system_block,
                messages=messages,
                temperature=temperature,
            )

        response = self._retry_with_backoff(_call)
        text = response.content[0].text if response.content else ""
        usage_dict = self._build_usage_dict(response.usage)
        logger.info(
            "complete_at(temp=%.1f) OK — input=%d output=%d cost=$%.6f",
            temperature,
            usage_dict["input_tokens"],
            usage_dict["output_tokens"],
            usage_dict["estimated_cost_usd"],
        )
        return text, usage_dict


# ── pipeline ──────────────────────────────────────────────────────────────────

class DocumentPipeline:
    """
    Three-stage document analysis pipeline.

    Stage 1 extracts structured data from raw text (temperature=0).
    Stage 2 assesses project health from extracted data (temperature=0).
    Stage 3 writes an executive summary from both prior outputs (temperature=0.3).
    """

    def __init__(self, model: str = "claude-sonnet-4-5") -> None:
        self._client = _TemperatureAPIClient(model=model)
        self._stage_tokens: dict[str, int] = {}
        self._total_cost: float = 0.0

    # ── public stage methods ──────────────────────────────────────────────────

    def extract_information(self, file_content: str) -> dict:
        """
        Stage 1: extract structured fields from raw text.

        Args:
            file_content: Raw text content of the document.

        Returns:
            Dict with keys: project_name, status, timezone, notes, word_count.

        Raises:
            PipelineStageError: If validation fails after all retries.
        """
        prompt = (
            "Extract structured information from this text.\n"
            "Return JSON with these keys:\n"
            "- project_name: str\n"
            "- status: str\n"
            "- timezone: str or null\n"
            "- notes: list[str]\n"
            "- word_count: int (count yourself)\n"
            "Return ONLY valid JSON. No explanation.\n\n"
            f"Text:\n{file_content}"
        )

        _REQUIRED_KEYS = {"project_name", "status", "timezone", "notes", "word_count"}

        def validate(result: dict) -> None:
            missing = _REQUIRED_KEYS - result.keys()
            if missing:
                raise ValueError(f"Missing keys: {missing}")
            if not isinstance(result.get("notes"), list):
                raise ValueError("'notes' must be a list")

        return self.run_stage(
            stage_name="stage_1",
            prompt=prompt,
            validator=validate,
            max_retries=2,
            temperature=0.0,
            parse_json=True,
        )

    def assess_project(self, extracted: dict) -> dict:
        """
        Stage 2: assess project health from extracted data.

        Args:
            extracted: Output dict from Stage 1.

        Returns:
            Dict with keys: health, reasoning, action_items_count, has_timezone.

        Raises:
            PipelineStageError: If validation fails after all retries.
        """
        prompt = (
            "You are reviewing a project status update.\n"
            f"Project info: {json.dumps(extracted)}\n\n"
            "Assess the project and return JSON with:\n"
            "- health: 'on_track' | 'at_risk' | 'unknown'\n"
            "- reasoning: str (one sentence)\n"
            "- action_items_count: int (count items in notes)\n"
            "- has_timezone: bool\n"
            "Return ONLY valid JSON."
        )

        _VALID_HEALTH = {"on_track", "at_risk", "unknown"}

        def validate(result: dict) -> None:
            if result.get("health") not in _VALID_HEALTH:
                raise ValueError(
                    f"'health' must be one of {_VALID_HEALTH}, "
                    f"got {result.get('health')!r}"
                )

        return self.run_stage(
            stage_name="stage_2",
            prompt=prompt,
            validator=validate,
            max_retries=2,
            temperature=0.0,
            parse_json=True,
        )

    @staticmethod
    def route_based_on_assessment(assessment: dict) -> str:
        """
        Route to the appropriate Stage 3 variant based on assessment results.

        Args:
            assessment: Output dict from Stage 2.

        Returns:
            Route name: 'detailed_analysis', 'action_focused', or 'standard'.
        """
        if assessment.get("health") == "at_risk":
            return "detailed_analysis"
        elif assessment.get("action_items_count", 0) >= 3:
            return "action_focused"
        else:
            return "standard"

    def write_report(self, extracted: dict, assessment: dict, route: str = "standard") -> str:
        """
        Stage 3: write an executive summary from both prior outputs.

        Args:
            extracted: Output dict from Stage 1.
            assessment: Output dict from Stage 2.
            route: Which Stage 3 variant to use ('detailed_analysis',
                   'action_focused', or 'standard').

        Returns:
            Executive summary string (> 50 characters).

        Raises:
            PipelineStageError: If validation fails after all retries.
        """
        facts_block = f"Facts: {json.dumps(extracted)}\nAssessment: {json.dumps(assessment)}\n\n"

        if route == "detailed_analysis":
            prompt = (
                "This project is at risk. Write an urgent escalation summary "
                "(3-4 sentences) that clearly states the risks and what "
                "immediate action is needed. Start with 'URGENT:'.\n\n"
                + facts_block
            )
        elif route == "action_focused":
            prompt = (
                "This project has multiple action items. Write a summary "
                "(3-4 sentences) focused on what needs to be done next. "
                "Start each sentence with an action verb.\n\n"
                + facts_block
            )
        else:
            prompt = (
                "Write a brief executive summary (3-4 sentences) "
                "of this project status.\n\n"
                + facts_block
                + "Be direct and factual. No bullet points.\n"
                "Start with the project name."
            )

        def validate(result: str) -> None:
            if not isinstance(result, str) or not result.strip():
                raise ValueError("Report must be a non-empty string")
            if len(result.strip()) <= 50:
                raise ValueError(
                    f"Report too short ({len(result.strip())} chars, minimum 50)"
                )

        return self.run_stage(
            stage_name="stage_3",
            prompt=prompt,
            validator=validate,
            max_retries=2,
            temperature=0.3,
            parse_json=False,
        )

    # ── core execution engine ─────────────────────────────────────────────────

    def run_stage(
        self,
        stage_name: str,
        prompt: str,
        validator: callable,
        max_retries: int = 2,
        temperature: float = 1.0,
        parse_json: bool = False,
        system: str = "You are a helpful assistant.",
    ) -> any:
        """
        Execute a single pipeline stage with retry on validation failure.

        Makes the API call, optionally parses JSON, runs the validator.
        On validation failure, injects a correction prompt into the message
        history and retries up to max_retries times.

        Args:
            stage_name: Identifier used in logs and error messages.
            prompt: User-facing prompt text.
            validator: Callable(result) — raises ValueError on invalid result.
            max_retries: Number of correction-retry attempts after the first call.
            temperature: Sampling temperature for the API call.
            parse_json: If True, parse the response text as JSON before validating.
            system: System prompt text.

        Returns:
            Validated result — dict if parse_json=True, str otherwise.

        Raises:
            PipelineStageError: After max_retries validation failures.
            APIError: On unrecoverable API errors.
        """
        messages: list[dict] = [{"role": "user", "content": prompt}]
        last_error = "unknown validation error"

        for attempt in range(max_retries + 1):
            text, usage = self._client.complete_at(
                system=system,
                messages=messages,
                max_tokens=2048,
                temperature=temperature,
            )

            total = usage["input_tokens"] + usage["output_tokens"]
            self._stage_tokens[stage_name] = (
                self._stage_tokens.get(stage_name, 0) + total
            )
            self._total_cost += usage["estimated_cost_usd"]

            logger.info(
                "[%s] attempt %d — input=%d output=%d total=%d cost=$%.6f",
                stage_name, attempt,
                usage["input_tokens"], usage["output_tokens"],
                total, usage["estimated_cost_usd"],
            )
            print(
                f"[{stage_name}] attempt {attempt} — "
                f"input={usage['input_tokens']} output={usage['output_tokens']} "
                f"cost=${usage['estimated_cost_usd']:.6f}"
            )

            # Parse JSON if required
            if parse_json:
                try:
                    result = json.loads(text.strip())
                except json.JSONDecodeError as exc:
                    last_error = f"Invalid JSON: {exc}"
                    logger.warning(
                        "[%s] attempt %d — JSON parse error: %s",
                        stage_name, attempt, exc,
                    )
                    print(f"[{stage_name}] validation FAILED: {last_error}")
                    if attempt < max_retries:
                        messages.append({"role": "assistant", "content": text})
                        messages.append({
                            "role": "user",
                            "content": (
                                f"Your previous response failed validation: {last_error}. "
                                "Please try again. Return ONLY valid JSON."
                            ),
                        })
                    continue
            else:
                result = text

            # Run validator
            try:
                validator(result)
                logger.info("[%s] validation PASSED on attempt %d", stage_name, attempt)
                print(f"[{stage_name}] validation PASSED")
                return result
            except ValueError as exc:
                last_error = str(exc)
                logger.warning(
                    "[%s] attempt %d — validation error: %s",
                    stage_name, attempt, exc,
                )
                print(f"[{stage_name}] validation FAILED: {last_error}")
                if attempt < max_retries:
                    messages.append({"role": "assistant", "content": text})
                    messages.append({
                        "role": "user",
                        "content": (
                            f"Your previous response failed validation: {last_error}. "
                            "Please try again. Return ONLY valid JSON."
                        ),
                    })

        raise PipelineStageError(stage_name, last_error)

    # ── pipeline entry point ──────────────────────────────────────────────────

    def run(self, filepath: str) -> dict:
        """
        Run the full three-stage pipeline on a document file.

        Args:
            filepath: Path to the text file to analyse.

        Returns:
            Dict with keys:
                stage_1_extracted (dict),
                stage_2_assessment (dict),
                stage_3_report (str),
                total_tokens (int),
                tokens_by_stage (dict[str, int]),
                cost_usd (float).

        Raises:
            FileNotFoundError: If the file does not exist.
            PipelineStageError: If any stage fails after retries.
            APIError: On unrecoverable API errors.
        """
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {filepath}")

        file_content = path.read_text(encoding="utf-8")

        # Reset accumulators for this run
        self._stage_tokens = {}
        self._total_cost = 0.0

        print("\n=== DocumentPipeline run ===")
        print(f"File: {filepath}  ({len(file_content)} chars)\n")

        print("--- Stage 1: extract_information ---")
        extracted = self.extract_information(file_content)
        print(f"Extracted: {json.dumps(extracted, indent=2)}\n")

        print("--- Stage 2: assess_project ---")
        assessment = self.assess_project(extracted)
        print(f"Assessment: {json.dumps(assessment, indent=2)}\n")

        route = self.route_based_on_assessment(assessment)
        health = assessment.get("health", "unknown")
        items = assessment.get("action_items_count", 0)
        print(f"[ROUTING] health={health}, items={items} → {route} path\n")

        print(f"--- Stage 3: write_report ({route}) ---")
        report = self.write_report(extracted, assessment, route=route)
        print(f"Report:\n{report}\n")

        total_tokens = sum(self._stage_tokens.values())
        result = {
            "stage_1_extracted": extracted,
            "stage_2_assessment": assessment,
            "stage_3_report": report,
            "total_tokens": total_tokens,
            "tokens_by_stage": {
                "stage_1": self._stage_tokens.get("stage_1", 0),
                "stage_2": self._stage_tokens.get("stage_2", 0),
                "stage_3": self._stage_tokens.get("stage_3", 0),
            },
            "cost_usd": self._total_cost,
        }

        print("=== Pipeline complete ===")
        print(f"Total tokens: {total_tokens}  Cost: ${self._total_cost:.6f}")
        return result


# ── entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    """Run the pipeline on the sandbox project notes."""
    logging.basicConfig(level=logging.WARNING)

    notes_path = (
        Path(__file__).parent.parent
        / "week3-tools"
        / "sandbox"
        / "project_notes.txt"
    )

    pipeline = DocumentPipeline()
    try:
        pipeline.run(str(notes_path))
    except FileNotFoundError as exc:
        print(f"\n[ERROR] {exc}")
    except PipelineStageError as exc:
        print(f"\n[PIPELINE ERROR] stage={exc.stage!r} — {exc.validation_error}")
    except APIError as exc:
        print(f"\n[API ERROR] {exc}")


if __name__ == "__main__":
    main()
