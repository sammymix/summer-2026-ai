"""
modules/tool_assistant.py

Reusable tool implementations, schemas, conversation loop, and structured
extraction helper extracted from week3-tools/ experiments.

Public API:
    SANDBOX_DIR      — Path  default sandbox root (CWD-relative, see note below)
    TOOLS            — list[dict]  Anthropic tool schemas for all 5 tools
    TOOL_FUNCTIONS   — dict[str, callable]  name → function

    get_current_time(timezone)                        → str
    calculate(expression)                             → str  (AST-based, never eval)
    read_file(filepath, sandbox_dir)                  → str  (sandbox-scoped)
    word_count(text)                                  → str
    get_file_size(filepath, sandbox_dir)              → str  (sandbox-scoped)

    _process_tool_use_blocks(content_blocks, tool_functions) → list[dict]
    run_conversation(client, user_message, history,
                     tools, tool_functions, system)   → tuple[str, list[dict]]
    extract_structured(client, text,
                       tool_definition, tool_name)    → dict

No if __name__ == "__main__" block — import-only module.

SANDBOX_DIR note:
    Resolved relative to this file's location (__file__), not CWD.
    Always points to <repo_root>/week3-tools/sandbox regardless of where
    the importing process is run from.
"""

import ast
import logging
import operator
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

logger = logging.getLogger(__name__)

# ── Sandbox configuration ─────────────────────────────────────────────────────

SANDBOX_DIR: Path = Path(__file__).resolve().parent.parent / "week3-tools" / "sandbox"

# ── Safe AST interpreter ──────────────────────────────────────────────────────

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
    (USub only) are permitted. Every other node type raises ValueError.
    No eval(), no compile(), no execution of arbitrary code.

    Args:
        node: An AST node produced by ast.parse(..., mode='eval').

    Returns:
        The numeric result.

    Raises:
        ValueError: If the expression contains disallowed node types,
            disallowed operators, or an exponent exceeding 1000.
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
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and right > 1000:
            raise ValueError(
                f"Exponent {right} exceeds the maximum allowed value of 1000."
            )
        return op_fn(left, right)
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, ast.USub):
            raise ValueError(f"Disallowed unary operator: {type(node.op).__name__}")
        return -_eval_node(node.operand)
    raise ValueError(f"Disallowed node type: {type(node).__name__}")


# ── Tool implementations ──────────────────────────────────────────────────────

def get_current_time(timezone: str) -> str:
    """
    Return the current date and time in the given IANA timezone.

    Args:
        timezone: IANA timezone name, e.g. 'Asia/Tokyo'.

    Returns:
        Formatted string like '2026-06-16 14:32:05 CDT', or an error
        string if the timezone name is not recognised.
    """
    try:
        tz = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, KeyError):
        return f"Error: '{timezone}' is not a recognised IANA timezone name."
    now = datetime.now(tz)
    return now.strftime("%Y-%m-%d %H:%M:%S %Z")


def calculate(expression: str) -> str:
    """
    Safely evaluate a basic math expression without using eval().

    Parses the expression with ast.parse() then walks the AST with
    _eval_node(), which computes the result directly. Only numeric
    constants and safe binary / unary operators are allowed. Exponents
    are capped at 1000 to prevent resource exhaustion.

    Args:
        expression: A math expression string, e.g. '(3 + 4) * 2'.

    Returns:
        The result as a string, or an error string if the expression is
        invalid, contains disallowed constructs, or causes division by zero.
    """
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        result = _eval_node(tree)
        return str(result)
    except ZeroDivisionError:
        return "Error: division by zero"
    except (ValueError, SyntaxError) as exc:
        return f"Error: {exc}"


def read_file(filepath: str, sandbox_dir: Path = SANDBOX_DIR) -> str:
    """
    Read a text file from the sandbox directory.

    Enforces a strict path sandbox using Path.resolve() + is_relative_to():
    any resolved path that escapes sandbox_dir is rejected with an error
    string (never raises). Files larger than 10 KB are also rejected.

    Args:
        filepath: Filename or relative path within the sandbox,
            e.g. 'notes.txt' or 'subdir/data.txt'.
        sandbox_dir: Root directory to confine reads to. Defaults to
            SANDBOX_DIR. Override in tests to pass a tmp_path.

    Returns:
        File contents as a UTF-8 string, or a descriptive error string.
    """
    sandbox_dir = sandbox_dir.resolve()
    try:
        resolved = (sandbox_dir / filepath).resolve()
    except (ValueError, OSError):
        return f"Error: access denied — '{filepath}' is not a valid path."

    if not resolved.is_relative_to(sandbox_dir):
        return (
            f"Error: access denied — '{filepath}' resolves outside the sandbox "
            f"directory. Only files within {sandbox_dir.name}/ may be read."
        )

    if not resolved.exists():
        return f"Error: file not found — '{filepath}' does not exist in the sandbox."

    size = resolved.stat().st_size
    if size > 10_240:
        return (
            f"Error: file too large — '{filepath}' is {size} bytes "
            f"(limit is 10 240 bytes / 10 KB)."
        )

    try:
        return resolved.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"Error: '{filepath}' is not a valid UTF-8 text file (may be binary)."
    except OSError as exc:
        return f"Error: could not read '{filepath}': {exc}"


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


