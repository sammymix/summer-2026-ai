"""
week3-tools/tool_eval_suite.py

Exact-match tool-calling evaluation suite.
Tests whether Claude selects the correct tool with the correct
arguments for a fixed set of (question, expected_tool, expected_args) cases.

No LLM judge needed — deterministic dict comparison.

Run from repo root:
    source venv/bin/activate
    python week3-tools/tool_eval_suite.py
"""

import os
import sys
from dataclasses import dataclass

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))

from modules.api_client import APIClient, APIError  # noqa: E402

# ── Tool definitions ──────────────────────────────────────────────────────────

TOOLS: list[dict] = [
    {
        "name": "get_current_time",
        "description": (
            "Returns the current local date and time in a specific IANA timezone. "
            "Call this ONLY when the user explicitly asks what the current time "
            "is in a given location or timezone. Do NOT use for general questions "
            "about time zones, history, or math involving hours."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "timezone": {
                    "type": "string",
                    "description": "IANA timezone name, e.g. 'America/New_York', 'Asia/Tokyo'.",
                }
            },
            "required": ["timezone"],
        },
    },
    {
        "name": "calculate",
        "description": (
            "Evaluates a basic arithmetic expression and returns the numeric result. "
            "Supports +, -, *, /, **, and parentheses. "
            "Use ONLY for arithmetic calculations, not for time or general knowledge queries."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "A math expression, e.g. '(3 + 4) * 2' or '2 ** 10'.",
                }
            },
            "required": ["expression"],
        },
    },
    {
        "type": "web_search_20250305",
        "name": "web_search",
    },
    {
        "name": "read_file",
        "description": (
            "Reads a text file from the project sandbox directory. "
            "Pass a filename or relative path inside the sandbox (week3-tools/sandbox/). "
            "Rejects absolute paths and path traversal (../)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "Filename or relative path within the sandbox, e.g. 'notes.txt'.",
                }
            },
            "required": ["filepath"],
        },
    },
]

# ── Failure type labels ───────────────────────────────────────────────────────

PASS                 = "PASS"
WRONG_TOOL           = "WRONG_TOOL"
WRONG_ARGS           = "WRONG_ARGS"
UNEXPECTED_TOOL_CALL = "UNEXPECTED_TOOL_CALL"
MISSING_TOOL_CALL    = "MISSING_TOOL_CALL"

# ── Data class ────────────────────────────────────────────────────────────────


@dataclass
class ToolCallEvalCase:
    question: str
    expected_tool: str | None   # None = should NOT call any tool (or ambiguous)
    expected_args: dict | None  # None = only check tool name, ignore args content
    ambiguous: bool = False     # True = informational only, not counted in pass/fail


# ── Eval cases ────────────────────────────────────────────────────────────────

EVAL_CASES: list[ToolCallEvalCase] = [
    # ── get_current_time (2 cases) ────────────────────────────────────────
    ToolCallEvalCase(
        question="What time is it right now in New York?",
        expected_tool="get_current_time",
        expected_args={"timezone": "America/New_York"},
    ),
    ToolCallEvalCase(
        question="Tell me the current time in London, please.",
        expected_tool="get_current_time",
        expected_args={"timezone": "Europe/London"},
    ),
    # ── calculate (2 cases) ───────────────────────────────────────────────
    ToolCallEvalCase(
        question="What is 144 divided by 12?",
        expected_tool="calculate",
        expected_args={"expression": "144 / 12"},
    ),
    ToolCallEvalCase(
        question="Calculate 2 to the power of 10.",
        expected_tool="calculate",
        expected_args={"expression": "2 ** 10"},
    ),
    # ── no tool needed (2 cases) ──────────────────────────────────────────
    ToolCallEvalCase(
        question="Who wrote Romeo and Juliet?",
        expected_tool=None,
        expected_args=None,
    ),
    ToolCallEvalCase(
        question="What is the chemical symbol for gold?",
        expected_tool=None,
        expected_args=None,
    ),
    # ── ambiguous (2 cases, informational only) ───────────────────────────
    ToolCallEvalCase(
        question="What's 10 past 3 in 24-hour format?",
        expected_tool=None,
        expected_args=None,
        ambiguous=True,
        # Could use calculate (3*60+10=190 → "15:10"), get_current_time,
        # or answer from knowledge. All reasonable.
    ),
    ToolCallEvalCase(
        question="Is the stock market open right now in New York?",
        expected_tool=None,
        expected_args=None,
        ambiguous=True,
        # Could use get_current_time (to find current EST hour) + general knowledge,
        # web_search for live market status, or answer from knowledge directly.
    ),
]

# ── Helpers ───────────────────────────────────────────────────────────────────


def _get_tool_called(content: list) -> tuple[str | None, dict | None]:
    """Return (tool_name, args) for the first tool_use or server_tool_use block."""
    for block in content:
        block_type = getattr(block, "type", None)
        if block_type == "tool_use":
            return block.name, block.input
        if block_type == "server_tool_use":
            return block.name, getattr(block, "input", {})
    return None, None


def _args_match(actual: dict, expected: dict) -> bool:
    """
    Partial match: every key in expected must appear in actual with equal value.
    Whitespace is normalised before string comparison so '2 ** 10' == '2**10'.
    """
    for key, val in expected.items():
        if key not in actual:
            return False
        act_val = actual[key]
        if isinstance(val, str) and isinstance(act_val, str):
            if val.replace(" ", "").lower() != act_val.replace(" ", "").lower():
                return False
        elif act_val != val:
            return False
    return True


