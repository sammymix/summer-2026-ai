"""
week5-agents/self_consistency.py

Self-consistency wrapper around the ReAct agent.

Self-consistency (Wang et al., 2022): run the same reasoning problem
multiple times with temperature > 0, then select the most common
answer by majority vote — or use a judge model to pick the best one.

Key design decisions:
  - run_single() re-implements a slim version of the ReAct loop
    (no reflection step, max_steps=6) and returns the final answer +
    token counts rather than printing — needed for silent parallel runs.
  - Temperature is passed directly to the underlying Anthropic client
    because APIClient.complete() does not expose that parameter.
    All other calls (Haiku judge, etc.) go through APIClient normally.
  - normalize_answer() extracts numbers so "7.38 words" and "7.38"
    hash to the same bucket for voting.

Run from repo root:
    source venv/bin/activate
    python week5-agents/self_consistency.py
"""

import logging
import os
import re
import sys
from collections import Counter

# ── import APIClient + helpers from this repo ────────────────────────────────
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))

from modules.api_client import APIClient, APIError  # noqa: E402
from modules.agent_utils import check_stuck  # noqa: E402
from modules.pricing import INPUT_PER_MILLION, OUTPUT_PER_MILLION  # noqa: E402

# Import shared ReAct components — avoids duplicating the system prompt,
# parser, and tool table.
sys.path.insert(0, os.path.join(_REPO_ROOT, "week5-agents"))
from react_agent import (  # noqa: E402
    _TOOL_FUNCTIONS,
    _build_system_prompt,
    _parse_response,
)
from pipeline import _TemperatureAPIClient  # noqa: E402

logging.basicConfig(level=logging.WARNING)

_HAIKU_MODEL = "claude-haiku-4-5-20251001"
# Haiku rates are not yet in modules/pricing.py — keep inline until they are added.
_HAIKU_RATES = {"input": 0.80, "output": 4.00}
_AGREE_THRESHOLD = 0.67   # confidence >= this → agreed=True


