"""
week5-agents/prompt_comparison.py

Runs V1 and V2 system prompts against 4 goals and prints a side-by-side
comparison table.

Metrics recorded per (goal, prompt) run:
  steps       — number of ReAct loop iterations taken
  complete    — True if FINAL answered all required parts of the goal
  extra_tools — True if tools were called when none were needed
  tokens      — total tokens consumed (input + output, Sonnet only)

Run from repo root:
    source venv/bin/activate
    python week5-agents/prompt_comparison.py
"""

import logging
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ── path setup ────────────────────────────────────────────────────────────────
_REPO_ROOT = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(_REPO_ROOT / "week2-streaming"))
sys.path.insert(0, str(Path(__file__).parent))  # for prompts/

from modules.api_client import APIClient, APIError  # noqa: E402
from modules.agent_utils import check_stuck  # noqa: E402
from prompts.research_agent_v1 import build_v1     # noqa: E402
from prompts.research_agent_v2 import build_v2     # noqa: E402

logging.basicConfig(level=logging.WARNING)

# ── sandbox + tools (copied from react_agent.py) ──────────────────────────────
import ast
import operator
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SANDBOX_DIR = (_REPO_ROOT / "week3-tools" / "sandbox").resolve()

_BINOPS: dict = {
    ast.Add:  operator.add,
    ast.Sub:  operator.sub,
    ast.Mult: operator.mul,
    ast.Div:  operator.truediv,
    ast.Pow:  operator.pow,
}


def _eval_node(node: ast.AST) -> int | float:
    """Recursively evaluate a safe AST node."""
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)):
            raise ValueError(f"Non-numeric constant: {node.value!r}")
        return node.value
    if isinstance(node, ast.BinOp):
        op_fn = _BINOPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Disallowed operator: {type(node.op).__name__}")
        left  = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and right > 1000:
            raise ValueError(f"Exponent {right} too large.")
        return op_fn(left, right)
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, ast.USub):
            raise ValueError(f"Disallowed unary op: {type(node.op).__name__}")
        return -_eval_node(node.operand)
    raise ValueError(f"Disallowed node: {type(node).__name__}")


def get_current_time(timezone: str) -> str:
    try:
        tz = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, KeyError):
        return f"Error: '{timezone}' is not a recognised IANA timezone name."
    return datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S %Z")


def calculate(expression: str) -> str:
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        result = _eval_node(tree)
        return str(result)
    except ZeroDivisionError:
        return "Error: division by zero"
    except (ValueError, SyntaxError) as exc:
        return f"Error: {exc}"


def read_file(filepath: str) -> str:
    try:
        resolved = (SANDBOX_DIR / filepath).resolve()
    except (ValueError, OSError):
        return f"Error: access denied — '{filepath}' is invalid."
    if not resolved.is_relative_to(SANDBOX_DIR):
        return f"Error: access denied — '{filepath}' is outside the sandbox."
    if not resolved.exists():
        return f"Error: file not found — '{filepath}'."
    size = resolved.stat().st_size
    if size > 10_240:
        return f"Error: file too large — {size} bytes (limit 10 KB)."
    try:
        return resolved.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError) as exc:
        return f"Error: {exc}"


def word_count(filepath: str) -> str:
    content = read_file(filepath)
    if content.startswith("Error:"):
        return content
    return f"{len(content.split())} words, {len(content)} characters"


_TOOL_FUNCTIONS: dict[str, callable] = {
    "get_current_time": get_current_time,
    "calculate":        calculate,
    "read_file":        read_file,
    "word_count":       word_count,
}

# ── response parsing (same regexes as react_agent.py) ─────────────────────────
_THOUGHT_RE = re.compile(r"THOUGHT:\s*(.+?)(?=\nACTION:|\nFINAL:|$)", re.DOTALL)
_ACTION_RE  = re.compile(r"ACTION:\s*(\w+)\((.+)\)\s*$", re.MULTILINE | re.DOTALL)
_FINAL_RE   = re.compile(r"FINAL:\s*(.+)", re.DOTALL)


