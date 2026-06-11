"""Automated prompt evaluation system using Claude Haiku as the judge."""

import json
import logging
from dataclasses import dataclass, field

from modules.api_client import APIClient

logger = logging.getLogger(__name__)

_SCORER_SYSTEM = (
    "You are an objective evaluator. Score AI responses on a 0.0-1.0 scale.\n"
    "Return only valid JSON with keys: score, found, missing, violated.\n"
    "found = expected traits present. missing = expected traits absent.\n"
    "violated = forbidden traits present."
)

_HAIKU_MODEL = "claude-haiku-4-5-20251001"


@dataclass
class EvalCase:
    """A single evaluation test case."""

    question: str
    expected_traits: list[str]
    expected_not: list[str] = field(default_factory=list)


@dataclass
class EvalResult:
    """Result of scoring one (question, response) pair."""

    question: str
    response: str
    score: float
    traits_found: list[str]
    traits_missing: list[str]
    traits_violated: list[str]
    input_tokens: int
    output_tokens: int
    cost_usd: float


class PromptEvaluator:
    """Automated prompt evaluation using Claude Haiku as the objective judge.

    Usage::

        client = APIClient()
        evaluator = PromptEvaluator(client)
        cases = [EvalCase("What is 2+2?", expected_traits=["correct", "concise"])]
        summary = evaluator.evaluate_prompt("You are a math tutor.", cases)
        print(summary["passed"], summary["mean_score"])
    """

    def __init__(self, api_client: APIClient) -> None:
        self._client = api_client
        # Separate cheap Haiku client strictly for scoring
        self._scorer = APIClient(model=_HAIKU_MODEL)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate_prompt(
        self,
        system: str,
        eval_cases: list[EvalCase],
        runs_per_case: int = 3,
    ) -> dict:
        """Run each eval case through the prompt and return aggregate stats.

        Each case is run ``runs_per_case`` times to average out variance.
        Each response is then scored by Haiku via ``_score_response``.

        Args:
            system: The system prompt text to evaluate.
            eval_cases: Test cases defining inputs and expected traits.
            runs_per_case: How many times to run each case (default 3).

        Returns:
            Dict with keys:
                mean_score (float), min_score (float), max_score (float),
                total_cost_usd (float), total_tokens (int),
                results (list[EvalResult]), passed (bool — True if mean >= 0.7).
        """
        results: list[EvalResult] = []

        for case in eval_cases:
            for _ in range(runs_per_case):
                messages = [{"role": "user", "content": case.question}]
                response_text, gen_usage = self._client.complete(
                    system=system,
                    messages=messages,
                    use_cache=False,
                )
                logger.info(
                    "evaluate_prompt() generation — input=%d output=%d cost=$%.6f",
                    gen_usage["input_tokens"],
                    gen_usage["output_tokens"],
                    gen_usage["estimated_cost_usd"],
                )

                result = self._score_response(response_text, case)

                # Roll generation cost into the EvalResult totals so each
                # EvalResult reflects the full cost of producing + judging it.
                result.input_tokens += gen_usage["input_tokens"]
                result.output_tokens += gen_usage["output_tokens"]
                result.cost_usd += gen_usage["estimated_cost_usd"]

                results.append(result)

        scores = [r.score for r in results]
        mean_score = sum(scores) / len(scores) if scores else 0.0

        return {
            "mean_score": mean_score,
            "min_score": min(scores) if scores else 0.0,
            "max_score": max(scores) if scores else 0.0,
            "total_cost_usd": sum(r.cost_usd for r in results),
            "total_tokens": sum(r.input_tokens + r.output_tokens for r in results),
            "results": results,
            "passed": mean_score >= 0.7,
        }

    def compare_prompts(
        self,
        system_a: str,
        system_b: str,
        eval_cases: list[EvalCase],
    ) -> dict:
        """Evaluate two system prompts on the same cases and declare a winner.

        Args:
            system_a: First system prompt.
            system_b: Second system prompt.
            eval_cases: Test cases run against both prompts.

        Returns:
            Dict with keys:
                system_a (full evaluate_prompt result),
                system_b (full evaluate_prompt result),
                winner ("system_a" | "system_b" | "tie"),
                score_difference (float — absolute difference in mean scores).
        """
        eval_a = self.evaluate_prompt(system_a, eval_cases)
        eval_b = self.evaluate_prompt(system_b, eval_cases)

        diff = eval_a["mean_score"] - eval_b["mean_score"]

        if diff > 0:
            winner = "system_a"
        elif diff < 0:
            winner = "system_b"
        else:
            winner = "tie"

        return {
            "system_a": eval_a,
            "system_b": eval_b,
            "winner": winner,
            "score_difference": abs(diff),
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _score_response(self, response: str, eval_case: EvalCase) -> EvalResult:
        """Use Haiku to score a response against the traits in eval_case.

        Sends the response + trait lists to Haiku and parses the JSON verdict.
        On malformed output, falls back to score=0.0 with all traits missing.

        Args:
            response: The AI response text to judge.
            eval_case: The EvalCase whose trait lists define the rubric.

        Returns:
            EvalResult populated with Haiku's judgment and its token usage.
        """
        user_content = (
            f"Question asked: {eval_case.question}\n\n"
            f"Response to evaluate:\n{response}\n\n"
            f"Expected traits (should be present): {eval_case.expected_traits}\n"
            f"Forbidden traits (must NOT be present): {eval_case.expected_not}"
        )

        raw, usage = self._scorer.complete(
            system=_SCORER_SYSTEM,
            messages=[{"role": "user", "content": user_content}],
            max_tokens=512,
            use_cache=False,
        )
        logger.info(
            "_score_response() — input=%d output=%d cost=$%.6f",
            usage["input_tokens"],
            usage["output_tokens"],
            usage["estimated_cost_usd"],
        )

        # Strip markdown code fences Haiku sometimes wraps around JSON,
        # including any notes Haiku appends after the closing fence.
        text = raw.strip()
        if text.startswith("```"):
            first_newline = text.index("\n")
            close_fence = text.find("\n```", first_newline)
            text = text[first_newline + 1 : close_fence] if close_fence != -1 else text[first_newline + 1:]

        try:
            parsed = json.loads(text)
            score = float(parsed.get("score", 0.0))
            found = list(parsed.get("found", []))
            missing = list(parsed.get("missing", []))
            violated = list(parsed.get("violated", []))
        except (json.JSONDecodeError, ValueError):
            logger.warning("Haiku returned invalid JSON for scoring: %r", raw)
            score = 0.0
            found = []
            missing = list(eval_case.expected_traits)
            violated = []

        return EvalResult(
            question=eval_case.question,
            response=response,
            score=score,
            traits_found=found,
            traits_missing=missing,
            traits_violated=violated,
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
            cost_usd=usage["estimated_cost_usd"],
        )