def get_file_size(filepath: str, sandbox_dir: Path = SANDBOX_DIR) -> str:
    """
    Return the size of a file in the sandbox in human-readable format.

    Enforces the same strict path sandbox as read_file: any resolved path
    that escapes sandbox_dir is rejected with an error string (never raises).

    Args:
        filepath: Filename or relative path within the sandbox,
            e.g. 'notes.txt' or 'subdir/data.csv'.
        sandbox_dir: Root directory to confine access to. Defaults to
            SANDBOX_DIR. Override in tests to pass a tmp_path.

    Returns:
        Human-readable size string like '1.2 KB', or a descriptive error
        string if the path is invalid, escapes the sandbox, or does not exist.
    """
    sandbox_dir = sandbox_dir.resolve()
    try:
        resolved = (sandbox_dir / filepath).resolve()
    except (ValueError, OSError):
        return f"Error: access denied — '{filepath}' is not a valid path."

    if not resolved.is_relative_to(sandbox_dir):
        return (
            f"Error: access denied — '{filepath}' resolves outside the sandbox "
            f"directory. Only files within {sandbox_dir.name}/ may be inspected."
        )

    if not resolved.exists():
        return f"Error: file not found — '{filepath}' does not exist in the sandbox."

    if not resolved.is_file():
        return f"Error: '{filepath}' is not a file."

    size_f: float = float(resolved.stat().st_size)
    for unit in ("B", "KB", "MB"):
        if size_f < 1024:
            return f"{int(size_f)} B" if unit == "B" else f"{size_f:.1f} {unit}"
        size_f /= 1024
    return f"{size_f:.1f} GB"


# ── Tool schemas ──────────────────────────────────────────────────────────────

TOOLS: list[dict] = [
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
        "name": "read_file",
        "description": (
            "Reads files from the project sandbox directory only. "
            "Cannot access files outside this directory. "
            "Pass a filename or relative path; absolute paths and path traversal "
            "(../) are rejected. Returns the file contents as a string, or an "
            "error message if the file is missing, too large, or outside the sandbox."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": (
                        "Filename or relative path within the sandbox, "
                        "e.g. 'project_notes.txt' or 'subdir/file.txt'."
                    ),
                }
            },
            "required": ["filepath"],
        },
    },
    {
        "name": "word_count",
        "description": "Returns the word count and character count of the given text.",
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
    {
        "name": "get_file_size",
        "description": (
            "Returns the size of a file in the sandbox directory in human-readable "
            "format (e.g. '1.2 KB'). Use this when the user asks how large a file is. "
            "Pass only a filename or relative path inside the sandbox."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": (
                        "Filename or relative path within the sandbox, "
                        "e.g. 'notes.txt' or 'subdir/data.csv'."
                    ),
                }
            },
            "required": ["filepath"],
        },
    },
]

TOOL_FUNCTIONS: dict[str, callable] = {
    "get_current_time": get_current_time,
    "calculate": calculate,
    "read_file": read_file,
    "word_count": word_count,
    "get_file_size": get_file_size,
}

# ── Tool-response processing (pure logic, testable without API calls) ─────────


def _process_tool_use_blocks(
    content_blocks: list,
    tool_functions: dict[str, callable],
) -> list[dict]:
    """
    Execute every tool_use block in content_blocks and return the results.

    Pure logic — no API calls, no history shaping. Filters content_blocks
    for items with .type == "tool_use", calls the matching function from
    tool_functions for each, and returns one tool_result dict per call.
    Callers are responsible for wrapping the output in history turns.

    Testable without a real APIClient: pass a list of SimpleNamespace (or
    any objects) with .type, .name, .id, and .input attributes.

    Args:
        content_blocks: Content blocks from a Claude response (response.content).
            Blocks where .type != "tool_use" are silently skipped.
        tool_functions: Mapping from tool name to Python callable.
            Each callable is invoked with **block.input.

    Returns:
        List of tool_result content dicts, one per tool_use block:
            [{"type": "tool_result", "tool_use_id": ..., "content": ...}, ...]
        Ready to embed in a {"role": "user", "content": <this list>} turn.
    """
    tool_results: list[dict] = []

    for block in content_blocks:
        if block.type != "tool_use":
            continue
        fn = tool_functions.get(block.name)
        if fn is None:
            result_str = f"Error: unknown tool '{block.name}'"
        else:
            logger.debug("tool_call name=%s input=%r", block.name, block.input)
            result_str = fn(**block.input)
            logger.debug("tool_result name=%s result=%r", block.name, result_str)

        tool_results.append({
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": result_str,
        })

    return tool_results