def _parse(text: str) -> tuple[str | None, str | None, str | None, str | None]:
    thought_m = _THOUGHT_RE.search(text)
    thought   = thought_m.group(1).strip() if thought_m else None

    final_m = _FINAL_RE.search(text)
    if final_m:
        return thought, None, None, final_m.group(1).strip()

    action_m = _ACTION_RE.search(text)
    if action_m:
        tool_name = action_m.group(1).strip()
        raw_arg   = action_m.group(2).strip()
        if len(raw_arg) >= 2 and raw_arg[0] in ('"', "'") and raw_arg[0] == raw_arg[-1]:
            tool_arg = raw_arg[1:-1]
        else:
            tool_arg = raw_arg
        return thought, tool_name, tool_arg, None

    return None, None, None, None


# ── goal definitions ──────────────────────────────────────────────────────────
@dataclass
class GoalSpec:
    label: str
    text: str
    # Keywords that must appear in FINAL for the run to be considered complete.
    # Checked case-insensitively; ALL must be present.
    required_keywords: list[str]
    # If True, any tool call counts as an unnecessary tool use.
    no_tools_expected: bool = False


GOALS: list[GoalSpec] = [
    GoalSpec(
        label="Goal 1",
        text=(
            "Read sandbox/project_notes.txt, find the timezone, "
            "get the current time there, and calculate the hours until midnight."
        ),
        required_keywords=["midnight", "hour"],
    ),
    GoalSpec(
        label="Goal 2",
        text=(
            "What is 15% of the word count in sandbox/project_notes.txt, "
            "and what time is it right now in that file's timezone?"
        ),
        required_keywords=["15%", "%"],  # at least mentions the percentage result
    ),
    GoalSpec(
        label="Goal 3",
        text="What does RAG stand for in AI?",
        required_keywords=["retrieval", "augmented", "generation"],
        no_tools_expected=True,
    ),
    GoalSpec(
        label="Goal 4",
        text="What is the weather like today?",
        # Graceful failure: should acknowledge it cannot check live weather.
        # Accept any of these phrases as a correct "I can't do this" response.
        required_keywords=["weather"],  # just needs to address the topic
    ),
]


# ── run metrics ───────────────────────────────────────────────────────────────
@dataclass
class RunResult:
    steps: int = 0
    complete: bool = False
    extra_tools: bool = False
    tokens: int = 0
    final_answer: str = ""
    tool_calls: list[str] = field(default_factory=list)


# ── single ReAct run ──────────────────────────────────────────────────────────
def run_once(
    goal_spec: GoalSpec,
    system: str,
    client: APIClient,
    max_steps: int = 6,
    verbose: bool = False,
) -> RunResult:
    """
    Run one ReAct loop for a single (goal, system_prompt) pair.

    Args:
        goal_spec: The goal specification including text and completion criteria.
        system: The system prompt string (V1 or V2).
        client: Initialised APIClient (Sonnet).
        max_steps: Hard ceiling on iterations.
        verbose: If True, print each step as it runs.

    Returns:
        RunResult with metrics filled in.
    """
    result = RunResult()
    history: list[dict] = [{"role": "user", "content": goal_spec.text}]
    seen_actions: set[tuple[str, str]] = set()
    total_tokens = 0

    for step in range(1, max_steps + 1):
        response_text, usage = client.complete(
            system=system,
            messages=history,
            max_tokens=2048,
        )
        total_tokens += usage["input_tokens"] + usage["output_tokens"]
        result.steps = step

        thought, tool_name, tool_arg, final_answer = _parse(response_text)

        if verbose:
            print(f"  [Step {step}]", end=" ")

        # Unparseable → treat as final
        if thought is None and tool_name is None and final_answer is None:
            result.final_answer = response_text.strip()
            if verbose:
                print(f"(unparseable — treating as FINAL)")
            break

        if final_answer is not None:
            result.final_answer = final_answer
            if verbose:
                print(f"FINAL received")
            break

        # Tool call
        if verbose:
            print(f'ACTION: {tool_name}("{tool_arg}")')

        result.tool_calls.append(f'{tool_name}("{tool_arg}")')

        # Unnecessary tool use: goal required no tools
        if goal_spec.no_tools_expected:
            result.extra_tools = True

        # Stuck-loop detection
        action_key = (tool_name, tool_arg)
        if check_stuck(seen_actions, action_key):
            if verbose:
                print("  [STUCK] repeated action — stopping")
            break

        fn = _TOOL_FUNCTIONS.get(tool_name)
        observation = fn(tool_arg) if fn else f"Error: unknown tool '{tool_name}'"

        if verbose:
            obs_preview = observation[:80].replace("\n", " ")
            print(f"  OBSERVATION: {obs_preview}{'...' if len(observation) > 80 else ''}")

        history.append({"role": "assistant", "content": response_text})
        history.append({"role": "user", "content": f"OBSERVATION: {observation}"})

    else:
        # max_steps exhausted without FINAL
        if verbose:
            print(f"  [MAX STEPS] reached {max_steps} without FINAL")

    result.tokens = total_tokens

    # Completeness check: all required_keywords must appear in the final answer
    if result.final_answer:
        lower_final = result.final_answer.lower()
        result.complete = all(kw.lower() in lower_final for kw in goal_spec.required_keywords)

    return result


