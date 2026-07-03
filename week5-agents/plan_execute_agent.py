"""
week5-agents/plan_execute_agent.py

Plan-and-Execute agent — a two-phase alternative to the ReAct loop.

How it differs from ReAct (react_agent.py):
  ReAct:          one long loop — Claude reasons AND acts in every round.
  Plan-Execute:   two separate phases —
                    Phase 1: Claude PLANS (no tools, pure reasoning).
                    Phase 2: We execute the plan step by step, one API call per step.

Why this matters for learning:
  - Planning separately from acting forces Claude to think ahead.
  - Easier to audit: you can inspect the plan before any tool is called.
  - More predictable token usage: N steps = N+1 API calls (1 plan + N executions).
  - Tradeoff: the plan is fixed upfront — it can't adapt mid-execution like ReAct can.

Same 4 tools as react_agent.py:
    get_current_time, calculate, read_file, word_count

Run from repo root:
    source venv/bin/activate
    python week5-agents/plan_execute_agent.py
"""

# ── Standard library imports ──────────────────────────────────────────────────
# These come with Python — no pip install needed.
import ast           # safe math evaluation (same as react_agent.py)
import logging
import operator      # +, -, *, / functions used by the safe evaluator
import os
import re            # regex for parsing Claude's numbered plan
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# ── Import APIClient from week2-streaming ─────────────────────────────────────
# APIClient lives in week2-streaming/modules/api_client.py.
# We add that directory to sys.path so Python can find it.
# os.path.abspath(__file__) gives the absolute path to THIS file.
# Two dirname() calls walk up two levels: week5-agents/ → repo root.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))

from modules.api_client import APIClient, APIError  # noqa: E402

# Suppress verbose SDK log lines — WARNING+ only.
logging.basicConfig(level=logging.WARNING)


# ═══════════════════════════════════════════════════════════════════════════════
# TOOL IMPLEMENTATIONS
# ═══════════════════════════════════════════════════════════════════════════════
# These are the exact same tools from react_agent.py.
# Tool functions MUST return error strings (not raise exceptions) — Claude
# needs to read the error message as a tool result so it can reason about it.

# Sandbox: file tools are locked to this directory for security.
# Path.resolve() + is_relative_to() prevents path traversal (e.g. ../../etc/passwd).
SANDBOX_DIR = (Path(__file__).parent.parent / "week3-tools" / "sandbox").resolve()

# Safe math evaluator — walks the AST instead of calling eval().
# eval() would execute arbitrary Python code, which is a security hole.
_BINOPS: dict = {
    ast.Add:  operator.add,
    ast.Sub:  operator.sub,
    ast.Mult: operator.mul,
    ast.Div:  operator.truediv,
    ast.Pow:  operator.pow,
}


def _eval_node(node: ast.AST) -> int | float:
    """Recursively evaluate a safe AST node — no eval()."""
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
            raise ValueError(f"Exponent {right} exceeds the maximum allowed value of 1000.")
        return op_fn(left, right)
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, ast.USub):
            raise ValueError(f"Disallowed unary operator: {type(node.op).__name__}")
        return -_eval_node(node.operand)
    raise ValueError(f"Disallowed node type: {type(node).__name__}")


def get_current_time(timezone: str) -> str:
    """Return the current time in the given IANA timezone (e.g. 'America/Chicago')."""
    try:
        tz = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, KeyError):
        return f"Error: '{timezone}' is not a recognised IANA timezone name."
    return datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S %Z")


def calculate(expression: str) -> str:
    """Evaluate a simple math expression safely (no eval)."""
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        result = _eval_node(tree)
        return str(result)
    except ZeroDivisionError:
        return "Error: division by zero"
    except (ValueError, SyntaxError) as exc:
        return f"Error: {exc}"


