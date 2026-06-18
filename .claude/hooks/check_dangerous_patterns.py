#!/usr/bin/env python3
"""
PreToolUse hook: block dangerous Python patterns in week3-tools/.

Fires before Write and Edit tool calls. Exits 2 (intentional block) if a
forbidden pattern is detected in a week3-tools/**/*.py file; exits 0 otherwise.
"""

import json
import re
import sys
from pathlib import Path

# Patterns to block, with the display name and a compiled regex.
# Word boundary on the left so "evaluate" does not trigger "eval".
# The opening parenthesis / double-underscore anchors the right side.
FORBIDDEN = [
    ("eval(",         re.compile(r"\beval\s*\(")),
    ("exec(",         re.compile(r"\bexec\s*\(")),
    ("compile(",      re.compile(r"\bcompile\s*\(")),
    ("__import__",    re.compile(r"\b__import__\b")),
    ("os.system(",    re.compile(r"\bos\.system\s*\(")),
    # subprocess.call(..., shell=True) — match the call then look for shell=True anywhere after
    ("subprocess.call( with shell=True",
                      re.compile(r"\bsubprocess\.call\s*\((?:[^)]*,\s*shell\s*=\s*True)")),
]

WEEK3_ROOT = Path("week3-tools")


def is_week3_py(file_path: str) -> bool:
    """Return True if the path is a .py file inside week3-tools/."""
    try:
        p = Path(file_path)
        # Match on the parts of the path, not just the suffix, so we don't
        # accidentally match week3-tools in a parent directory.
        parts = p.parts
        for i, part in enumerate(parts):
            if part == "week3-tools":
                # Must end in .py
                return p.suffix == ".py"
        return False
    except Exception:
        return False


def extract_content(tool_name: str, tool_input: dict) -> str:
    """Return the text being written/inserted for Write or Edit."""
    if tool_name == "Write":
        return tool_input.get("content", "")
    if tool_name == "Edit":
        # Only the new content matters; old_string is being removed.
        return tool_input.get("new_string", "")
    return ""


def main() -> None:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        # Malformed input — don't block, let Claude Code handle it.
        sys.exit(0)

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {})
    file_path = tool_input.get("file_path", "")

    # Only care about Write and Edit targeting week3-tools/**/*.py
    if tool_name not in ("Write", "Edit") or not is_week3_py(file_path):
        sys.exit(0)

    content = extract_content(tool_name, tool_input)

    for display_name, pattern in FORBIDDEN:
        if pattern.search(content):
            print(
                f"BLOCKED: pattern '{display_name}' found in {file_path}. "
                "This pattern is forbidden in week3-tools/ per CLAUDE.md security rules.",
                file=sys.stderr,
            )
            sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
