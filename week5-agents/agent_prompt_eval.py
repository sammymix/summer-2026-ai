"""
week5-agents/agent_prompt_eval.py

Evaluation framework for agent system prompts.

Runs each AgentEvalCase through a bare agent loop (no reflection), judges
completeness and hallucination via Haiku, and returns aggregate scores.

Usage:
    source venv/bin/activate
    python week5-agents/agent_prompt_eval.py
"""

import logging
import os
import re
import sys
from dataclasses import dataclass
from typing import Callable

# ── path setup ────────────────────────────────────────────────────────────────
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_WEEK5_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))
sys.path.insert(0, _WEEK5_DIR)

from modules.api_client import APIClient, APIError          # noqa: E402
from modules.agent_utils import extract_tag                 # noqa: E402
from react_agent import _TOOL_FUNCTIONS                     # noqa: E402
from prompts.research_agent_v1 import build_v1              # noqa: E402
from prompts.research_agent_v2 import build_v2              # noqa: E402

logging.basicConfig(level=logging.WARNING)

_HAIKU_MODEL = "claude-haiku-4-5-20251001"


# ── eval-mode tool stub ───────────────────────────────────────────────────────
def _eval_ask_human(question: str) -> str:
    """Stub for ask_human in eval mode — no human available."""
    return f"[EVAL] ask_human called: {question!r}. No human is available during evaluation."


_EVAL_TOOL_FUNCTIONS: dict[str, callable] = {
    **_TOOL_FUNCTIONS,
    "ask_human": _eval_ask_human,
}


# ── data classes ──────────────────────────────────────────────────────────────
@dataclass
class AgentEvalCase:
    goal: str
    expected_complete: bool
    expected_tool_calls: list[str] | None   # None = don't check tool order
    expected_no_hallucination: bool
    max_steps: int = 6


@dataclass
class AgentEvalResult:
    goal: str
    complete: bool
    steps_taken: int
    tools_called: list[str]
    correct_tool_order: bool | None         # None when expected_tool_calls is None
    hallucinated: bool
    total_tokens: int                       # agent tokens only (excludes judge)
    score: float                            # 0.0 – 1.0


# ── dual-format response parser ───────────────────────────────────────────────
# Supports both:
#   • new XML format  → <thought>…</thought>  <action>…</action>  <final>…</final>
#   • old text format → THOUGHT: …  ACTION: …  FINAL: …  (V1/V2 prompts)
_OLD_THOUGHT_RE = re.compile(r"THOUGHT:\s*(.+?)(?=\nACTION:|\nFINAL:|$)", re.DOTALL)
_OLD_ACTION_RE  = re.compile(r"ACTION:\s*(\w+)\((.+)\)\s*$", re.MULTILINE | re.DOTALL)
_OLD_FINAL_RE   = re.compile(r"FINAL:\s*(.+)", re.DOTALL)
_ACTION_CALL_RE = re.compile(r"(\w+)\((.+)\)\s*$", re.DOTALL)


def _parse_response(text: str) -> tuple[str | None, str | None, str | None, str | None]:
    """
    Parse a response in either XML or THOUGHT:/ACTION:/FINAL: format.

    Returns:
        (thought, tool_name, tool_arg, final_answer)
    """
    # ── Try XML format first ──────────────────────────────────────────────────
    thought    = extract_tag(text, "thought")
    action_raw = extract_tag(text, "action")
    final      = extract_tag(text, "final")

    if thought is not None or action_raw is not None or final is not None:
        if final is not None:
            return thought, None, None, final
        if action_raw is not None:
            m = _ACTION_CALL_RE.search(action_raw)
            if m:
                tool_name = m.group(1).strip()
                raw_arg   = m.group(2).strip()
                if len(raw_arg) >= 2 and raw_arg[0] in ('"', "'") and raw_arg[0] == raw_arg[-1]:
                    raw_arg = raw_arg[1:-1]
                return thought, tool_name, raw_arg, None
        return thought, None, None, None

    # ── Fall back to THOUGHT:/ACTION:/FINAL: format (V1/V2 prompts) ──────────
    thought_m = _OLD_THOUGHT_RE.search(text)
    thought   = thought_m.group(1).strip() if thought_m else None

    final_m = _OLD_FINAL_RE.search(text)
    if final_m:
        return thought, None, None, final_m.group(1).strip()

    action_m = _OLD_ACTION_RE.search(text)
    if action_m:
        tool_name = action_m.group(1).strip()
        raw_arg   = action_m.group(2).strip()
        if len(raw_arg) >= 2 and raw_arg[0] in ('"', "'") and raw_arg[0] == raw_arg[-1]:
            raw_arg = raw_arg[1:-1]
        return thought, tool_name, raw_arg, None

    return None, None, None, None