def read_file(filepath: str) -> str:
    """Read a UTF-8 text file from the sandbox directory."""
    try:
        resolved = (SANDBOX_DIR / filepath).resolve()
    except (ValueError, OSError):
        return f"Error: access denied — '{filepath}' is not a valid path."
    if not resolved.is_relative_to(SANDBOX_DIR):
        return f"Error: access denied — '{filepath}' resolves outside the sandbox."
    if not resolved.exists():
        return f"Error: file not found — '{filepath}' does not exist in the sandbox."
    size = resolved.stat().st_size
    if size > 10_240:
        return f"Error: file too large — '{filepath}' is {size} bytes (limit 10 KB)."
    try:
        return resolved.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"Error: '{filepath}' is not a valid UTF-8 text file."
    except OSError as exc:
        return f"Error: could not read '{filepath}': {exc}"


def word_count(filepath: str) -> str:
    """Count words and characters in a sandbox file."""
    content = read_file(filepath)
    if content.startswith("Error:"):
        return content
    return f"{len(content.split())} words, {len(content)} characters"


# Map tool names (strings) to their Python functions.
# The planner sends Claude tool names as text; we look them up here at execution time.
_TOOL_FUNCTIONS: dict[str, callable] = {
    "get_current_time": get_current_time,
    "calculate":        calculate,
    "read_file":        read_file,
    "word_count":       word_count,
}

# Human-readable tool descriptions injected into the planning system prompt.
# Claude uses this to decide WHICH tool to call in each plan step.
_TOOL_NAMES_AND_DESCRIPTIONS = """\
  get_current_time("America/New_York")  — current date/time in any IANA timezone
  calculate("(3 + 4) * 2")             — safe math: +, -, *, /, **, parentheses
  read_file("notes.txt")               — reads a text file from week3-tools/sandbox/
  word_count("notes.txt")              — counts words and characters in a sandbox file"""


# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 1 — PLANNING
# ═══════════════════════════════════════════════════════════════════════════════
# One API call. Claude receives the goal and tool descriptions, and outputs a
# numbered plan. No tools are called during planning — this is pure reasoning.
#
# Why separate planning from execution?
#   - You can inspect and even edit the plan before running it.
#   - Planning lets Claude "think ahead" rather than deciding one step at a time.
#   - Tradeoff: the plan is fixed. If step 2 fails, steps 3-N can't adapt.

_PLANNING_SYSTEM = """\
You are a planning agent. Given a goal, output a numbered step-by-step plan \
to achieve it using these available tools:
{tool_names_and_descriptions}

Output ONLY the plan as a numbered list. No explanation.
Each step should be one concrete action.
Maximum 6 steps.

Example:
1. word_count('notes.txt') — count words in the file
2. calculate('41 * 0.18') — compute 18%
3. SYNTHESIZE — combine results into final answer"""


def plan_goal(goal: str, client: APIClient) -> tuple[list[str], dict]:
    """
    Phase 1: ask Claude to produce a numbered plan for the goal.

    This is a single API call with no tool definitions — Claude outputs
    a plain numbered list that we parse into a Python list of strings.

    Args:
        goal:   The user's original question or task.
        client: Initialised APIClient instance.

    Returns:
        A tuple of (steps, usage) where:
          steps: list of step strings, e.g. ["calculate('3*4')", "SYNTHESIZE"]
          usage: token usage dict from APIClient
    """
    system = _PLANNING_SYSTEM.format(
        tool_names_and_descriptions=_TOOL_NAMES_AND_DESCRIPTIONS
    )

    # Fresh single-turn message — planning never needs history.
    messages = [{"role": "user", "content": f"Goal: {goal}"}]

    response_text, usage = client.complete(
        system=system,
        messages=messages,
        max_tokens=512,   # Plans are short — 512 tokens is plenty
    )

    # Parse the numbered list.
    # re.MULTILINE makes ^ match at the start of each line (not just the string).
    # Pattern: optional whitespace, a digit, a period or ), optional whitespace, then the step text.
    steps: list[str] = []
    for match in re.finditer(r"^\s*\d+[\.\)]\s*(.+)$", response_text, re.MULTILINE):
        step = match.group(1).strip()
        if step:
            steps.append(step)

    # Fallback: if parsing finds nothing, treat the whole response as one step.
    # This keeps the agent running even if Claude ignores the format instruction.
    if not steps:
        steps = [response_text.strip()]

    return steps, usage


# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 2 — EXECUTION
# ═══════════════════════════════════════════════════════════════════════════════
# One API call per step. Each call tells Claude:
#   - The original goal (context)
#   - Which step to execute right now
#   - All observations collected so far (from previous steps)
#
# Claude responds with either:
#   ACTION: tool_name("argument")  — we run the tool and collect the result
#   plain text                     — we treat it as a direct observation
#
# The SYNTHESIZE step (or the last step) asks Claude to combine all
# observations into a final human-readable answer.

_EXECUTION_SYSTEM = """\
You are an execution agent working through a plan step by step.

Original goal: {goal}

Available tools (call exactly one if needed):
{tool_names_and_descriptions}

Observations collected so far:
{observations_block}

Your job: execute the following step and return the result.

If the step requires a tool, respond with EXACTLY:
ACTION: tool_name("argument")

If the step is SYNTHESIZE or asks you to combine results, write a clear,
complete answer to the original goal using the observations above.
Do NOT use a tool for SYNTHESIZE steps — just write the answer directly.

If no tool is needed (the step is a reasoning or synthesis step), just
write your answer directly."""


# Regex to extract tool name and argument from Claude's ACTION line.
# Example match: ACTION: calculate("3 * 4")
#   group(1) = "calculate"
#   group(2) = "3 * 4"
_ACTION_RE = re.compile(r"ACTION:\s*(\w+)\((.+)\)\s*$", re.MULTILINE | re.DOTALL)


def execute_step(
    step: str,
    goal: str,
    observations: list[str],
    client: APIClient,
) -> tuple[str, dict]:
    """
    Phase 2: execute a single plan step and return the observation.

    Makes one API call. If Claude requests a tool, runs it and returns the
    tool output as the observation. Otherwise returns Claude's text directly.

    Args:
        step:         The plan step string (e.g. "calculate('3*4')" or "SYNTHESIZE")
        goal:         The original user goal (for context in the system prompt)
        observations: List of observations from all previous steps
        client:       Initialised APIClient instance.

    Returns:
        A tuple of (observation, usage) where:
          observation: string result of this step (tool output or Claude's text)
          usage:       token usage dict from APIClient
    """
    # Format the observations list for the system prompt.
    # If no observations yet (first step), say so explicitly.
    if observations:
        obs_lines = "\n".join(
            f"  Step {i + 1}: {obs}" for i, obs in enumerate(observations)
        )
    else:
        obs_lines = "  (none yet — this is the first step)"

    system = _EXECUTION_SYSTEM.format(
        goal=goal,
        tool_names_and_descriptions=_TOOL_NAMES_AND_DESCRIPTIONS,
        observations_block=obs_lines,
    )

    # Each execution step is a fresh single-turn call.
    # We do NOT pass history between steps — the observations list IS the context.
    # This is the key architectural difference from ReAct: state lives in
    # observations[], not in a growing message history.
    messages = [{"role": "user", "content": f"Execute this step: {step}"}]

    response_text, usage = client.complete(
        system=system,
        messages=messages,
        max_tokens=1024,
    )

    # Check if Claude returned an ACTION line.
    action_match = _ACTION_RE.search(response_text)
    if action_match:
        tool_name = action_match.group(1).strip()
        raw_arg   = action_match.group(2).strip()
        # Strip one layer of surrounding quotes so the tool gets a clean string.
        if len(raw_arg) >= 2 and raw_arg[0] in ('"', "'") and raw_arg[0] == raw_arg[-1]:
            tool_arg = raw_arg[1:-1]
        else:
            tool_arg = raw_arg

        fn = _TOOL_FUNCTIONS.get(tool_name)
        if fn is None:
            # Unknown tool name — return an error string so Claude (next step) can see it.
            observation = f"Error: unknown tool '{tool_name}'"
        else:
            observation = fn(tool_arg)
    else:
        # No ACTION line — Claude's text IS the observation (e.g. for SYNTHESIZE steps).
        observation = response_text.strip()

    return observation, usage


