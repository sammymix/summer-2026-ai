"""
week5-agents/capstone/executor.py

Layer 2 of the Research Assistant capstone: StepExecutor.

Takes a ResearchStep (from Layer 1) and the list of observations collected
so far, then:
  1. Asks Sonnet to decide which tool call satisfies the step (ReAct-style).
  2. Runs the tool locally.
  3. Uses Haiku to reflect on whether the observation is sufficient (Reflexion).
  4. Retries once if insufficient (max_attempts=2).
  5. Returns a StepResult.

The executor never loops freely — it has a fixed budget of 2 attempts per step.
If the observation is still insufficient after 2 attempts it marks
sufficient=False and passes what it has to Layer 3.
"""

import importlib.util
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# ── shared path bootstrap ──────────────────────────────────────────────────────
# All capstone modules use the same two path inserts:
#   1. week2-streaming/ → provides APIClient, agent_utils
#   2. capstone/        → provides planner (ResearchStep)
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_W2_MODULES = _REPO_ROOT / "week2-streaming"
_CAPSTONE_DIR = Path(__file__).resolve().parent

for _p in (str(_W2_MODULES), str(_CAPSTONE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── capstone imports ───────────────────────────────────────────────────────────
# APIClient has a dash in its package path; load it explicitly via importlib
# and register under a stable module name so repeated imports are safe.
_API_CLIENT_PATH = _W2_MODULES / "modules" / "api_client.py"
if "week2_streaming.modules.api_client" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "week2_streaming.modules.api_client", _API_CLIENT_PATH
    )
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["week2_streaming.modules.api_client"] = _mod
    _spec.loader.exec_module(_mod)

APIClient = sys.modules["week2_streaming.modules.api_client"].APIClient

from modules.agent_utils import (  # noqa: E402
    parse_agent_response,
    parse_action,
    reflect_on_observation,
)
from modules.tool_assistant import TOOL_FUNCTIONS as _ALL_TOOL_FUNCTIONS  # noqa: E402
from planner import ResearchStep  # noqa: E402

logger = logging.getLogger(__name__)

# ── capstone tool set ──────────────────────────────────────────────────────────
# SPEC.md lists exactly four tools (no get_file_size, no web_search).
# ask_human is handled by the orchestrator, not the executor.
_TOOL_FUNCTIONS: dict[str, callable] = {
    name: _ALL_TOOL_FUNCTIONS[name]
    for name in ("get_current_time", "calculate", "read_file", "word_count")
}

_TOOL_DOCS = """\
  read_file("filename.txt")        — read a file from the sandbox directory
  word_count("text content here")  — count words and characters in a string
  calculate("(3 + 4) * 2")         — safe math: +, -, *, /, **, parentheses
  get_current_time("America/Chicago") — current date/time in any IANA timezone"""

# ── system prompt ──────────────────────────────────────────────────────────────
_SYSTEM = """\
You are a research execution agent. Your job is to carry out ONE specific \
research step using exactly one tool.

Available tools:
{tool_docs}

Previous observations (from earlier steps):
{prior_obs}

The step you must execute:
  Description : {description}
  Suggested tool: {tool_hint}
  Expected result: {expected_output}

{retry_note}\
Respond with EXACTLY this format:
<thought>why this tool and argument will satisfy the step</thought>
<action>tool_name("argument")</action>

Rules:
  - One <action> per response. Never call two tools at once.
  - Use the suggested tool unless you have a strong reason not to.
  - The argument must be a single string literal in quotes.
  - If the step is "ask_human", output:
    <thought>Goal is ambiguous — asking the user.</thought>
    <action>ask_human("your clarifying question here")</action>"""


# ── data model ─────────────────────────────────────────────────────────────────

@dataclass
class StepResult:
    step: ResearchStep
    observation: str
    reflection: str
    sufficient: bool
    tokens_used: int


# ── executor ───────────────────────────────────────────────────────────────────

class StepExecutor:
    """
    Layer 2: executes a single ResearchStep and returns a StepResult.

    Uses ReAct (one tool call) + Reflexion (Haiku sufficiency check) with
    a maximum of 2 attempts before accepting whatever was observed.

    Args:
        sonnet_client: APIClient used for step execution (generation model).
        haiku_client:  APIClient used for reflection (scoring model — cheap).
        ask_human_fn:  Callable[[str], str] that handles ask_human steps.
                       Defaults to a simple input() prompt.
    """

    MAX_ATTEMPTS: int = 2

    def __init__(
        self,
        sonnet_client: APIClient,
        haiku_client: APIClient,
        ask_human_fn: Callable | None = None,
    ) -> None:
        self._sonnet = sonnet_client
        self._haiku = haiku_client
        self._ask_human = ask_human_fn or _default_ask_human

    # ── public API ─────────────────────────────────────────────────────────────

    def execute(
        self,
        step: ResearchStep,
        previous_observations: list[str],
    ) -> StepResult:
        """
        Execute one ResearchStep, retrying once if the reflection deems it insufficient.

        Args:
            step: The ResearchStep to execute (description, tool_hint, expected_output).
            previous_observations: Observations from all prior steps in this research run.

        Returns:
            StepResult with observation, Haiku's reflection text, sufficient flag,
            and cumulative token count for all calls made during this step.
        """
        tokens_used = 0
        observation = ""
        reflection = ""
        sufficient = False
        retry_note = ""

        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            print(f"\n  [Attempt {attempt}/{self.MAX_ATTEMPTS}] {step.description}")

            # ── 1. Ask Sonnet what tool call will satisfy this step ────────────
            exec_text, exec_usage = self._call_execution(
                step, previous_observations, retry_note
            )
            tokens_used += exec_usage["input_tokens"] + exec_usage["output_tokens"]

            # ── 2. Parse and run the tool ─────────────────────────────────────
            observation = self._run_tool(exec_text, step)
            print(f"  OBSERVATION: {observation}")

            # ── 3. Reflect: did this observation satisfy the step? ─────────────
            sufficient_str, missing, suggestion, reflect_usage = reflect_on_observation(
                goal=step.expected_output,
                step_num=attempt,
                action_taken=self._extract_action_str(exec_text),
                observation=observation,
                steps_remaining=self.MAX_ATTEMPTS - attempt,
                haiku_client=self._haiku,
            )
            tokens_used += reflect_usage["input_tokens"] + reflect_usage["output_tokens"]
            sufficient = sufficient_str == "yes"
            reflection = missing if not sufficient else "Observation sufficient."

            print(f"  REFLECTION: {'sufficient' if sufficient else f'insufficient — {missing}'}")

            if sufficient:
                break

            # ── 4. Insufficient: inject hint and retry (once) ─────────────────
            if attempt < self.MAX_ATTEMPTS:
                retry_note = (
                    f"NOTE: Your previous attempt returned:\n"
                    f"  {observation}\n"
                    f"The reflection says this is insufficient: {missing}\n"
                    f"Suggestion: {suggestion}\n\n"
                )

        # After max_attempts, mark insufficient and move on
        if not sufficient:
            logger.warning(
                "step=%r still insufficient after %d attempts — continuing",
                step.description,
                self.MAX_ATTEMPTS,
            )

        return StepResult(
            step=step,
            observation=observation,
            reflection=reflection,
            sufficient=sufficient,
            tokens_used=tokens_used,
        )

    # ── private helpers ────────────────────────────────────────────────────────

    def _call_execution(
        self,
        step: ResearchStep,
        previous_observations: list[str],
        retry_note: str,
    ) -> tuple[str, dict]:
        """Make one Sonnet call to determine which tool call satisfies the step."""
        if previous_observations:
            prior_obs = "\n".join(
                f"  Step {i + 1}: {obs}"
                for i, obs in enumerate(previous_observations)
            )
        else:
            prior_obs = "  (none — this is the first step)"

        system = _SYSTEM.format(
            tool_docs=_TOOL_DOCS,
            prior_obs=prior_obs,
            description=step.description,
            tool_hint=step.tool_hint,
            expected_output=step.expected_output,
            retry_note=retry_note,
        )

        return self._sonnet.complete(
            system=system,
            messages=[{"role": "user", "content": "Execute this step now."}],
            max_tokens=512,
            use_cache=False,
        )

    def _run_tool(self, exec_text: str, step: ResearchStep) -> str:
        """
        Parse the <action> tag from exec_text and run the corresponding tool.

        Falls back to the step's tool_hint with graceful degradation if the
        response cannot be parsed.
        """
        parsed = parse_agent_response(exec_text)
        thought = parsed.get("thought")
        action_raw = parsed.get("action")

        if thought:
            logger.debug("THOUGHT: %s", thought)

        if action_raw is None:
            return (
                f"Error: executor response contained no <action> tag. "
                f"Raw response: {exec_text[:200]}"
            )

        result = parse_action(action_raw)
        if result is None:
            return (
                f"Error: could not parse action '{action_raw}' — "
                f"expected tool_name(\"argument\") format."
            )

        tool_name, tool_arg = result
        print(f"  ACTION: {tool_name}({tool_arg!r})")

        # Special case: ask_human is handled via the injected callable
        if tool_name == "ask_human":
            return self._ask_human(tool_arg)

        fn = _TOOL_FUNCTIONS.get(tool_name)
        if fn is None:
            return f"Error: unknown tool '{tool_name}'. Available: {list(_TOOL_FUNCTIONS)}"

        return fn(tool_arg)

    @staticmethod
    def _extract_action_str(exec_text: str) -> str:
        """Pull the raw action string from the response for reflection context."""
        parsed = parse_agent_response(exec_text)
        return parsed.get("action") or "(unknown action)"


# ── default ask_human ──────────────────────────────────────────────────────────

def _default_ask_human(question: str) -> str:
    """Simple blocking ask_human used when no custom fn is injected."""
    print(f"\n[AGENT QUESTION] {question}")
    answer = input("Your answer: ").strip()
    return answer if answer else "No answer provided."
