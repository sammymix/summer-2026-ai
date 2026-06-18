"""
week3-tools/structured_extraction.py

Demonstrates structured output via forced tool use:
  - Define tool schemas for job postings, feedback, and meeting notes
  - Force Claude to call a specific tool via tool_choice={"type":"tool","name":...}
  - Return response.content[0].input directly — already a dict, no json.loads needed

Run from repo root:
    source venv/bin/activate
    python week3-tools/structured_extraction.py
"""

import json
import logging
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))

from modules.api_client import APIClient, APIError  # noqa: E402

logging.basicConfig(level=logging.WARNING)

# ── Tool definitions ──────────────────────────────────────────────────────────

JOB_POSTING_TOOL = {
    "name": "record_job_posting",
    "description": "Extract structured job posting data from free text.",
    "input_schema": {
        "type": "object",
        "properties": {
            "company": {
                "type": "string",
                "description": "Name of the hiring company.",
            },
            "role": {
                "type": "string",
                "description": "Job title or role name.",
            },
            "salary_min": {
                "type": ["integer", "null"],
                "description": "Minimum salary in USD. Null if not mentioned.",
            },
            "salary_max": {
                "type": ["integer", "null"],
                "description": "Maximum salary in USD. Null if not mentioned.",
            },
            "remote": {
                "type": "boolean",
                "description": "True if the role is remote or fully remote.",
            },
        },
        "required": ["company", "role", "salary_min", "salary_max", "remote"],
    },
}

FEEDBACK_TOOL = {
    "name": "record_feedback",
    "description": "Extract structured customer feedback data from free text.",
    "input_schema": {
        "type": "object",
        "properties": {
            "sentiment": {
                "type": "string",
                "enum": ["positive", "negative", "neutral"],
                "description": "Overall sentiment of the feedback.",
            },
            "topic": {
                "type": "string",
                "description": "Main subject or area the feedback is about.",
            },
            "urgency": {
                "type": "string",
                "enum": ["low", "medium", "high"],
                "description": "How urgently this needs to be addressed.",
            },
            "action_needed": {
                "type": "boolean",
                "description": "Whether a follow-up action is required.",
            },
        },
        "required": ["sentiment", "topic", "urgency", "action_needed"],
    },
}

MEETING_NOTES_TOOL = {
    "name": "record_meeting_notes",
    "description": "Extract structured meeting notes from free text.",
    "input_schema": {
        "type": "object",
        "properties": {
            "date": {
                "type": "string",
                "description": "Date of the meeting as stated in the text.",
            },
            "attendees": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Names of everyone who attended.",
            },
            "action_items": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Tasks or action items identified during the meeting.",
            },
        },
        "required": ["date", "attendees", "action_items"],
    },
}


# ── Core extraction function ──────────────────────────────────────────────────

_client = APIClient()


def extract_structured(text: str, tool_definition: dict, tool_name: str) -> dict:
    """
    Force Claude to extract structured data from text using a named tool.

    Sends text as a user message with tool_choice forcing the specified tool.
    Returns the tool input dict directly — the SDK already parsed it, so no
    json.loads is needed.

    Args:
        text: Free-form text to extract information from.
        tool_definition: Tool dict with name, description, and input_schema.
        tool_name: Must match tool_definition["name"]. Passed to tool_choice.

    Returns:
        The extracted data as a Python dict (response.content[0].input).

    Raises:
        RuntimeError: If stop_reason != "tool_use". This should never happen
            when tool_choice forces a specific tool — it signals an API contract
            violation.
        APIError: On unrecoverable API failure after retries.
    """
    response = _client.complete_with_tools(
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
    print(
        f"  token usage: input={u.input_tokens}  "
        f"output={u.output_tokens}  "
        f"total={u.input_tokens + u.output_tokens}"
    )

    if not response.content or not hasattr(response.content[0], "input"):
        raise RuntimeError(
            f"Expected a tool_use content block from {tool_name!r} but got: "
            f"{response.content!r}"
        )
    return response.content[0].input


# ── Test inputs ───────────────────────────────────────────────────────────────

_CASES = [
    (
        "Job Posting",
        (
            "Anthropic is hiring a Research Engineer in San Francisco. "
            "Salary range $200k-$350k. This role is fully remote."
        ),
        JOB_POSTING_TOOL,
        "record_job_posting",
    ),
    (
        "Customer Feedback",
        (
            "Your app crashed THREE times today during my presentation. "
            "This is unacceptable and I need this fixed immediately "
            "or I'm canceling my subscription."
        ),
        FEEDBACK_TOOL,
        "record_feedback",
    ),
    (
        "Meeting Notes",
        (
            "Standup on June 16 2026. Present: Sarah, Marcus, and Jin. "
            "Sarah will fix the login bug. Marcus is writing docs. "
            "Jin needs to review the PR by Friday."
        ),
        MEETING_NOTES_TOOL,
        "record_meeting_notes",
    ),
]


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    """Run extraction on all three test inputs and print results."""
    for label, text, tool_def, tool_name in _CASES:
        print(f"\n{'=' * 60}")
        print(f"[{label.upper()}]")
        print(f"Input: {text}\n")
        try:
            result = extract_structured(text, tool_def, tool_name)
            print(f"Extracted ({tool_name}):")
            print(json.dumps(result, indent=2))
        except (APIError, RuntimeError) as exc:
            print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