# ── Conversation loop ─────────────────────────────────────────────────────────


def run_conversation(
    client,
    user_message: str,
    history: list[dict],
    tools: list[dict],
    tool_functions: dict[str, callable],
    system: str | None = None,
) -> tuple[str, list[dict]]:
    """
    Run a tool-use conversation loop until Claude stops calling tools.

    Appends user_message to a copy of history, then loops: calls the API,
    checks stop_reason, executes any tool_use blocks via
    _process_tool_use_blocks, assembles the resulting history turns, and
    repeats until stop_reason != "tool_use". The input history is never
    mutated.

    Handles zero, one, or many tool_use blocks per response. When Claude
    returns multiple tool_use blocks in one turn, all are executed and their
    results are sent back in a single user message with multiple tool_result
    blocks — as required by the Anthropic API.

    Args:
        client: Initialised APIClient instance (duck-typed; needs
            .complete_with_tools()).
        user_message: The new user turn to process.
        history: Prior conversation turns. Not mutated; a copy is made
            internally.
        tools: List of Anthropic tool definition dicts.
        tool_functions: Mapping from tool name to Python callable.
            Each callable is invoked with **block.input from Claude.
        system: Optional system prompt string passed to every API call.

    Returns:
        A tuple of (final_text, updated_history) where:
            final_text      = Claude's last text response after all tool rounds.
            updated_history = history + all new turns from this conversation.
    """
    working_history = list(history) + [{"role": "user", "content": user_message}]
    api_call = 0

    while True:
        api_call += 1
        logger.debug("api_call #%d history_len=%d", api_call, len(working_history))

        response = client.complete_with_tools(
            messages=working_history,
            tools=tools,
            system=system,
        )

        logger.debug(
            "response stop_reason=%s input=%d output=%d",
            response.stop_reason,
            response.usage.input_tokens,
            response.usage.output_tokens,
        )

        if response.stop_reason != "tool_use":
            working_history.append(
                {"role": "assistant", "content": response.content}
            )
            final_text = next(
                (b.text for b in response.content if hasattr(b, "text")),
                "(no text)",
            )
            return final_text, working_history

        tool_results = _process_tool_use_blocks(response.content, tool_functions)
        working_history.append({"role": "assistant", "content": response.content})
        working_history.append({"role": "user", "content": tool_results})


# ── Structured extraction ─────────────────────────────────────────────────────


def extract_structured(
    client,
    text: str,
    tool_definition: dict,
    tool_name: str,
) -> dict:
    """
    Force Claude to extract structured data from text using a named tool.

    Sends text as a single user message with tool_choice forcing the named
    tool. Returns the tool input dict directly — the SDK already parses it,
    so no json.loads is needed.

    Args:
        client: Initialised APIClient instance (duck-typed; needs
            .complete_with_tools()).
        text: Free-form text to extract information from.
        tool_definition: Tool dict with name, description, and input_schema.
        tool_name: Must match tool_definition["name"]. Passed to tool_choice.

    Returns:
        The extracted data as a Python dict (response.content[0].input).

    Raises:
        RuntimeError: If stop_reason != "tool_use". When tool_choice forces a
            specific tool this should never happen — it signals an API contract
            violation.
        RuntimeError: If the first content block lacks an 'input' attribute.
        APIError: On unrecoverable API failure after retries.
    """
    response = client.complete_with_tools(
        messages=[{"role": "user", "content": text}],
        tools=[tool_definition],
        tool_choice={"type": "tool", "name": tool_name},
    )

    if response.stop_reason != "tool_use":
        raise RuntimeError(
            f"Expected stop_reason='tool_use' but got {response.stop_reason!r}. "
            f"tool_choice forced {tool_name!r} — this should never happen."
        )

    u = response.usage
    logger.info(
        "extract_structured tool=%s input=%d output=%d total=%d",
        tool_name,
        u.input_tokens,
        u.output_tokens,
        u.input_tokens + u.output_tokens,
    )

    if not response.content or not hasattr(response.content[0], "input"):
        raise RuntimeError(
            f"Expected a tool_use content block from {tool_name!r} but got: "
            f"{response.content!r}"
        )
    return response.content[0].input
