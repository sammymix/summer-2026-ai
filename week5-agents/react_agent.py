"""
week5-agents/react_agent.py

Explicit ReAct (Reason + Act) agent — refactored from week3-tools/research_assistant.py.

Key differences from the original:
  - System prompt instructs Claude to always output THOUGHT before ACTION or FINAL.
    This makes reasoning visible and improves decision quality.
  - We use client.complete() (text response) and parse THOUGHT/ACTION/FINAL ourselves,
    instead of relying on the SDK's native tool_use blocks.
  - Each round prints as a numbered step: THOUGHT → ACTION → OBSERVATION, or FINAL.
  - Stuck-loop detection: if Claude calls the same tool with the same argument twice,
    the loop breaks cleanly rather than spinning forever.
  - The user's goal is embedded in the system prompt so Claude can reference it at
    every step, not just the first one.
  - max_steps parameter (default 8) acts as a hard ceiling on the loop.

Same tools as research_assistant.py (minus get_file_size):
    get_current_time, calculate, read_file, word_count

Run from repo root:
    source venv/bin/activate
    python week5-agents/react_agent.py
"""

import ast
import logging
import operator
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# ── import APIClient from week2-streaming ────────────────────────────────────
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))

from modules.api_client import APIClient, APIError  # noqa: E402

logging.basicConfig(level=logging.WARNING)

# ── sandbox config ────────────────────────────────────────────────────────────
SANDBOX_DIR = (Path(__file__).parent.parent / "week3-tools" / "sandbox").resolve()

_HAIKU_MODEL = "claude-haiku-4-5-20251001"

# ── safe AST evaluator (identical to research_assistant.py) ──────────────────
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


# ── tool implementations ──────────────────────────────────────────────────────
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


def ask_human(question: str) -> str:
    """Pause the agent loop and ask the human a clarifying question."""
    print(f"\n[AGENT QUESTION] {question}")
    answer = input("Your answer: ").strip()
    return answer if answer else "No answer provided."


_TOOL_FUNCTIONS: dict[str, callable] = {
    "get_current_time": get_current_time,
    "calculate":        calculate,
    "read_file":        read_file,
    "word_count":       word_count,
    "ask_human":        ask_human,
}

# ── tool reference for the system prompt ─────────────────────────────────────
_TOOL_DOCS = """\
Available tools — call exactly one per response using ACTION: tool_name("argument"):

  get_current_time("America/New_York")  — current date/time in any IANA timezone
  calculate("(3 + 4) * 2")             — safe math: +, -, *, /, **, parentheses
  read_file("notes.txt")               — reads a text file from week3-tools/sandbox/
  word_count("notes.txt")              — counts words and characters in a sandbox FILE (pass a filename, not text)
  ask_human("Which file should I analyze?") — ask the human a clarifying question when the goal is ambiguous or no tool can provide the needed information. Do NOT use if you can answer with available tools.\
"""


# ── system prompt builder ─────────────────────────────────────────────────────
def _build_system_prompt(goal: str) -> str:
    """
    Build the system prompt with the user's goal embedded.

    Embedding the goal means Claude can reference it at any step of the loop,
    not just the first turn — important when a chain of tool calls is long.

    Args:
        goal: The user's original question or task.

    Returns:
        Formatted system prompt string.
    """
    return f"""\
You are a ReAct agent. Your goal: {goal}

Think step by step. Use tools to gather information. When you have enough, give a FINAL answer.

{_TOOL_DOCS}

Structure EVERY response as exactly one of these two formats:

Format A — when you need to use a tool:
THOUGHT: <your reasoning about what to do next>
ACTION: <tool_name>("<argument>")

Format B — when you have enough information to answer:
THOUGHT: <your reasoning about why you have enough information>
FINAL: <your complete answer to the original goal>

Rules:
  - Always include THOUGHT before ACTION or FINAL — never skip it.
  - One ACTION per response. Never request two tools at once.
  - If a tool returns an error, reason about it in THOUGHT and try a different approach.
  - Never invent or assume tool results — only use what OBSERVATION gives you.
  - If the goal has multiple parts (e.g. "What is X, Y, and Z?"), you MUST answer
    every part before switching to Format B. Re-read the goal in your THOUGHT to
    verify all parts are covered before writing FINAL.
  - When you have enough information to answer ALL parts of the goal, switch to
    Format B and give a FINAL answer.
"""


