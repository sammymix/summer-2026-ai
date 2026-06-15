"""
week3-tools/multi_tool_demo.py

Demonstrates three tool_choice modes using three tools:
  - get_current_time  (reused from tool_loop_demo.py)
  - calculate         (safe AST-based math evaluator)
  - word_count        (word + character counter)

Demos:
  demo_default_tool_choice()  — tool_choice=auto, Claude picks word_count
  demo_forced_tool_choice()   — tool_choice=tool (calculate), irrelevant question
  demo_no_tools_needed()      — tool_choice=auto, Claude answers without tools

Run from repo root:
    source venv/bin/activate
    python week3-tools/multi_tool_demo.py
"""

import ast
import logging
import operator
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

# ── import APIClient from week2-streaming ────────────────────────────────────
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))

from modules.api_client import APIClient, APIError  # noqa: E402

logging.basicConfig(level=logging.WARNING)

# ── tool schemas ─────────────────────────────────────────────────────────────
TOOLS = [
    {
        "name": "get_current_time",
        "description": (
            "Returns the current local date and time in a specific timezone. "
            "Call this tool ONLY when the user explicitly asks what the current "
            "time is in a given location or timezone."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "timezone": {
                    "type": "string",
                    "description": "IANA timezone name, e.g. 'America/Chicago', 'Asia/Tokyo'.",
                }
            },
            "required": ["timezone"],
        },
    },
    {
        "name": "calculate",
        "description": (
            "Evaluates a basic math expression and returns the result. "
            "Supports +, -, *, /, **, and parentheses. "
            "Use this for arithmetic calculations."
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
        "name": "word_count",
        "description": (
            "Returns the word count and character count of the given text."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "The text to analyse.",
                }
            },
            "required": ["text"],
        },
    },
]

SYSTEM = (
    "You are a helpful assistant with access to tools for telling the time, "
    "evaluating math expressions, and counting words in text."
)

# ── safe AST interpreter ─────────────────────────────────────────────────────
_BINOPS: dict = {
    ast.Add:  operator.add,
    ast.Sub:  operator.sub,
    ast.Mult: operator.mul,
    ast.Div:  operator.truediv,
    ast.Pow:  operator.pow,
}


def _eval_node(node: ast.AST) -> int | float:
    """
    Recursively evaluate a parsed AST node.

    Only ast.Expression, ast.Constant (numeric), ast.BinOp, and ast.UnaryOp
    (USub only) are permitted. Every other node type raises ValueError —
    no eval(), no compile(), no execution of arbitrary code.

    Args:
        node: An AST node produced by ast.parse(..., mode='eval').

    Returns:
        The numeric result.

    Raises:
        ValueError: If the expression contains disallowed node types or operators.
    """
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
        return op_fn(_eval_node(node.left), _eval_node(node.right))
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, ast.USub):
            raise ValueError(f"Disallowed unary operator: {type(node.op).__name__}")
        return -_eval_node(node.operand)
    raise ValueError(f"Disallowed node type: {type(node).__name__}")


# ── tool implementations ─────────────────────────────────────────────────────
def get_current_time(timezone: str) -> str:
    """
    Return the current date and time in the given IANA timezone.

    Args:
        timezone: IANA timezone name, e.g. 'Asia/Tokyo'.

    Returns:
        Formatted string like '2026-06-16 14:32:05 JST'.
    """
    tz = ZoneInfo(timezone)
    now = datetime.now(tz)
    return now.strftime("%Y-%m-%d %H:%M:%S %Z")


def calculate(expression: str) -> str:
    """
    Safely evaluate a basic math expression without using eval().

    Parses the expression with ast.parse() then walks the AST with _eval_node(),
    which computes the result directly. No eval(), no compile(), no execution
    of arbitrary code — only numeric constants and safe operators are allowed.

    Supports +, -, *, /, **, and parentheses.

    Args:
        expression: A math expression string, e.g. '(3 + 4) * 2'.

    Returns:
        The result as a string, or an error message if the expression is invalid.
    """
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        result = _eval_node(tree)
        return str(result)
    except ZeroDivisionError:
        return "Error: division by zero"
    except (ValueError, SyntaxError) as exc:
        return f"Error: {exc}"


def word_count(text: str) -> str:
    """
    Count words and characters in the given text.

    Args:
        text: The text to analyse.

    Returns:
        String in the format "X words, Y characters".
    """
    words = len(text.split())
    chars = len(text)
    return f"{words} words, {chars} characters"


def dispatch_tool(name: str, tool_input: dict) -> str:
    """
    Route a tool call by name to its Python implementation.

    Args:
        name: Tool name as returned by Claude.
        tool_input: Arguments dict as returned by Claude.

    Returns:
        Tool output as a plain string.

    Raises:
        ValueError: If the tool name is unknown.
    """
    if name == "get_current_time":
        return get_current_time(**tool_input)
    if name == "calculate":
        return calculate(**tool_input)
    if name == "word_count":
        return word_count(**tool_input)
    raise ValueError(f"Unknown tool: {name!r}")