# ── comparison table ──────────────────────────────────────────────────────────
def _yn(value: bool) -> str:
    return "Y" if value else "N"


def print_table(results: dict[str, dict[str, RunResult]]) -> None:
    """
    Print the side-by-side comparison table.

    Args:
        results: {goal_label: {"V1": RunResult, "V2": RunResult}}
    """
    header = f"{'Metric':<16}  {'V1':>8}  {'V2':>8}  {'Delta (V2-V1)':>14}"
    sep    = "-" * len(header)

    print("\n" + "=" * len(header))
    print("PROMPT COMPARISON RESULTS")
    print("=" * len(header))

    for goal_label, versions in results.items():
        v1 = versions["V1"]
        v2 = versions["V2"]

        print(f"\n{goal_label}:")
        print(sep)
        print(header)
        print(sep)

        step_delta = v2.steps - v1.steps
        tok_delta  = v2.tokens - v1.tokens

        print(f"  {'steps':<14}  {v1.steps:>8}  {v2.steps:>8}  {step_delta:>+14}")
        print(f"  {'complete':<14}  {_yn(v1.complete):>8}  {_yn(v2.complete):>8}  {'':>14}")
        print(f"  {'extra_tools':<14}  {_yn(v1.extra_tools):>8}  {_yn(v2.extra_tools):>8}  {'':>14}")
        print(f"  {'tokens':<14}  {v1.tokens:>8}  {v2.tokens:>8}  {tok_delta:>+14}")

    print("\n" + "=" * len(header))

    # Summary: count wins per metric
    v1_wins = v2_wins = 0
    for versions in results.values():
        v1, v2 = versions["V1"], versions["V2"]
        if v1.steps < v2.steps:
            v1_wins += 1
        elif v2.steps < v1.steps:
            v2_wins += 1
        if v1.complete and not v2.complete:
            v1_wins += 1
        elif v2.complete and not v1.complete:
            v2_wins += 1
        if not v1.extra_tools and v2.extra_tools:
            v1_wins += 1
        elif not v2.extra_tools and v1.extra_tools:
            v2_wins += 1
        if v1.tokens < v2.tokens:
            v1_wins += 1
        elif v2.tokens < v1.tokens:
            v2_wins += 1

    print(f"\nSUMMARY  V1 wins: {v1_wins}  |  V2 wins: {v2_wins}")
    print("=" * len(header) + "\n")


# ── main ──────────────────────────────────────────────────────────────────────
def main() -> None:
    """Run all goal × prompt combinations and print the comparison table."""
    client = APIClient()

    results: dict[str, dict[str, RunResult]] = {}

    for goal_spec in GOALS:
        print(f"\nRunning {goal_spec.label}: {goal_spec.text[:60]}...")
        results[goal_spec.label] = {}

        for version, builder in [("V1", build_v1), ("V2", build_v2)]:
            print(f"  [{version}] ", end="", flush=True)
            system = builder(goal_spec.text)

            try:
                result = run_once(
                    goal_spec=goal_spec,
                    system=system,
                    client=client,
                    max_steps=6,
                    verbose=True,
                )
            except APIError as exc:
                print(f"[API ERROR] {exc}")
                result = RunResult()

            results[goal_spec.label][version] = result
            print(
                f"  => steps={result.steps}  complete={_yn(result.complete)}"
                f"  extra_tools={_yn(result.extra_tools)}  tokens={result.tokens}"
            )

    print_table(results)


if __name__ == "__main__":
    main()