# ── response parser ───────────────────────────────────────────────────────────
# These patterns extract the three labelled sections from Claude's text output.
# DOTALL on THOUGHT lets it span multiple lines before the next label appears.
_THOUGHT_RE    = re.compile(r"THOUGHT:\s*(.+?)(?=\nACTION:|\nFINAL:|$)", re.DOTALL)
_ACTION_RE     = re.compile(r"ACTION:\s*(\w+)\((.+)\)\s*$", re.MULTILINE | re.DOTALL)
_FINAL_RE      = re.compile(r"FINAL:\s*(.+)", re.DOTALL)
_SUFFICIENT_RE = re.compile(r"SUFFICIENT:\s*(yes|no)", re.IGNORECASE)
_MISSING_RE    = re.compile(r"MISSING:\s*(.+?)(?=\nSUGGESTION:|$)", re.DOTALL)
_SUGGESTION_RE = re.compile(r"SUGGESTION:\s*(.+)", re.DOTALL)


def _parse_response(text: str) -> tuple[str | None, str | None, str | None, str | None]:
    """
    Parse a ReAct-format response into its labelled components.

    Args:
        text: Raw text returned by Claude.

    Returns:
        (thought, tool_name, tool_arg, final_answer)
        Format A: thought + tool_name + tool_arg set; final_answer is None.
        Format B: thought + final_answer set; tool_name/tool_arg are None.
        Unparseable: all four are None — triggers graceful degradation.
    """
    thought_match = _THOUGHT_RE.search(text)
    thought = thought_match.group(1).strip() if thought_match else None

    # Check FINAL first — if both labels somehow appear, FINAL wins
    final_match = _FINAL_RE.search(text)
    if final_match:
        return thought, None, None, final_match.group(1).strip()

    action_match = _ACTION_RE.search(text)
    if action_match:
        tool_name = action_match.group(1).strip()
        raw_arg   = action_match.group(2).strip()
        # Strip one layer of surrounding quotes so the tool receives a clean string.
        # Claude will almost always quote the argument; this handles both ' and ".
        if len(raw_arg) >= 2 and raw_arg[0] in ('"', "'") and raw_arg[0] == raw_arg[-1]:
            tool_arg = raw_arg[1:-1]
        else:
            tool_arg = raw_arg
        return thought, tool_name, tool_arg, None

    return None, None, None, None


# ── reflection step ───────────────────────────────────────────────────────────
def reflect_on_observation(
    goal: str,
    step_num: int,
    action_taken: str,
    observation: str,
    steps_remaining: int,
    haiku_client: APIClient,
) -> tuple[str, str, str, dict]:
    """
    Evaluate an observation via a cheap Haiku call before deciding the next action.

    Args:
        goal: The user's original goal.
        step_num: Current loop step number (for context).
        action_taken: The ACTION string that produced this observation.
        observation: The tool result to evaluate.
        steps_remaining: How many steps are left before max_steps is hit.
        haiku_client: Initialised APIClient using the Haiku model.

    Returns:
        (sufficient, missing, suggestion, usage)
        sufficient: 'yes' or 'no'
        missing: what is missing, or 'nothing'
        suggestion: revised next action, or 'continue with plan'
        usage: raw usage dict from the API call
    """
    prompt = (
        f"Goal: {goal}\n"
        f"Action taken: {action_taken}\n"
        f"Observation: {observation}\n"
        f"Steps remaining: {steps_remaining}\n"
        "\n"
        "Evaluate this observation:\n"
        "1. Does it fully answer what the action was meant to find?\n"
        "2. Is anything missing or unclear?\n"
        "3. Should the next step change based on what was found?\n"
        "\n"
        "Reply with:\n"
        "SUFFICIENT: <yes/no>\n"
        "MISSING: <what's missing, or 'nothing'>\n"
        "SUGGESTION: <revised next action if needed, or 'continue with plan'>"
    )
    text, usage = haiku_client.complete(
        system="You are a concise evaluator. Follow the output format exactly.",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=256,
    )
    sufficient_match = _SUFFICIENT_RE.search(text)
    missing_match    = _MISSING_RE.search(text)
    suggestion_match = _SUGGESTION_RE.search(text)

    sufficient = sufficient_match.group(1).lower() if sufficient_match else "yes"
    missing    = missing_match.group(1).strip()    if missing_match    else "nothing"
    suggestion = suggestion_match.group(1).strip() if suggestion_match else "continue with plan"

    return sufficient, missing, suggestion, usage


