#!/usr/bin/env python3
"""
PreToolUse hook: block dangerous Python patterns in guarded paths.

Guarded paths:
  - week3-tools/**/*.py  — sandboxed tool implementations
  - modules/tool_assistant.py  — top-level shared module with calculate(),
      which evaluates user-supplied expressions; same attack surface as
      week3-tools/ but lives outside it, so it is listed explicitly rather
      than broadening the glob to all of modules/.

Fires before Write and Edit tool calls. Exits 2 (intentional block) if a
forbidden pattern is detected in a guarded file; exits 0 otherwise.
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

def is_guarded_py(file_path: str) -> bool:
    """Return True if the path should be checked for dangerous patterns."""
    try:
        p = Path(file_path)
        if p.suffix != ".py":
            return False
        parts = p.parts
        # Check week3-tools/ subtree
        if "week3-tools" in parts:
            return True
        # Check explicit file: match on the last two path components so
        # both relative ("modules/tool_assistant.py") and absolute paths work.
        if len(parts) >= 2 and parts[-2] == "modules" and parts[-1] == "tool_assistant.py":
            return True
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

    # Only care about Write and Edit targeting guarded paths
    if tool_name not in ("Write", "Edit") or not is_guarded_py(file_path):
        sys.exit(0)

    content = extract_content(tool_name, tool_input)

    for display_name, pattern in FORBIDDEN:
        if pattern.search(content):
            print(
                f"BLOCKED: pattern '{display_name}' found in {file_path}. "
                "This pattern is forbidden in guarded paths "
                "(week3-tools/**/*.py, modules/tool_assistant.py) per CLAUDE.md security rules.",
                file=sys.stderr,
            )
            sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
