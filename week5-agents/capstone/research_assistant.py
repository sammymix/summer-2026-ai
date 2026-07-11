"""
week5-agents/capstone/research_assistant.py

Orchestrator (Layer 4) of the Research Assistant capstone.

Wires ResearchPlanner (Layer 1), StepExecutor (Layer 2), and OutputPipeline
(Layer 3) into a single research(goal) -> ResearchReport method, then
provides a CLI loop for interactive use.

Flow per goal:
  1. Plan    — ResearchPlanner.plan(goal)
               If single ask_human step: clarify via stdin, re-plan
  2. Execute — StepExecutor.execute(step, observations_so_far) per step
  3. Report  — OutputPipeline.run(goal, all_results) → ResearchReport
  4. Print   — formatted report to stdout
  5. Return  — ResearchReport

All per-goal state (observations, step_results) is local to research().
No state bleeds between calls.
"""

import importlib.util
import logging
import sys
from pathlib import Path

# ── path bootstrap (identical pattern to other capstone modules) ───────────────
_REPO_ROOT    = Path(__file__).resolve().parent.parent.parent
_W2_MODULES   = _REPO_ROOT / "week2-streaming"
_CAPSTONE_DIR = Path(__file__).resolve().parent

for _p in (str(_REPO_ROOT), str(_W2_MODULES), str(_CAPSTONE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_API_CLIENT_PATH = _W2_MODULES / "modules" / "api_client.py"
if "week2_streaming.modules.api_client" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "week2_streaming.modules.api_client", _API_CLIENT_PATH
    )
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["week2_streaming.modules.api_client"] = _mod
    _spec.loader.exec_module(_mod)

_api_mod  = sys.modules["week2_streaming.modules.api_client"]
APIClient = _api_mod.APIClient
APIError  = _api_mod.APIError

from modules.tool_assistant import (  # noqa: E402
    TOOLS          as _BASE_TOOLS,
    TOOL_FUNCTIONS as _BASE_TOOL_FUNCTIONS,
)
from planner         import ResearchPlanner, ResearchStep   # noqa: E402
from executor        import StepExecutor, StepResult        # noqa: E402
from output_pipeline import (                               # noqa: E402
    OutputPipeline, ResearchReport, PipelineError,
)

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

_SONNET_MODEL = "claude-sonnet-4-5"
_HAIKU_MODEL  = "claude-haiku-4-5-20251001"

# ── capstone tool names (subset of tool_assistant) ─────────────────────────────
_CAPSTONE_TOOLS = ("get_current_time", "calculate", "read_file", "word_count")

# ── ask_human tool schema ──────────────────────────────────────────────────────
_ASK_HUMAN_SCHEMA: dict = {
    "name": "ask_human",
    "description": (
        "Ask the user a clarifying question via stdin. Use when the research "
        "goal is ambiguous or a required detail (e.g. filename) is missing."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": "The question to present to the user.",
            }
        },
        "required": ["question"],
    },
}


# ── helpers ────────────────────────────────────────────────────────────────────

def _ask_human(question: str) -> str:
    """Prompt the user with question via stdin and return their typed answer."""
    print(f"\n[AGENT QUESTION] {question}")
    try:
        answer = input("Your answer: ").strip()
    except (EOFError, KeyboardInterrupt):
        return "No answer provided."
    return answer if answer else "No answer provided."


def _print_report(report: ResearchReport) -> None:
    """Print a formatted ResearchReport to stdout."""
    width  = max(len(report.title) + 4, 38)
    border = "═" * width

    print(f"\n╔{border}╗")
    print(f"║  {report.title.ljust(width - 2)}║")
    print(f"╚{border}╝")
    print()
    print(report.summary)
    print()
    print("Findings:")
    for finding in report.findings:
        print(f"  • {finding}")
    print()
    print(f"Confidence:   {report.confidence}")
    if report.limitations:
        print(f"Limitations:  {report.limitations}")
    print()
    print(f"[COST] {report.total_tokens} tokens | ${report.cost_usd:.4f}")


# ── orchestrator ───────────────────────────────────────────────────────────────