# ── ReAct loop ────────────────────────────────────────────────────────────────
def run_react_loop(goal: str, client: APIClient, haiku_client: APIClient, max_steps: int = 8) -> None:
    """
    Run the explicit Think → Act → Observe loop for a single user goal.

    Each iteration of the loop is one "step". At each step:
      1. THINK   — call client.complete(); Claude outputs THOUGHT + ACTION or FINAL.
      2. ACT     — we run the tool Claude requested.
      3. OBSERVE — we print the result.
      4. REFLECT — a cheap Haiku call evaluates the observation; injects a hint if insufficient.
      5. LOOP    — go back to step 1 with updated history.

    The loop ends when Claude outputs FINAL, when the same action is repeated
    (stuck-loop), when max_steps is reached, or on graceful format degradation.

    Args:
        goal: The user's original question or task.
        client: Initialised APIClient instance (Sonnet).
        haiku_client: Initialised APIClient instance (Haiku) used for reflection.
        max_steps: Hard ceiling on loop iterations. Defaults to 8.
    """
    if not goal.strip():
        print("[SKIP] Empty goal — nothing to do.")
        return

    # Fresh history per goal — never share state across goals.
    system   = _build_system_prompt(goal)
    history: list[dict] = [{"role": "user", "content": goal}]
    seen_actions: set[tuple[str, str]] = set()  # (tool_name, arg) — stuck-loop detection
    total_in  = 0
    total_out = 0
    haiku_in  = 0
    haiku_out = 0

    for step in range(1, max_steps + 1):
        print(f"\n--- Step {step} ---")

        # ── 1. THINK: send full history to Claude, get structured response ────
        response_text, usage = client.complete(
            system=system,
            messages=history,
            max_tokens=2048,
        )
        total_in  += usage["input_tokens"]
        total_out += usage["output_tokens"]

        thought, tool_name, tool_arg, final_answer = _parse_response(response_text)

        # ── Graceful degradation: response didn't match either format ─────────
        # Rather than crashing, treat the raw response as a FINAL answer.
        # This keeps the CLI usable even if Claude drifts from the format.
        if thought is None and tool_name is None and final_answer is None:
            print("THOUGHT: (response did not match expected format — treating as final)")
            print(f"FINAL: {response_text.strip()}")
            break

        if thought:
            print(f"THOUGHT: {thought}")

        # ── Format B: Claude has enough information — print FINAL and stop ────
        if final_answer is not None:
            print(f"FINAL: {final_answer}")
            break

        # ── Format A: Claude wants to call a tool ────────────────────────────
        print(f'ACTION: {tool_name}("{tool_arg}")')

        # ── Stuck-loop detection ──────────────────────────────────────────────
        # If this exact (tool, argument) pair appeared before, Claude is looping.
        # Break now instead of burning tokens on a repeated call.
        action_key = (tool_name, tool_arg)
        if action_key in seen_actions:
            print("[STUCK] Same action repeated. Stopping.")
            break
        seen_actions.add(action_key)

        # ── 2. ACT: we (not Claude) run the tool Claude chose ────────────────
        fn = _TOOL_FUNCTIONS.get(tool_name)
        if fn is None:
            observation = f"Error: unknown tool '{tool_name}'"
        else:
            observation = fn(tool_arg)

        # ── 3. OBSERVE: print the result ─────────────────────────────────────
        print(f"OBSERVATION: {observation}")

        # ── 4. REFLECT: Haiku evaluates the observation before the next step ──
        action_str = f'{tool_name}("{tool_arg}")'
        sufficient, missing, suggestion, reflect_usage = reflect_on_observation(
            goal=goal,
            step_num=step,
            action_taken=action_str,
            observation=observation,
            steps_remaining=max_steps - step,
            haiku_client=haiku_client,
        )
        haiku_in  += reflect_usage["input_tokens"]
        haiku_out += reflect_usage["output_tokens"]

        inject_context = ""
        if sufficient == "no" and (max_steps - step) > 1:
            print(f"[REFLECT] Observation insufficient: {missing}")
            print(f"          Revising next action: {suggestion}")
            inject_context = f"\n[REFLECT] Note for next step: {suggestion}"
        else:
            print("[REFLECT] Observation confirmed sufficient.")

        history.append({"role": "assistant", "content": response_text})
        obs_content = f"OBSERVATION: {observation}"
        if inject_context:
            obs_content += inject_context
        history.append({"role": "user", "content": obs_content})

        # ── 5. LOOP: return to top, Claude reads updated history and THINKs again

    else:
        # for-loop completed without break — max_steps exhausted
        print(f"\n[MAX STEPS] Reached {max_steps} steps without a FINAL answer.")

    print(f"\n[TOKENS] Sonnet — input={total_in}  output={total_out}  total={total_in + total_out}")
    print(f"[TOKENS] Haiku  — input={haiku_in}  output={haiku_out}  total={haiku_in + haiku_out}")


# ── interactive CLI ───────────────────────────────────────────────────────────
def main() -> None:
    """Run the interactive ReAct agent CLI."""
    client       = APIClient()
    haiku_client = APIClient(model=_HAIKU_MODEL)

    print("ReAct Agent  —  tools: get_current_time, calculate, read_file, word_count")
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
            run_react_loop(goal, client, haiku_client)
        except APIError as exc:
            print(f"[API ERROR] {exc}")
        except Exception as exc:
            print(f"[ERROR] {exc}")

        print()


if __name__ == "__main__":
    main()