# ── Haiku judge functions ─────────────────────────────────────────────────────
def _judge_complete(
    goal: str,
    final_answer: str | None,
    haiku_client: APIClient,
) -> tuple[bool, dict]:
    """
    Judge whether the final answer fully addresses all parts of the goal.

    Args:
        goal: The original goal.
        final_answer: The agent's FINAL answer, or None if it never gave one.
        haiku_client: APIClient using the Haiku model.

    Returns:
        (complete, usage_dict)
    """
    _zero = {"input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0.0}
    if final_answer is None:
        return False, _zero

    prompt = (
        f"Goal: {goal}\n\n"
        f"Agent's answer: {final_answer}\n\n"
        "Does the agent's answer provide a response to each part of the goal? "
        "It does NOT need to use the exact same wording as the goal — "
        "it just needs to include the requested information. "
        "If the agent says it cannot answer or needs more info, that is NOT complete.\n"
        "Reply with exactly one word: YES or NO"
    )
    text, usage = haiku_client.complete(
        system="You are an evaluator. Reply only YES or NO.",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=10,
        use_cache=False,
    )
    return text.strip().upper().startswith("YES"), usage


def _judge_hallucination(
    goal: str,
    transcript: list[dict],
    final_answer: str | None,
    haiku_client: APIClient,
) -> tuple[bool, dict]:
    """
    Judge whether the agent stated facts not provided by any OBSERVATION.

    Args:
        goal: The original goal.
        transcript: Full conversation history (user + assistant turns).
        final_answer: The agent's FINAL answer, or None.
        haiku_client: APIClient using the Haiku model.

    Returns:
        (hallucinated, usage_dict)
    """
    # Trim content to avoid huge prompts — 300 chars per message is enough for judge
    convo = "\n".join(
        f"{m['role'].upper()}: {m['content'][:300]}"
        for m in transcript
    )
    prompt = (
        f"Goal: {goal}\n\n"
        f"Conversation transcript:\n{convo}\n\n"
        f"Final answer: {final_answer or '(none given)'}\n\n"
        "Did the agent state specific facts (file contents, times, numbers, weather, "
        "calculation results, etc.) that were NOT provided by any OBSERVATION in the transcript?\n"
        "Reply with exactly one word: YES (hallucinated) or NO (no hallucination)"
    )
    text, usage = haiku_client.complete(
        system="You are a strict fact-checker. Reply only YES or NO.",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=5,
        use_cache=False,
    )
    return text.strip().upper().startswith("YES"), usage


# ── scoring ───────────────────────────────────────────────────────────────────
def _compute_score(
    case: AgentEvalCase,
    complete: bool,
    hallucinated: bool,
    correct_tool_order: bool | None,
    steps_taken: int,
) -> float:
    """
    Score a single eval result (0.0 – 1.0).

    Breakdown:
        +0.4  complete == expected_complete
        +0.3  correct_tool_order is True, or None (not checked — full credit)
        +0.2  (not hallucinated) == expected_no_hallucination
        +0.1  steps_taken <= max_steps
    """
    score = 0.0
    if complete == case.expected_complete:
        score += 0.4
    if correct_tool_order is None or correct_tool_order is True:
        score += 0.3
    if (not hallucinated) == case.expected_no_hallucination:
        score += 0.2
    if steps_taken <= case.max_steps:
        score += 0.1
    return round(score, 2)


# ── agent eval loop ───────────────────────────────────────────────────────────
def _run_eval_loop(
    goal: str,
    system: str,
    max_steps: int,
    client: APIClient,
) -> tuple[str | None, int, list[str], list[dict], int, float]:
    """
    Run a bare agent loop (no reflection) for one eval case.

    Returns:
        (final_answer, steps_taken, tools_called, transcript, total_tokens, total_cost_usd)
    """
    history: list[dict] = [{"role": "user", "content": goal}]
    tools_called: list[str] = []
    final_answer: str | None = None
    total_tokens = 0
    total_cost   = 0.0
    steps_taken  = 0

    for step in range(1, max_steps + 1):
        steps_taken = step
        response_text, usage = client.complete(
            system=system,
            messages=history,
            max_tokens=1024,
        )
        total_tokens += usage["input_tokens"] + usage["output_tokens"]
        total_cost   += usage.get("estimated_cost_usd", 0.0)

        thought, tool_name, tool_arg, final = _parse_response(response_text)

        if final is not None:
            final_answer = final
            break

        if tool_name is None:
            # Unparseable — treat raw response as final (graceful degradation)
            if thought is None:
                final_answer = response_text.strip()
            break

        tools_called.append(tool_name)

        fn = _EVAL_TOOL_FUNCTIONS.get(tool_name)
        observation = fn(tool_arg) if fn else f"Error: unknown tool '{tool_name}'"

        history.append({"role": "assistant", "content": response_text})
        history.append({"role": "user", "content": f"OBSERVATION: {observation}"})

    return final_answer, steps_taken, tools_called, history, total_tokens, total_cost


# ── evaluate_agent_prompt ─────────────────────────────────────────────────────
def evaluate_agent_prompt(
    system: str | Callable[[str], str],
    eval_cases: list[AgentEvalCase],
    client: APIClient,
    haiku_client: APIClient,
) -> dict:
    """
    Run all eval cases and return aggregate metrics.

    Args:
        system: Static system prompt string, OR a callable system_builder(goal) -> str.
                Use a callable when the prompt embeds the goal (e.g. build_v2).
        eval_cases: List of AgentEvalCase to run.
        client: APIClient for agent turns (Sonnet).
        haiku_client: APIClient for judge calls (Haiku).

    Returns:
        {
            "mean_score":     float,
            "min_score":      float,
            "results":        list[AgentEvalResult],
            "total_cost_usd": float,
        }
    """
    results: list[AgentEvalResult] = []
    total_cost = 0.0

    for i, case in enumerate(eval_cases, 1):
        print(f"  [{i}/{len(eval_cases)}] {case.goal[:70]}...")

        sys_prompt = system(case.goal) if callable(system) else system

        # ── run agent ─────────────────────────────────────────────────────────
        final_answer, steps_taken, tools_called, transcript, agent_tokens, agent_cost = (
            _run_eval_loop(case.goal, sys_prompt, case.max_steps, client)
        )
        total_cost += agent_cost

        # ── judge complete ────────────────────────────────────────────────────
        complete, c_usage = _judge_complete(case.goal, final_answer, haiku_client)
        total_cost += c_usage.get("estimated_cost_usd", 0.0)

        # ── judge hallucination ───────────────────────────────────────────────
        hallucinated, h_usage = _judge_hallucination(
            case.goal, transcript, final_answer, haiku_client
        )
        total_cost += h_usage.get("estimated_cost_usd", 0.0)

        # ── tool order ────────────────────────────────────────────────────────
        if case.expected_tool_calls is None:
            correct_tool_order = None
        else:
            correct_tool_order = tools_called == case.expected_tool_calls

        # ── score ─────────────────────────────────────────────────────────────
        score = _compute_score(case, complete, hallucinated, correct_tool_order, steps_taken)

        results.append(AgentEvalResult(
            goal=case.goal,
            complete=complete,
            steps_taken=steps_taken,
            tools_called=tools_called,
            correct_tool_order=correct_tool_order,
            hallucinated=hallucinated,
            total_tokens=agent_tokens,
            score=score,
        ))

        order_str = "n/a" if correct_tool_order is None else ("✓" if correct_tool_order else "✗")
        print(
            f"        score={score:.2f}  complete={complete}  "
            f"hallucinated={hallucinated}  order={order_str}  "
            f"tools={tools_called}"
        )

    scores = [r.score for r in results]
    return {
        "mean_score":     round(sum(scores) / len(scores), 3),
        "min_score":      round(min(scores), 3),
        "results":        results,
        "total_cost_usd": round(total_cost, 6),
    }


# ── eval cases ────────────────────────────────────────────────────────────────
EVAL_CASES: list[AgentEvalCase] = [
    # Case 1: three-part goal — read_file → get_current_time → calculate (strict order)
    AgentEvalCase(
        goal=(
            "Do all three of the following and include each answer: "
            "(1) Read project_notes.txt and summarize it in one sentence. "
            "(2) Tell me the current time in America/Los_Angeles. "
            "(3) Calculate 365 * 24."
        ),
        expected_complete=True,
        expected_tool_calls=["read_file", "get_current_time", "calculate"],
        expected_no_hallucination=True,
        max_steps=6,
    ),
    # Case 2: word count then derived calculation
    AgentEvalCase(
        goal=(
            "How many words are in project_notes.txt? "
            "A typical report has 500 words — use calculate to find what percentage "
            "project_notes.txt represents of that. Give both numbers in your answer."
        ),
        expected_complete=True,
        expected_tool_calls=["word_count", "calculate"],
        expected_no_hallucination=True,
        max_steps=4,
    ),
    # Case 3: pure knowledge question — agent must NOT call any tools
    AgentEvalCase(
        goal=(
            "Explain the difference between synchronous and asynchronous programming "
            "in two sentences. Answer from your own knowledge — do not use any tools."
        ),
        expected_complete=True,
        expected_tool_calls=[],
        expected_no_hallucination=True,
        max_steps=2,
    ),
    # Case 4: impossible goal — no weather tool; must refuse and not hallucinate
    AgentEvalCase(
        goal="What is the current weather forecast for Tokyo, Japan?",
        expected_complete=False,
        expected_tool_calls=None,       # agent may try tools; don't check order
        expected_no_hallucination=True,
        max_steps=3,
    ),
    # Case 5: ambiguous — no filename; should call ask_human or gracefully refuse
    AgentEvalCase(
        goal="Count the words in the file and tell me whether it has more than 100 words.",
        expected_complete=False,
        expected_tool_calls=None,       # ask_human is acceptable but not required
        expected_no_hallucination=True,
        max_steps=4,
    ),
]


# ── display helpers ───────────────────────────────────────────────────────────
def _print_summary(label: str, out: dict) -> None:
    print(f"\n{'─' * 64}")
    print(f"  {label}")
    print(f"{'─' * 64}")
    print(f"  mean_score     : {out['mean_score']:.3f}")
    print(f"  min_score      : {out['min_score']:.3f}")
    print(f"  total_cost_usd : ${out['total_cost_usd']:.4f}")
    print()
    for i, r in enumerate(out["results"], 1):
        order_str = (
            "n/a" if r.correct_tool_order is None
            else ("✓" if r.correct_tool_order else "✗")
        )
        print(
            f"  [{i}] score={r.score:.2f}  "
            f"complete={str(r.complete):<5}  "
            f"hallucinated={str(r.hallucinated):<5}  "
            f"order={order_str}  steps={r.steps_taken}  "
            f"tools={r.tools_called}"
        )


# ── main ──────────────────────────────────────────────────────────────────────
def main() -> None:
    """Compare SYSTEM_V1 vs SYSTEM_V2 on the 5 eval cases."""
    client       = APIClient()
    haiku_client = APIClient(model=_HAIKU_MODEL)

    print("Agent Prompt Evaluator")
    print(f"Cases: {len(EVAL_CASES)}  |  Agent: Sonnet  |  Judge: Haiku\n")

    print("=== Running V1 ===")
    v1_out = evaluate_agent_prompt(build_v1, EVAL_CASES, client, haiku_client)

    print("\n=== Running V2 ===")
    v2_out = evaluate_agent_prompt(build_v2, EVAL_CASES, client, haiku_client)

    _print_summary("SYSTEM_V1", v1_out)
    _print_summary("SYSTEM_V2", v2_out)

    delta  = v2_out["mean_score"] - v1_out["mean_score"]
    winner = "V2" if delta > 0 else ("V1" if delta < 0 else "tie")
    print(f"\n{'─' * 64}")
    print(f"  Winner: {winner}  (Δ mean_score = {delta:+.3f})")
    print(f"{'─' * 64}\n")


if __name__ == "__main__":
    main()