def _tokens_to_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate cost in USD from token counts."""
    if model == _HAIKU_MODEL:
        inp_rate, out_rate = _HAIKU_RATES["input"], _HAIKU_RATES["output"]
    else:
        inp_rate, out_rate = INPUT_PER_MILLION, OUTPUT_PER_MILLION
    return (input_tokens * inp_rate + output_tokens * out_rate) / 1_000_000


class SelfConsistentAgent:
    """
    Runs the ReAct agent multiple times and selects the best answer
    by either majority vote or a Haiku judge.

    Args:
        num_samples: How many independent runs to perform.
        temperature: Sampling temperature (>0 gives answer diversity).
        model: Anthropic model ID for the reasoning runs.
    """

    def __init__(
        self,
        num_samples: int = 3,
        temperature: float = 0.7,
        model: str = "claude-sonnet-4-5",
    ) -> None:
        self.num_samples = num_samples
        self.temperature = temperature
        self.model = model
        # Used for the Haiku judge only — routed through APIClient normally.
        self._haiku_client = APIClient(model=_HAIKU_MODEL)
        # _TemperatureAPIClient inherits retry/backoff from APIClient and adds
        # temperature control via complete_at() — used for all sampling runs.
        self._temp_client = _TemperatureAPIClient(model=model)

    # ── single run ────────────────────────────────────────────────────────────
    def run_single(self, goal: str) -> tuple[str, int, int]:
        """
        Run one complete ReAct loop on the goal.

        Slim version of run_react_loop() — no reflection step, max_steps=6.
        Runs silently (no printing) so multiple runs don't interleave output.

        Args:
            goal: The user's question or task.

        Returns:
            (final_answer, input_tokens, output_tokens)
            final_answer is the raw text inside <final>…</final>.
            If max_steps is exhausted without a final answer, returns the
            last assistant response instead.
        """
        if not goal.strip():
            return ("(empty goal)", 0, 0)

        system = _build_system_prompt(goal)
        history: list[dict] = [{"role": "user", "content": goal}]
        seen_actions: set[tuple[str, str]] = set()
        total_in = 0
        total_out = 0
        last_response = ""

        for _step in range(1, 7):   # max_steps = 6
            response_text, usage = self._temp_client.complete_at(
                system=system,
                messages=history,
                max_tokens=2048,
                temperature=self.temperature,
            )
            total_in  += usage["input_tokens"]
            total_out += usage["output_tokens"]
            last_response = response_text

            thought, tool_name, tool_arg, final_answer = _parse_response(response_text)

            # Graceful degradation — no XML tags found
            if thought is None and tool_name is None and final_answer is None:
                return (response_text.strip(), total_in, total_out)

            if final_answer is not None:
                return (final_answer, total_in, total_out)

            # Tool call — dispatch and append observation to history
            if tool_name is not None:
                action_key = (tool_name, tool_arg)
                if check_stuck(seen_actions, action_key):
                    return (f"(stuck loop — last: {last_response})", total_in, total_out)

                fn = _TOOL_FUNCTIONS.get(tool_name)
                observation = fn(tool_arg) if fn is not None else f"Error: unknown tool '{tool_name}'"

                history.append({"role": "assistant", "content": response_text})
                history.append({"role": "user", "content": f"OBSERVATION: {observation}"})

        # max_steps exhausted
        return (last_response.strip(), total_in, total_out)

    # ── normalization ─────────────────────────────────────────────────────────
    @staticmethod
    def normalize_answer(answer: str) -> str:
        """
        Normalize an answer string for majority-vote comparison.

        Strategy:
          1. Extract all numbers (int or float) with regex, join with commas.
             "7.38 words" → "7.38"   |   "42 and 3.14" → "42,3.14"
          2. If no numbers found: lowercase and strip punctuation.
             "Paris" → "paris"

        Args:
            answer: Raw answer text from the agent.

        Returns:
            Normalised string used as the voting key.
        """
        numbers = re.findall(r"-?\d+(?:\.\d+)?", answer)
        if numbers:
            return ",".join(numbers)
        # No numbers — normalise text
        lowered = answer.lower()
        return re.sub(r"[^\w\s]", "", lowered).strip()

    # ── helpers ───────────────────────────────────────────────────────────────
    def _build_result_dict(
        self,
        winner_norm: str,
        winner_raw: str,
        votes: int,
        all_answers: list[str],
        total_in: int,
        total_out: int,
    ) -> dict:
        confidence = votes / self.num_samples
        return {
            "winner":         winner_raw,
            "winner_raw":     winner_raw,
            "confidence":     round(confidence, 4),
            "all_answers":    all_answers,
            "agreed":         confidence >= _AGREE_THRESHOLD,
            "total_tokens":   total_in + total_out,
            "total_cost_usd": round(
                _tokens_to_cost(self.model, total_in, total_out), 6
            ),
        }

    def _run_all_samples(self, goal: str) -> tuple[list[str], int, int]:
        """Run num_samples independent ReAct loops and collect raw answers."""
        all_answers: list[str] = []
        total_in = total_out = 0

        for i in range(1, self.num_samples + 1):
            print(f"  [Run {i}/{self.num_samples}] ...", end=" ", flush=True)
            answer, inp, out = self.run_single(goal)
            all_answers.append(answer)
            total_in  += inp
            total_out += out
            norm = self.normalize_answer(answer)
            print(f"normalized='{norm}'  ({inp}in / {out}out tokens)")

        return all_answers, total_in, total_out

    def _print_agreement_summary(self, all_answers: list[str], winner_raw: str) -> None:
        """Print which runs agreed with the winner and which diverged."""
        winner_norm = self.normalize_answer(winner_raw)
        print("\n  Agreement breakdown:")
        for i, ans in enumerate(all_answers, start=1):
            norm = self.normalize_answer(ans)
            status = "AGREED" if norm == winner_norm else "DIVERGED"
            short = ans[:80].replace("\n", " ")
            print(f"    Run {i}: [{status}]  '{short}{'…' if len(ans) > 80 else ''}'")

    # ── voting ────────────────────────────────────────────────────────────────
    def run_with_voting(self, goal: str) -> dict:
        """
        Run the agent num_samples times, then pick the winner by majority vote.

        Args:
            goal: The user's question or task.

        Returns:
            dict with keys: winner, winner_raw, confidence, all_answers,
            agreed, total_tokens, total_cost_usd
        """
        print(f"\n[VOTING] Running {self.num_samples} samples (temp={self.temperature})…")
        all_answers, total_in, total_out = self._run_all_samples(goal)

        # Count normalised answers; pick most common
        norm_counts: Counter[str] = Counter(self.normalize_answer(a) for a in all_answers)
        winner_norm, votes = norm_counts.most_common(1)[0]

        # Map winner norm back to a raw answer (first occurrence)
        winner_raw = next(
            a for a in all_answers if self.normalize_answer(a) == winner_norm
        )

        result = self._build_result_dict(
            winner_norm, winner_raw, votes, all_answers, total_in, total_out
        )

        self._print_agreement_summary(all_answers, winner_raw)
        print(f"\n  Confidence: {result['confidence']:.0%}  ({votes}/{self.num_samples} runs agreed)")
        print(f"  Agreed: {result['agreed']}")
        print(f"  Winner: '{winner_raw[:120]}'")
        print(f"  Total tokens: {result['total_tokens']}  |  Est. cost: ${result['total_cost_usd']:.6f}")

        return result

    # ── judge ─────────────────────────────────────────────────────────────────
    def run_with_judge(self, goal: str) -> dict:
        """
        Run the agent num_samples times, then use Haiku to pick the best answer.

        Args:
            goal: The user's question or task.

        Returns:
            Same dict structure as run_with_voting but winner chosen by judge.
        """
        print(f"\n[JUDGE] Running {self.num_samples} samples (temp={self.temperature})…")
        all_answers, total_in, total_out = self._run_all_samples(goal)

        # Build numbered list for the judge prompt
        numbered = "\n".join(
            f"{i}. {ans}" for i, ans in enumerate(all_answers, start=1)
        )
        # Build the valid range hint dynamically for any num_samples
        if self.num_samples == 2:
            range_hint = "1 or 2"
        else:
            range_hint = ", ".join(str(n) for n in range(1, self.num_samples)) + f", or {self.num_samples}"

        judge_prompt = (
            f"You are evaluating multiple answers to the same question.\n"
            f"Goal: {goal}\n\n"
            f"Answers:\n{numbered}\n\n"
            f"Which answer is most accurate and complete?\n"
            f"Reply with only the number ({range_hint}) and one sentence explaining why."
        )

        print(f"\n  [Judge] Asking Haiku to evaluate {self.num_samples} answers…")
        judge_text, judge_usage = self._haiku_client.complete(
            system="You are a concise evaluator. Follow the output format exactly.",
            messages=[{"role": "user", "content": judge_prompt}],
            max_tokens=128,
        )
        haiku_in  = judge_usage["input_tokens"]
        haiku_out = judge_usage["output_tokens"]

        # Parse the judge's choice — look for a leading digit
        choice_match = re.search(r"\b([1-9])\b", judge_text)
        if choice_match:
            choice = int(choice_match.group(1))
            # Clamp to valid range
            choice = max(1, min(choice, len(all_answers)))
        else:
            choice = 1   # fallback if judge response is malformed

        winner_raw  = all_answers[choice - 1]
        winner_norm = self.normalize_answer(winner_raw)

        # Count how many other runs normalise to the same answer (for confidence)
        votes = sum(
            1 for a in all_answers if self.normalize_answer(a) == winner_norm
        )

        result = self._build_result_dict(
            winner_norm, winner_raw, votes, all_answers, total_in, total_out
        )
        # Add judge token cost on top of the sample cost
        result["total_cost_usd"] = round(
            result["total_cost_usd"]
            + _tokens_to_cost(_HAIKU_MODEL, haiku_in, haiku_out),
            6,
        )
        result["total_tokens"] += haiku_in + haiku_out

        self._print_agreement_summary(all_answers, winner_raw)
        print(f"\n  Judge chose answer #{choice}: {judge_text.strip()[:200]}")
        print(f"  Confidence (post-hoc agreement): {result['confidence']:.0%}  ({votes}/{self.num_samples})")
        print(f"  Agreed: {result['agreed']}")
        print(f"  Haiku judge tokens: {haiku_in}in / {haiku_out}out")
        print(f"  Total tokens: {result['total_tokens']}  |  Est. cost: ${result['total_cost_usd']:.6f}")

        return result


# ── demo ──────────────────────────────────────────────────────────────────────
def main() -> None:
    """Demonstrate both voting and judge strategies on the same goal."""
    agent = SelfConsistentAgent(num_samples=3, temperature=0.7)

    goal = "How many words are in the file notes.txt?"
    print(f"Goal: {goal}")
    print("=" * 60)

    vote_result  = agent.run_with_voting(goal)
    judge_result = agent.run_with_judge(goal)

    print("\n" + "=" * 60)
    print("SUMMARY")
    print(f"  Voting winner : '{vote_result['winner_raw']}'")
    print(f"  Judge winner  : '{judge_result['winner_raw']}'")
    print(f"  Voting agreed : {vote_result['agreed']}  ({vote_result['confidence']:.0%})")
    print(f"  Judge  agreed : {judge_result['agreed']}  ({judge_result['confidence']:.0%})")


if __name__ == "__main__":
    main()
