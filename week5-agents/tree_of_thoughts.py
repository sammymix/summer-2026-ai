"""
week5-agents/tree_of_thoughts.py

Tree of Thoughts (ToT) agent — simplified three-phase planning + ReAct execution.

Three phases:
  1. Generate — ask Claude for 3 distinct approaches with likelihood estimates.
  2. Evaluate — ask Claude to select the best approach given available tools.
  3. Execute  — run the ReAct loop constrained to the selected approach.

Class: TreeOfThoughtsAgent
  run(goal) -> dict with approaches, selected approach, answer, and token breakdown.

Run from repo root:
    source venv/bin/activate
    python week5-agents/tree_of_thoughts.py
"""

import logging
import os
import re
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.api_client import APIClient, APIError  # noqa: E402
from modules.agent_utils import check_stuck  # noqa: E402
from react_agent import _TOOL_FUNCTIONS, _TOOL_DOCS, _parse_response  # noqa: E402

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

_TOOL_NAMES = ", ".join(_TOOL_FUNCTIONS.keys())

# ── prompts ────────────────────────────────────────────────────────────────────
_GENERATE_SYSTEM = """\
You are a planning assistant. Given a goal, generate 3 distinct approaches.
For each, estimate its likelihood of success and explain why.
Be concrete and specific. Each approach should be genuinely different in strategy.
"""

_EVALUATE_SYSTEM = f"""\
You are an approach evaluator. Given 3 approaches to a goal, select the best one.
Available tools: {_TOOL_NAMES}
Consider: which approach requires only tools we actually have? Which has the fewest assumptions?
"""

# ── regex patterns ─────────────────────────────────────────────────────────────
_SELECTED_RE    = re.compile(r"SELECTED:\s*([123])", re.IGNORECASE)
_EVAL_REASON_RE = re.compile(r"REASON:\s*(.+)", re.DOTALL | re.IGNORECASE)


def _parse_approaches(text: str) -> list[str]:
    """Split the generation response into up to 3 approach blocks."""
    parts = re.split(r"(?=APPROACH\s+\d+:)", text, flags=re.IGNORECASE)
    return [
        p.strip()
        for p in parts
        if re.match(r"APPROACH\s+\d+:", p.strip(), re.IGNORECASE)
    ][:3]


