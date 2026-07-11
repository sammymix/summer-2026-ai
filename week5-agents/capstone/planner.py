"""
week5-agents/capstone/planner.py

Layer 1 of the Research Assistant capstone: ResearchPlanner.

Accepts a natural-language research goal and produces a structured,
step-by-step plan as a list[ResearchStep] using a single APIClient.complete()
call.

Note on temperature: APIClient.complete() does not expose a temperature
parameter — it is not forwarded to the underlying SDK call. The spec asks
for temperature=0; this is documented intent. Future refactors to APIClient
can expose it; for now the model's default applies.
"""

import importlib.util
import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# ── Import APIClient from week2-streaming/modules/ ─────────────────────────────
# "week2-streaming" contains a dash, so it is not a valid Python package name.
# We load it explicitly via importlib.util and inject it into sys.modules.
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_API_CLIENT_PATH = _REPO_ROOT / "week2-streaming" / "modules" / "api_client.py"

if "week2_streaming.modules.api_client" not in sys.modules:
    _spec = importlib.util.spec_from_file_location("week2_streaming.modules.api_client", _API_CLIENT_PATH)
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["week2_streaming.modules.api_client"] = _mod
    _spec.loader.exec_module(_mod)

APIClient = sys.modules["week2_streaming.modules.api_client"].APIClient

logger = logging.getLogger(__name__)

# ── Tool descriptions injected into the planner system prompt ──────────────────
# Capstone tool set per SPEC.md: get_current_time, calculate, read_file,
# word_count (no get_file_size, no web_search — keeps it runnable offline).
# ask_human is added here as a meta-tool for the ambiguous-goal case.
_TOOL_DESCRIPTIONS = """\
- read_file(filepath)        : Read a text file from the sandbox directory.
- word_count(text)           : Count words and characters in a text string.
- calculate(expression)      : Evaluate a math expression (+, -, *, /, **).
- get_current_time(timezone) : Return the current date/time in an IANA timezone.
- ask_human(question)        : Ask the user a clarifying question."""

_SYSTEM_PROMPT = f"""\
You are a research planner. Given a goal, output a step-by-step plan to achieve \
it using these tools:
{_TOOL_DESCRIPTIONS}

For each step output:
STEP N:
DO: <what to do>
TOOL: <most likely tool name>
EXPECT: <what a good result looks like>

Rules:
- 2 to 5 steps maximum
- Each step uses exactly one tool
- The last step should synthesize or calculate a final result
- If the goal is ambiguous, output a single step:
  DO: ask_human for clarification
  TOOL: ask_human
  EXPECT: clarification from user"""


# ── Data model ─────────────────────────────────────────────────────────────────

@dataclass
class ResearchStep:
    description: str
    tool_hint: str
    expected_output: str


# ── Planner ────────────────────────────────────────────────────────────────────

class ResearchPlanner:
    """
    Layer 1: converts a free-text research goal into a list[ResearchStep].

    Makes a single APIClient.complete() call, parses the numbered
    STEP/DO/TOOL/EXPECT blocks from the response, validates the result
    (1–5 steps, all fields present), and prints the plan to stdout.
    """

    def __init__(self, api_client: APIClient) -> None:
        """
        Args:
            api_client: Initialised APIClient instance used for the planning call.
        """
        self._client = api_client

    # ── Public API ─────────────────────────────────────────────────────────────

    def plan(self, goal: str) -> list[ResearchStep]:
        """
        Generate a research plan for the given goal.

        Args:
            goal: Natural-language description of what the user wants to research.

        Returns:
            list[ResearchStep] with 1–5 entries, each containing description,
            tool_hint, and expected_output. Prints the plan before returning.

        Raises:
            ValueError: If the model response cannot be parsed into a valid plan,
                or if the step count falls outside the 1–5 range.
        """
        text, usage = self._client.complete(
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": goal}],
            max_tokens=512,
            use_cache=False,
        )

        logger.info(
            "plan() — input=%d output=%d cost=$%.6f",
            usage["input_tokens"],
            usage["output_tokens"],
            usage["estimated_cost_usd"],
        )

        steps = self._parse(text)
        self._validate(steps)
        self._print_plan(steps)
        return steps

    # ── Parsing ────────────────────────────────────────────────────────────────

    def _parse(self, text: str) -> list[ResearchStep]:
        """Parse numbered STEP blocks from the model output into ResearchStep list."""
        # Split on "STEP N:" boundaries; first element is pre-amble — discard
        raw_blocks = re.split(r"(?i)\bSTEP\s+\d+\s*:", text)
        step_blocks = [b.strip() for b in raw_blocks[1:] if b.strip()]

        if not step_blocks:
            raise ValueError(
                f"Could not find any STEP N: blocks in planner output:\n{text}"
            )

        steps: list[ResearchStep] = []
        for i, block in enumerate(step_blocks, start=1):
            do_match = re.search(r"(?i)^DO\s*:\s*(.+)", block, re.MULTILINE)
            tool_match = re.search(r"(?i)^TOOL\s*:\s*(\S+)", block, re.MULTILINE)
            expect_match = re.search(r"(?i)^EXPECT\s*:\s*(.+)", block, re.MULTILINE)

            missing = [
                label
                for label, m in (
                    ("DO", do_match),
                    ("TOOL", tool_match),
                    ("EXPECT", expect_match),
                )
                if m is None
            ]
            if missing:
                raise ValueError(
                    f"Step {i} is missing field(s): {', '.join(missing)}.\n"
                    f"Block:\n{block}"
                )

            steps.append(ResearchStep(
                description=do_match.group(1).strip(),
                tool_hint=tool_match.group(1).strip(),
                expected_output=expect_match.group(1).strip(),
            ))

        return steps

    def _validate(self, steps: list[ResearchStep]) -> None:
        """Raise ValueError if step count is outside the allowed 1–5 range."""
        if not (1 <= len(steps) <= 5):
            raise ValueError(
                f"Plan must have 1–5 steps; got {len(steps)}."
            )

    # ── Display ────────────────────────────────────────────────────────────────

    def _print_plan(self, steps: list[ResearchStep]) -> None:
        """Print the plan to stdout."""
        print("=== RESEARCH PLAN ===")
        for i, step in enumerate(steps, start=1):
            print(f"Step {i}: {step.description} [{step.tool_hint}]")
        print("====================")