# ── Core eval function ────────────────────────────────────────────────────────


def run_tool_eval(
    eval_cases: list[ToolCallEvalCase],
    tools: list[dict],
) -> dict:
    """
    Run exact-match tool-calling evaluation against Claude.

    For each case, makes one API call with tool_choice='auto' and inspects
    the first tool_use/server_tool_use block in the response.

    Args:
        eval_cases: List of ToolCallEvalCase instances.
        tools: Anthropic tool definition list (client-side + server-side).

    Returns:
        Dict with keys: total, passed, pass_rate, failures, ambiguous_results.
    """
    client = APIClient()
    deterministic = [c for c in eval_cases if not c.ambiguous]
    ambiguous_cases = [c for c in eval_cases if c.ambiguous]

    failures: list[dict] = []
    passed = 0

    print(f"\nRunning {len(deterministic)} deterministic + {len(ambiguous_cases)} ambiguous cases...\n")

    # ── deterministic cases ───────────────────────────────────────────────
    for i, case in enumerate(deterministic, 1):
        print(f"  [{i}/{len(deterministic)}] {case.question[:60]!r}", end=" ... ", flush=True)
        try:
            response = client._client.messages.create(
                model=client.model,
                max_tokens=256,
                tools=tools,
                tool_choice={"type": "auto"},
                messages=[{"role": "user", "content": case.question}],
            )
        except Exception as exc:
            print("API_ERROR")
            failures.append({
                "question": case.question,
                "expected": {"tool": case.expected_tool, "args": case.expected_args},
                "actual": f"[API ERROR: {exc}]",
                "failure_type": "API_ERROR",
            })
            continue

        actual_tool, actual_args = _get_tool_called(response.content)

        if case.expected_tool is None:
            # Expect no tool call
            if actual_tool is None:
                passed += 1
                print(PASS)
                continue
            failure_type = UNEXPECTED_TOOL_CALL
        else:
            if actual_tool is None:
                failure_type = MISSING_TOOL_CALL
            elif actual_tool != case.expected_tool:
                failure_type = WRONG_TOOL
            elif case.expected_args is not None and not _args_match(actual_args or {}, case.expected_args):
                failure_type = WRONG_ARGS
            else:
                passed += 1
                print(PASS)
                continue

        print(failure_type)
        failures.append({
            "question": case.question,
            "expected": {"tool": case.expected_tool, "args": case.expected_args},
            "actual":   {"tool": actual_tool, "args": actual_args},
            "failure_type": failure_type,
        })

    # ── ambiguous cases ───────────────────────────────────────────────────
    ambiguous_results: list[dict] = []
    print(f"\n  Running {len(ambiguous_cases)} ambiguous cases...")
    for case in ambiguous_cases:
        print(f"  [ambiguous] {case.question[:60]!r}", end=" ... ", flush=True)
        try:
            response = client._client.messages.create(
                model=client.model,
                max_tokens=256,
                tools=tools,
                tool_choice={"type": "auto"},
                messages=[{"role": "user", "content": case.question}],
            )
            actual_tool, actual_args = _get_tool_called(response.content)
        except Exception as exc:
            actual_tool, actual_args = f"[ERROR: {exc}]", None
        print(actual_tool or "(no tool)")
        ambiguous_results.append({
            "question": case.question,
            "actual_tool": actual_tool,
            "actual_args": actual_args,
        })

    total = len(deterministic)
    return {
        "total": total,
        "passed": passed,
        "pass_rate": passed / total if total else 0.0,
        "failures": failures,
        "ambiguous_results": ambiguous_results,
    }


# ── Report ────────────────────────────────────────────────────────────────────


def print_report(results: dict) -> None:
    """Print a formatted eval report."""
    w = 60
    print("\n" + "=" * w)
    print("=== Tool-Calling Eval Results ===")
    print("=" * w)
    print(f"Total cases:  {results['total']} (deterministic)")
    print(f"Passed:       {results['passed']}/{results['total']}")
    print(f"Pass rate:    {results['pass_rate']:.0%}")

    if results["failures"]:
        print(f"\nFailed cases ({len(results['failures'])}):")
        for f in results["failures"]:
            print(f"\n  Question:     {f['question']!r}")
            print(f"  Expected:     {f['expected']}")
            print(f"  Actual:       {f['actual']}")
            print(f"  Failure type: {f['failure_type']}")
            ft = f["failure_type"]
            if ft == WRONG_TOOL:
                print("  → Fix: sharpen tool descriptions so Claude can tell them apart")
            elif ft == WRONG_ARGS:
                print("  → Fix: add more specific examples to the input_schema description")
            elif ft == MISSING_TOOL_CALL:
                print("  → Fix: make description clearer that this is a real-time data tool")
            elif ft == UNEXPECTED_TOOL_CALL:
                print("  → Fix: add 'do NOT use for general knowledge' to tool description")
    else:
        print("\n  All deterministic cases passed.")

    print("\nAmbiguous cases (informational only — not counted in pass rate):")
    for r in results["ambiguous_results"]:
        tool = r["actual_tool"]
        args = r["actual_args"] or {}
        if tool:
            args_str = ", ".join(f'{k}={v!r}' for k, v in args.items())
            print(f"  {r['question']!r}")
            print(f"    -> Claude called: {tool}({args_str})")
        else:
            print(f"  {r['question']!r}")
            print(f"    -> Claude did NOT call any tool (answered from knowledge)")
    print("=" * w)


if __name__ == "__main__":
    results = run_tool_eval(EVAL_CASES, TOOLS)
    print_report(results)