class TreeOfThoughtsAgent:
    """
    Simplified Tree of Thoughts agent.

    Phase 1 (Generate): one API call to produce 3 candidate approaches.
    Phase 2 (Evaluate): one API call to select the most feasible approach.
    Phase 3 (Execute):  ReAct loop constrained to the selected approach.
    """

    def __init__(self, client: APIClient, max_execute_steps: int = 8) -> None:
        """
        Args:
            client: Initialised APIClient instance.
            max_execute_steps: Hard ceiling on ReAct iterations in phase 3.
        """
        self._client = client
        self._max_steps = max_execute_steps

    # ── public ──────────────────────────────────────────────────────────────────

    def run(self, goal: str) -> dict:
        """
        Run the full Tree of Thoughts pipeline for a single goal.

        Args:
            goal: The user's question or task.

        Returns:
            Dict with keys: approaches, selected, selection_reason, final_answer,
            total_tokens, phases (generate/evaluate/execute token counts).
        """
        if not goal.strip():
            return {
                "approaches": [], "selected": "", "selection_reason": "",
                "final_answer": None, "total_tokens": 0,
                "phases": {"generate": 0, "evaluate": 0, "execute": 0},
            }

        print(f"\n{'=' * 60}")
        print(f"Goal: {goal}")
        print('=' * 60)

        # Phase 1 — Generate
        print("\n[Phase 1] Generating approaches...")
        approaches, gen_tokens = self._generate_approaches(goal)
        for i, approach in enumerate(approaches, 1):
            indented = approach.replace("\n", "\n  ")
            print(f"\n  Approach {i}:\n  {indented}")

        # Phase 2 — Evaluate
        print("\n[Phase 2] Evaluating approaches...")
        selected_idx, selected, reason, eval_tokens = self._evaluate_approaches(goal, approaches)
        print(f"\n  Selected: Approach {selected_idx}")
        print(f"  Reason: {reason}")

        # Phase 3 — Execute
        print("\n[Phase 3] Executing selected approach...")
        final_answer, exec_tokens = self._execute(goal, selected)

        total = gen_tokens + eval_tokens + exec_tokens
        print(
            f"\n[TOKENS] generate={gen_tokens}  evaluate={eval_tokens}"
            f"  execute={exec_tokens}  total={total}"
        )

        return {
            "approaches":       approaches,
            "selected":         selected,
            "selection_reason": reason,
            "final_answer":     final_answer,
            "total_tokens":     total,
            "phases": {
                "generate": gen_tokens,
                "evaluate": eval_tokens,
                "execute":  exec_tokens,
            },
        }

    # ── phases ───────────────────────────────────────────────────────────────────

    def _generate_approaches(self, goal: str) -> tuple[list[str], int]:
        """
        Phase 1: ask Claude to propose 3 approaches with likelihood estimates.

        Args:
            goal: The user's goal.

        Returns:
            (approaches, tokens_used) where approaches is a list of up to 3 strings.
        """
        user_msg = f"""\
Goal: {goal}

What are 3 different approaches to solve this goal? For each, estimate its \
likelihood of success and explain why.

Format your response exactly as:
APPROACH 1: <description>
LIKELIHOOD: high/medium/low
REASON: <why>

APPROACH 2: <description>
LIKELIHOOD: high/medium/low
REASON: <why>

APPROACH 3: <description>
LIKELIHOOD: high/medium/low
REASON: <why>
"""
        response, usage = self._client.complete(
            system=_GENERATE_SYSTEM,
            messages=[{"role": "user", "content": user_msg}],
            max_tokens=1024,
        )
        tokens = usage["input_tokens"] + usage["output_tokens"]
        approaches = _parse_approaches(response)
        if not approaches:
            logger.warning("Phase 1: could not parse any approaches from response.")
        return approaches, tokens

    def _evaluate_approaches(
        self, goal: str, approaches: list[str]
    ) -> tuple[int, str, str, int]:
        """
        Phase 2: ask Claude to select the most feasible approach.

        Args:
            goal: The user's goal.
            approaches: List of approach strings from phase 1.

        Returns:
            (selected_index, selected_text, reason, tokens_used).
            selected_index is 1-based; falls back to 1 if parsing fails.
        """
        numbered = "\n\n".join(
            f"APPROACH {i}:\n{a}" for i, a in enumerate(approaches, 1)
        )
        user_msg = f"""\
Goal: {goal}

Here are 3 proposed approaches:

{numbered}

Available tools: {_TOOL_NAMES}

Which approach is most likely to succeed given the available tools?
Consider: which approach requires only tools we actually have? Which has the fewest assumptions?

Reply with:
SELECTED: <1, 2, or 3>
REASON: <why this approach>
"""
        response, usage = self._client.complete(
            system=_EVALUATE_SYSTEM,
            messages=[{"role": "user", "content": user_msg}],
            max_tokens=512,
        )
        tokens = usage["input_tokens"] + usage["output_tokens"]

        idx_match    = _SELECTED_RE.search(response)
        reason_match = _EVAL_REASON_RE.search(response)

        idx      = int(idx_match.group(1)) if idx_match else 1
        reason   = reason_match.group(1).strip() if reason_match else response.strip()
        idx      = max(1, min(idx, len(approaches) or 1))
        selected = approaches[idx - 1] if approaches else ""

        return idx, selected, reason, tokens

    def _execute(self, goal: str, approach: str) -> tuple[str | None, int]:
        """
        Phase 3: execute the selected approach with a ReAct loop.

        Mirrors react_agent.run_react_loop but captures and returns the final
        answer instead of printing it at the top level.

        Args:
            goal: The user's goal.
            approach: The selected approach text from phase 2.

        Returns:
            (final_answer, tokens_used). final_answer is None if max steps reached.
        """
        system  = self._build_execute_prompt(goal, approach)
        history: list[dict] = [{"role": "user", "content": goal}]
        seen_actions: set[tuple[str, str]] = set()
        total_in  = 0
        total_out = 0
        final_answer: str | None = None

        for step in range(1, self._max_steps + 1):
            print(f"\n  --- Step {step} ---")

            response_text, usage = self._client.complete(
                system=system,
                messages=history,
                max_tokens=2048,
            )
            total_in  += usage["input_tokens"]
            total_out += usage["output_tokens"]

            thought, tool_name, tool_arg, answer = _parse_response(response_text)

            if thought is None and tool_name is None and answer is None:
                print("  THOUGHT: (unparseable response — treating as final)")
                final_answer = response_text.strip()
                print(f"  FINAL: {final_answer}")
                break

            if thought:
                print(f"  THOUGHT: {thought}")

            if answer is not None:
                final_answer = answer
                print(f"  FINAL: {final_answer}")
                break

            print(f'  ACTION: {tool_name}("{tool_arg}")')

            action_key = (tool_name, tool_arg)
            if check_stuck(seen_actions, action_key):
                print("  [STUCK] Same action repeated. Stopping.")
                break

            fn          = _TOOL_FUNCTIONS.get(tool_name)
            observation = fn(tool_arg) if fn is not None else f"Error: unknown tool '{tool_name}'"
            print(f"  OBSERVATION: {observation}")

            history.append({"role": "assistant", "content": response_text})
            history.append({"role": "user",      "content": f"OBSERVATION: {observation}"})

        else:
            print(f"\n  [MAX STEPS] Reached {self._max_steps} steps without a FINAL answer.")

        return final_answer, total_in + total_out

    # ── helpers ──────────────────────────────────────────────────────────────────

    def _build_execute_prompt(self, goal: str, approach: str) -> str:
        """Build the phase 3 system prompt with the selected approach prepended."""
        return f"""\
You are a ReAct agent. Your goal: {goal}

You have already planned your approach:
{approach}
Execute this approach step by step.

{_TOOL_DOCS}

Structure EVERY response as exactly one of these two formats:

Format A — when you need to use a tool:
<thought>your reasoning about what to do next</thought>
<action>tool_name("argument")</action>

Format B — when you have enough information to answer:
<thought>your reasoning about why you have enough information</thought>
<final>your complete answer to the original goal</final>

Rules:
  - Always include <thought> before <action> or <final> — never skip it.
  - One <action> per response. Never request two tools at once.
  - If a tool returns an error, reason about it in <thought> and try a different approach.
  - Never invent or assume tool results — only use what OBSERVATION gives you.
  - If the goal has multiple parts, answer ALL parts before writing <final>.
  - When you have enough information, switch to Format B and give a <final> answer.
"""


# ── interactive CLI ────────────────────────────────────────────────────────────
def main() -> None:
    """Run the Tree of Thoughts agent interactively."""
    client = APIClient()
    agent  = TreeOfThoughtsAgent(client)

    print("Tree of Thoughts Agent")
    print("Tools: get_current_time, calculate, read_file, word_count")
    print("Type 'quit' to exit.\n")

    while True:
        try:
            goal = input("Goal: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not goal:
            continue
        if goal.lower() in {"quit", "exit"}:
            break

        try:
            result = agent.run(goal)
            print(f"\nAnswer: {result['final_answer']}")
        except APIError as exc:
            print(f"[API ERROR] {exc}")
        except Exception as exc:
            print(f"[ERROR] {exc}")

        print()


if __name__ == "__main__":
    main()