# ═══════════════════════════════════════════════════════════════════════════════
# ORCHESTRATOR — run()
# ═══════════════════════════════════════════════════════════════════════════════
# This ties Phase 1 and Phase 2 together.
# It also handles the "fix from Day 1": history is NEVER shared between goals.
# Each call to run() starts with a clean slate — no bleed-over between sessions.

def run(goal: str, client: APIClient) -> str:
    """
    Run the full Plan-Execute cycle for a single goal.

    Phase 1: plan_goal()        — one API call → list of steps
    Phase 2: execute_step() x N — one API call per step

    Args:
        goal:   The user's original question or task.
        client: Initialised APIClient instance.

    Returns:
        The final synthesized answer as a string.
    """
    if not goal.strip():
        return "[SKIP] Empty goal — nothing to do."

    # ── Accumulators reset per goal — no shared state across run() calls ───────
    total_in  = 0
    total_out = 0
    observations: list[str] = []   # collects one observation per executed step
    final_answer = ""

    # ── PHASE 1: PLANNING ──────────────────────────────────────────────────────
    print("\nPlanning…")
    steps, plan_usage = plan_goal(goal, client)
    total_in  += plan_usage["input_tokens"]
    total_out += plan_usage["output_tokens"]

    # Print the plan so the user can inspect it before execution begins.
    print("\n=== PLAN ===")
    for i, step in enumerate(steps, 1):
        print(f"{i}. {step}")
    print("===========\n")

    # ── PHASE 2: EXECUTION ─────────────────────────────────────────────────────
    # is_last_step is True for the final step, which triggers synthesis even
    # if the step text doesn't explicitly say "SYNTHESIZE".
    for i, step in enumerate(steps, 1):
        is_last_step = (i == len(steps))

        # Detect SYNTHESIZE steps by name — case-insensitive.
        is_synthesize = "SYNTHESIZE" in step.upper()

        print(f"--- Executing Step {i}: {step} ---")

        observation, step_usage = execute_step(
            step=step,
            goal=goal,
            observations=observations,
            client=client,
        )
        total_in  += step_usage["input_tokens"]
        total_out += step_usage["output_tokens"]

        print(f"OBSERVATION: {observation}\n")
        observations.append(observation)

        # The last observation (from SYNTHESIZE or the final step) is the answer.
        if is_synthesize or is_last_step:
            final_answer = observation

    # ── SUMMARY ───────────────────────────────────────────────────────────────
    step_count = len(steps)
    api_calls  = step_count + 1   # +1 for the planning call
    print(f"[STEPS] {step_count} plan steps  |  {api_calls} total API calls")
    print(f"[TOKENS] input={total_in}  output={total_out}  total={total_in + total_out}")

    return final_answer


# ═══════════════════════════════════════════════════════════════════════════════
# INTERACTIVE CLI
# ═══════════════════════════════════════════════════════════════════════════════
# Standard Python entry-point pattern. The if __name__ == "__main__" guard
# ensures this block only runs when the script is executed directly, not when
# it's imported as a module (which would make it untestable).

def main() -> None:
    """Run the interactive Plan-Execute agent CLI."""
    # APIClient reads ANTHROPIC_API_KEY from the environment.
    # It will raise RuntimeError at startup if the key is missing.
    client = APIClient()

    print("Plan-Execute Agent  —  tools: get_current_time, calculate, read_file, word_count")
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
            answer = run(goal, client)
            print(f"\n=== FINAL ANSWER ===\n{answer}\n====================\n")
        except APIError as exc:
            print(f"[API ERROR] {exc}")
        except Exception as exc:
            print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