# ── shared tool-loop helper ───────────────────────────────────────────────────
def _run_with_tool_choice(
    question: str,
    client: APIClient,
    tool_choice: dict,
    label: str,
) -> None:
    """
    Run one question through the tool-use loop with a specific tool_choice.

    Prints labelled steps and token usage.

    Args:
        question: The user's question string.
        client: Initialised APIClient instance.
        tool_choice: Anthropic tool_choice dict, e.g. {"type": "auto"}.
        label: Short label printed at the start of the demo block.
    """
    print(f"\n{'=' * 60}")
    print(f"[DEMO] {label}")
    print(f"[TOOL CHOICE] {tool_choice}")
    print(f"[USER MESSAGE] {question}")

    messages: list[dict] = [{"role": "user", "content": question}]

    response1 = client._client.messages.create(
        model=client.model,
        max_tokens=1024,
        system=SYSTEM,
        tools=TOOLS,
        tool_choice=tool_choice,
        messages=messages,
    )

    u1_in = response1.usage.input_tokens
    u1_out = response1.usage.output_tokens

    # ── No tool call: print direct answer and return ─────────────────────────
    if response1.stop_reason != "tool_use":
        text = next(
            (block.text for block in response1.content if hasattr(block, "text")),
            "(no text)",
        )
        print(f"[CLAUDE DIRECT RESPONSE] {text}")
        print(f"\n[TOKEN USAGE] input={u1_in}  output={u1_out}  total={u1_in + u1_out}")
        return

    # ── Tool call: extract, execute, and send the result back ────────────────
    tool_block = next(b for b in response1.content if b.type == "tool_use")
    tool_name = tool_block.name
    tool_input = tool_block.input
    tool_use_id = tool_block.id

    print(f"[CLAUDE RESPONSE - TOOL USE] {tool_name}({tool_input})")

    tool_result = dispatch_tool(tool_name, tool_input)
    print(f"[TOOL EXECUTION] {tool_name} → {tool_result!r}")

    messages.append({"role": "assistant", "content": response1.content})
    messages.append({
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": tool_use_id,
                "content": tool_result,
            }
        ],
    })

    print(f"[TOOL RESULT SENT] id={tool_use_id}  value={tool_result!r}")

    response2 = client._client.messages.create(
        model=client.model,
        max_tokens=1024,
        system=SYSTEM,
        tools=TOOLS,
        tool_choice=tool_choice,
        messages=messages,
    )

    u2_in = response2.usage.input_tokens
    u2_out = response2.usage.output_tokens

    final_text = next(
        (block.text for block in response2.content if hasattr(block, "text")),
        "(no text)",
    )
    print(f"[CLAUDE FINAL RESPONSE] {final_text}")
    print(
        f"\n[TOKEN USAGE]"
        f"  call1=(in={u1_in}, out={u1_out})"
        f"  call2=(in={u2_in}, out={u2_out})"
        f"  total=(in={u1_in + u2_in}, out={u1_out + u2_out})"
    )


# ── demo functions ────────────────────────────────────────────────────────────
def demo_default_tool_choice(client: APIClient) -> None:
    """
    tool_choice=auto — Claude decides to call word_count.

    The question is clearly about word counting, so Claude should
    select word_count without being told which tool to use.
    """
    _run_with_tool_choice(
        question="How many words are in the sentence: 'The quick brown fox jumps'?",
        client=client,
        tool_choice={"type": "auto"},
        label="DEFAULT tool_choice (auto) — Claude should pick word_count",
    )


def demo_forced_tool_choice(client: APIClient) -> None:
    """
    tool_choice={"type": "tool", "name": "calculate"} — Claude is forced to
    call calculate even though the question has nothing to do with math.

    Demonstrates what Claude does when constrained to an irrelevant tool:
    it will likely pass a placeholder or empty expression and explain the
    situation in its final response.
    """
    _run_with_tool_choice(
        question="What's the weather like?",
        client=client,
        tool_choice={"type": "tool", "name": "calculate"},
        label="FORCED tool_choice (calculate) — irrelevant question, forced tool",
    )


def demo_no_tools_needed(client: APIClient) -> None:
    """
    tool_choice=auto — Claude answers from its own knowledge, no tool call.

    A pure knowledge question about recursion should not trigger any tool.
    """
    _run_with_tool_choice(
        question="Explain what recursion is in one sentence.",
        client=client,
        tool_choice={"type": "auto"},
        label="NO TOOLS NEEDED (auto) — pure knowledge question",
    )


# ── entry point ──────────────────────────────────────────────────────────────
def main() -> None:
    """Run all three tool_choice demos."""
    client = APIClient()

    demos = [
        demo_default_tool_choice,
        demo_forced_tool_choice,
        demo_no_tools_needed,
    ]

    for demo in demos:
        try:
            demo(client)
        except APIError as exc:
            print(f"[API ERROR] {exc}")
        except Exception as exc:
            print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