class ResearchAssistant:
    """
    Orchestrator: wires all three capstone layers into research().

    Creates its own Sonnet and Haiku APIClient instances, builds the
    combined tool registry (4 base tools + ask_human), and delegates
    to ResearchPlanner, StepExecutor, and OutputPipeline.

    Usage:
        assistant = ResearchAssistant()
        report    = assistant.research("Count words in project_notes.txt")
    """

    def __init__(self) -> None:
        sonnet = APIClient(model=_SONNET_MODEL)
        haiku  = APIClient(model=_HAIKU_MODEL)

        self.planner  = ResearchPlanner(api_client=sonnet)
        self.executor = StepExecutor(
            sonnet_client=sonnet,
            haiku_client=haiku,
            ask_human_fn=_ask_human,
        )
        self.pipeline = OutputPipeline(
            sonnet_client=sonnet,
            haiku_client=haiku,
        )

        # Tool registry exposed as instance attributes per spec
        self.TOOLS: list[dict] = [
            t for t in _BASE_TOOLS if t["name"] in _CAPSTONE_TOOLS
        ] + [_ASK_HUMAN_SCHEMA]

        self.TOOL_FUNCTIONS: dict[str, callable] = {
            name: _BASE_TOOL_FUNCTIONS[name] for name in _CAPSTONE_TOOLS
        }
        self.TOOL_FUNCTIONS["ask_human"] = _ask_human

    # ── public API ─────────────────────────────────────────────────────────────

    def research(self, goal: str) -> ResearchReport:
        """
        Run the full three-layer research pipeline for one goal.

        Args:
            goal: Natural-language research goal from the user.

        Returns:
            ResearchReport assembled by OutputPipeline. Also printed to stdout.

        Raises:
            PipelineError: If Layer 3 output validation fails.
            APIError:      On unrecoverable Anthropic API failures.
        """
        active_goal = goal.strip()

        # ── 1. Plan ────────────────────────────────────────────────────────────
        steps = self.planner.plan(active_goal)

        # Ambiguous goal: planner returns single ask_human step → clarify first
        if len(steps) == 1 and steps[0].tool_hint.lower() == "ask_human":
            clarification = _ask_human(
                f"Your goal is ambiguous: '{active_goal}'\n"
                "Please provide more detail (e.g. which file to use, "
                "what specific data you need)."
            )
            active_goal = f"{active_goal} [Clarification: {clarification}]"
            print("\n[Replanning with clarification…]")
            steps = self.planner.plan(active_goal)

        # ── 2. Execute each step ───────────────────────────────────────────────
        step_results: list[StepResult] = []
        observations: list[str]        = []

        divider = "─" * 42
        print(f"\n{divider}")

        for i, step in enumerate(steps, start=1):
            print(f"\n▶ Step {i}/{len(steps)}: {step.description}")

            result = self.executor.execute(
                step=step,
                previous_observations=observations,
            )

            step_results.append(result)
            observations.append(result.observation)

            status = "✓ sufficient" if result.sufficient else "✗ insufficient"
            print(f"  └─ [{status}]  tokens: {result.tokens_used}")

        print(divider)

        # ── 3. Build report ────────────────────────────────────────────────────
        report = self.pipeline.run(active_goal, step_results)

        # ── 4. Print report ────────────────────────────────────────────────────
        _print_report(report)

        return report


# ── CLI loop ───────────────────────────────────────────────────────────────────

def main() -> None:
    """
    Interactive CLI: accepts research goals until the user types 'quit'.

    Initialises ResearchAssistant once at startup (one pair of API clients),
    then loops. All per-goal state is reset inside research().
    """
    print("Research Assistant")
    print("Tools: read_file · word_count · calculate · get_current_time · ask_human")
    print("Type 'quit' to exit.\n")

    try:
        assistant = ResearchAssistant()
    except RuntimeError as exc:
        # APIClient raises RuntimeError when ANTHROPIC_API_KEY is missing
        print(f"[STARTUP ERROR] {exc}")
        sys.exit(1)

    while True:
        try:
            goal = input("\nGoal: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not goal:
            continue
        if goal.lower() in {"quit", "exit", "q"}:
            print("Goodbye.")
            break

        try:
            assistant.research(goal)
        except PipelineError as exc:
            print(f"\n[PIPELINE ERROR] {exc}")
        except APIError as exc:
            print(f"\n[API ERROR] {exc}")
        except Exception as exc:
            logger.exception("Unexpected error during research()")
            print(f"\n[ERROR] {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
