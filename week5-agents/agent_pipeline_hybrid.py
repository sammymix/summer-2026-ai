"""
week5-agents/agent_pipeline_hybrid.py

Outer ReAct agent that orchestrates two internal document-processing pipelines.

Architecture:
  The outer ReAct agent sees exactly two tools:
    - run_document_pipeline(filepath)            3 internal stages
    - run_calculation_pipeline(expression, ctx)  3 internal stages

  A single compound goal can trigger 6 pipeline stages while the agent
  processes only 2 tool calls.

  CalculationPipeline inherits run_stage() from DocumentPipeline, reusing
  the retry-on-validation-failure loop without duplication.

Run from repo root:
    source venv/bin/activate
    python week5-agents/agent_pipeline_hybrid.py
"""

import ast
import json
import logging
import os
import re
import sys
from pathlib import Path

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_WEEK5_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_REPO_ROOT, "week2-streaming"))
sys.path.insert(0, _WEEK5_DIR)

from modules.api_client import APIClient, APIError  # noqa: E402
from modules.agent_utils import extract_tag, reflect_on_observation, check_stuck  # noqa: E402
from pipeline import DocumentPipeline, PipelineStageError  # noqa: E402

logger = logging.getLogger(__name__)

_HAIKU_MODEL  = "claude-haiku-4-5-20251001"
_SONNET_MODEL = "claude-sonnet-4-5"

SANDBOX_DIR = (Path(__file__).parent.parent / "week3-tools" / "sandbox").resolve()


# ── CalculationPipeline ───────────────────────────────────────────────────────

class CalculationPipeline(DocumentPipeline):
    """
    Three-stage pipeline for math-with-context tasks.

    Inherits run_stage() from DocumentPipeline — retry-on-validation logic is
    reused without any duplication.

    Stage 1 — validate_expression: confirms the expression makes sense in context.
    Stage 2 — calculate_expression: computes the result and formats it.
    Stage 3 — explain_result: produces a plain-English explanation.
    """

    def validate_expression(self, expression: str, context: str) -> dict:
        """
        Stage 1: validate the expression makes sense given context.

        Args:
            expression: Math expression to validate (e.g. "41 * 10 * 0.25").
            context: Human-readable description of what the numbers mean.

        Returns:
            Dict with keys: valid (bool), reason (str), cleaned_expression (str).

        Raises:
            PipelineStageError: If validation fails after retries.
        """
        prompt = (
            "You are reviewing a math expression before it is calculated.\n"
            f"Expression: {expression}\n"
            f"Context: {context}\n\n"
            "Determine whether the expression is numerically valid and makes "
            "sense given the context. Return JSON with:\n"
            "- valid: bool\n"
            "- reason: str (one sentence explaining your verdict)\n"
            "- cleaned_expression: str (the expression with whitespace normalised, "
            "or the original if already clean)\n"
            "Return ONLY valid JSON."
        )

        def validate(result: dict) -> None:
            if "valid" not in result:
                raise ValueError("Missing key: 'valid'")
            if not isinstance(result["valid"], bool):
                raise ValueError("'valid' must be a boolean")

        return self.run_stage(
            stage_name="calc_stage_1",
            prompt=prompt,
            validator=validate,
            max_retries=2,
            temperature=0.0,
            parse_json=True,
            system="You are a precise math validator. Return only JSON.",
        )

    def calculate_expression(self, expression: str, context: str) -> dict:
        """
        Stage 2: calculate the expression and format the result.

        Args:
            expression: Validated math expression.
            context: Human-readable description of what the numbers mean.

        Returns:
            Dict with keys: result (float), formatted (str), unit_hint (str).

        Raises:
            PipelineStageError: If validation fails after retries.
        """
        prompt = (
            "Calculate this math expression exactly.\n"
            f"Expression: {expression}\n"
            f"Context: {context}\n\n"
            "Return JSON with:\n"
            "- result: number (the numeric answer)\n"
            "- formatted: str (the result as a clean string, e.g. '102.5')\n"
            "- unit_hint: str (inferred unit from context, e.g. 'words', "
            "'dollars', or 'units' if unclear)\n"
            "Return ONLY valid JSON."
        )

        def validate(result: dict) -> None:
            if "result" not in result:
                raise ValueError("Missing key: 'result'")
            if not isinstance(result["result"], (int, float)):
                raise ValueError("'result' must be a number")

        return self.run_stage(
            stage_name="calc_stage_2",
            prompt=prompt,
            validator=validate,
            max_retries=2,
            temperature=0.0,
            parse_json=True,
            system="You are a precise calculator. Compute exactly and return only JSON.",
        )

    def explain_result(self, expression: str, context: str, calculation: dict) -> str:
        """
        Stage 3: explain the result in plain English.

        Args:
            expression: The original expression.
            context: Human-readable description of what the numbers mean.
            calculation: Output dict from Stage 2.

        Returns:
            Plain-English explanation string (> 30 characters).

        Raises:
            PipelineStageError: If validation fails after retries.
        """
        prompt = (
            "Explain this calculation result in plain English (1-2 sentences).\n"
            f"Expression: {expression}\n"
            f"Context: {context}\n"
            f"Result: {json.dumps(calculation)}\n\n"
            "Be concrete. Use the context to make the answer meaningful. "
            "Do not just restate the expression — explain what the number means."
        )

        def validate(result: str) -> None:
            if not isinstance(result, str) or not result.strip():
                raise ValueError("Explanation must be a non-empty string")
            if len(result.strip()) <= 30:
                raise ValueError(
                    f"Explanation too short ({len(result.strip())} chars, minimum 30)"
                )

        return self.run_stage(
            stage_name="calc_stage_3",
            prompt=prompt,
            validator=validate,
            max_retries=2,
            temperature=0.3,
            parse_json=False,
            system="You are a clear explainer. Write for a non-technical audience.",
        )

    def run(self, expression: str, context: str) -> str:  # type: ignore[override]
        """
        Run all three calculation stages and return the plain-English explanation.

        Args:
            expression: Math expression to calculate (e.g. "41 * 10 * 0.25").
            context: Human-readable description of what the numbers mean.

        Returns:
            Plain-English explanation string.

        Raises:
            PipelineStageError: If any stage fails after retries.
            APIError: On unrecoverable API errors.
        """
        self._stage_tokens = {}
        self._total_cost   = 0.0

        print("  [CalcPipeline] Stage 1: validate_expression")
        validation = self.validate_expression(expression, context)
        print(f"  [CalcPipeline] Validation: {json.dumps(validation)}")

        if not validation.get("valid", False):
            reason = validation.get("reason", "expression does not match context")
            return f"Invalid expression: {reason}"

        clean_expr = validation.get("cleaned_expression", expression)

        print("  [CalcPipeline] Stage 2: calculate_expression")
        calculation = self.calculate_expression(clean_expr, context)
        print(f"  [CalcPipeline] Result: {json.dumps(calculation)}")

        print("  [CalcPipeline] Stage 3: explain_result")
        explanation = self.explain_result(clean_expr, context, calculation)
        print(f"  [CalcPipeline] Explanation: {explanation}")

        total_tokens = sum(self._stage_tokens.values())
        print(
            f"  [CalcPipeline] complete — "
            f"tokens={total_tokens}  cost=${self._total_cost:.6f}"
        )
        return explanation


# ── pipeline singletons ───────────────────────────────────────────────────────

_document_pipeline    = DocumentPipeline()
_calculation_pipeline = CalculationPipeline()


# ── meta-tool functions ────────────────────────────────────────────────────────

def run_document_pipeline(filepath: str) -> str:
    """
    Run DocumentPipeline on a sandbox file. Returns stage 3 report + metadata.

    Tool functions return error strings, not raise — Claude needs to see errors
    as tool_results (CLAUDE.md hard rule).

    Args:
        filepath: Path relative to week3-tools/sandbox/.

    Returns:
        Executive summary with appended word_count/health metadata,
        or an error string starting with 'Error:'.
    """
    try:
        resolved = (SANDBOX_DIR / filepath).resolve()
    except (ValueError, OSError) as exc:
        return f"Error: invalid path '{filepath}': {exc}"

    if not resolved.is_relative_to(SANDBOX_DIR):
        return f"Error: access denied — '{filepath}' resolves outside the sandbox."
    if not resolved.exists():
        return f"Error: file not found — '{filepath}' does not exist in the sandbox."

    print(f"\n[PIPELINE] run_document_pipeline({filepath!r})")
    print("[PIPELINE] Internal stages: extract_information → assess_project → write_report")

    try:
        result = _document_pipeline.run(str(resolved))
    except PipelineStageError as exc:
        return f"Error: pipeline stage '{exc.stage}' failed: {exc.validation_error}"
    except APIError as exc:
        return f"Error: API error: {exc}"
    except Exception as exc:
        return f"Error: {exc}"

    report     = result["stage_3_report"]
    word_count = result["stage_1_extracted"].get("word_count", "unknown")
    health     = result["stage_2_assessment"].get("health", "unknown")

    print(f"[PIPELINE] run_document_pipeline complete — {result['total_tokens']} tokens")

    return (
        f"{report}\n\n"
        f"[Metadata — word_count: {word_count}, health: {health}, "
        f"tokens_used: {result['total_tokens']}]"
    )


def run_calculation_pipeline(expression: str, context: str) -> str:
    """
    Run CalculationPipeline on an expression with context.

    Tool functions return error strings, not raise — Claude needs to see errors
    as tool_results (CLAUDE.md hard rule).

    Args:
        expression: Math expression (e.g. "41 * 10 * 0.25").
        context: Plain-English description of what the numbers represent.

    Returns:
        Plain-English explanation string, or an error string starting with 'Error:'.
    """
    if not expression.strip():
        return "Error: expression cannot be empty."
    if not context.strip():
        return "Error: context cannot be empty."

    print(f"\n[PIPELINE] run_calculation_pipeline({expression!r}, {context!r})")
    print("[PIPELINE] Internal stages: validate_expression → calculate_expression → explain_result")

    try:
        return _calculation_pipeline.run(expression, context)
    except PipelineStageError as exc:
        return f"Error: pipeline stage '{exc.stage}' failed: {exc.validation_error}"
    except APIError as exc:
        return f"Error: API error: {exc}"
    except Exception as exc:
        return f"Error: {exc}"


_TOOL_FUNCTIONS: dict[str, callable] = {
    "run_document_pipeline":    run_document_pipeline,
    "run_calculation_pipeline": run_calculation_pipeline,
}


# ── system prompt ─────────────────────────────────────────────────────────────

_TOOL_DOCS = """\
Available tools — call exactly one per response inside an <action> tag:

  run_document_pipeline("relative/path.txt")
    — Runs a 3-stage document analysis pipeline (extract → assess → write_report).
      Returns an executive summary plus metadata: word_count and health status.
      Use for document analysis tasks.
      Example: run_document_pipeline("project_notes.txt")

  run_calculation_pipeline("expression", "context")
    — Runs a 3-stage math pipeline (validate → calculate → explain).
      'expression': a numeric math expression, e.g. "41 * 10 * 0.25"
      'context': plain-English description of what the numbers represent.
      Returns a plain-English explanation of the result.
      Use for math tasks that require real-world context.
      Example: run_calculation_pipeline("100 * 0.15", "15% tip on a $100 bill")\
"""


def _build_system_prompt(goal: str) -> str:
    """
    Build the ReAct system prompt with the user's goal embedded.

    Args:
        goal: The user's original question or task.

    Returns:
        Formatted system prompt string.
    """
    return f"""\
You are a ReAct agent with access to two pipeline tools. Your goal: {goal}

You have two pipeline tools available. Each handles a specific type of task.
Use run_document_pipeline for document analysis tasks.
Use run_calculation_pipeline for math with context.
For simple questions that need neither tool, answer directly using Format B.

{_TOOL_DOCS}

Structure EVERY response as exactly one of these two formats:

Format A — when you need to use a tool:
<thought>your reasoning about what to do next</thought>
<action>tool_name("argument")</action>

For run_calculation_pipeline, pass two quoted arguments separated by a comma:
<action>run_calculation_pipeline("expression", "context description")</action>

Format B — when you have enough information to answer:
<thought>your reasoning about why you have enough information</thought>
<final>your complete answer to the original goal</final>

Rules:
  - Always include <thought> before <action> or <final> — never skip it.
  - One <action> per response. Never request two tools at once.
  - If a tool returns a string starting with 'Error:', reason about it in <thought>.
  - Never invent or assume tool results — only use what OBSERVATION gives you.
  - The document pipeline returns a report AND metadata (word_count, health).
    Read the metadata line carefully — it contains numeric facts for follow-up steps.
  - If the goal has multiple parts, address every part before switching to Format B.
    Re-read the goal in your <thought> to verify all parts are covered.
"""


# ── argument parser (multi-arg aware) ────────────────────────────────────────

_ACTION_CALL_RE = re.compile(r"(\w+)\((.+)\)\s*$", re.DOTALL)

def _parse_args(raw_args: str) -> tuple:
    """
    Parse a raw argument string into a tuple of Python values.

    Uses ast.literal_eval so two-arg calls like '"expr", "context"'
    become ("expr", "context") — no eval().
    Falls back to treating the whole string as a single string argument.

    Args:
        raw_args: Raw text from inside the action's parentheses.

    Returns:
        Tuple of parsed argument values.
    """
    try:
        result = ast.literal_eval(f"({raw_args},)")
        return result
    except (ValueError, SyntaxError):
        raw = raw_args.strip()
        if len(raw) >= 2 and raw[0] in ('"', "'") and raw[0] == raw[-1]:
            return (raw[1:-1],)
        return (raw,)


def _parse_response(
    text: str,
) -> tuple[str | None, str | None, tuple | None, str | None]:
    """
    Parse a ReAct XML-format response into its components.

    Args:
        text: Raw text returned by Claude.

    Returns:
        (thought, tool_name, tool_args, final_answer)
        Format A: thought + tool_name + tool_args set; final_answer is None.
        Format B: thought + final_answer set; tool_name/tool_args are None.
        No XML tags found: all four are None.
    """
    thought    = extract_tag(text, "thought")
    action_raw = extract_tag(text, "action")
    final      = extract_tag(text, "final")

    if final is not None:
        return thought, None, None, final

    if action_raw is not None:
        action_match = _ACTION_CALL_RE.search(action_raw)
        if action_match:
            tool_name = action_match.group(1).strip()
            raw_args  = action_match.group(2).strip()
            tool_args = _parse_args(raw_args)
            return thought, tool_name, tool_args, None

    if thought is None and action_raw is None and final is None:
        return None, None, None, None

    return thought, None, None, None


# ── ReAct loop ────────────────────────────────────────────────────────────────

def run_react_loop(
    goal: str,
    client: APIClient,
    haiku_client: APIClient,
    max_steps: int = 8,
) -> None:
    """
    Run the outer ReAct loop with meta-tool dispatch.

    Each step: THINK → ACT (dispatch to a pipeline) → OBSERVE → REFLECT → LOOP.
    The agent sees only two tool calls; internally each may run 3 pipeline stages.

    Args:
        goal: The user's original question or task.
        client: Initialised APIClient (Sonnet) for the main loop.
        haiku_client: Initialised APIClient (Haiku) for reflection.
        max_steps: Hard ceiling on loop iterations. Defaults to 8.
    """
    if not goal.strip():
        print("[SKIP] Empty goal — nothing to do.")
        return

    system   = _build_system_prompt(goal)
    history: list[dict] = [{"role": "user", "content": goal}]
    seen_actions: set[tuple] = set()
    total_in  = 0
    total_out = 0
    haiku_in  = 0
    haiku_out = 0

    for step in range(1, max_steps + 1):
        print(f"\n{'=' * 60}")
        print(f"--- Outer Agent Step {step} ---")

        response_text, usage = client.complete(
            system=system,
            messages=history,
            max_tokens=2048,
        )
        total_in  += usage["input_tokens"]
        total_out += usage["output_tokens"]

        thought, tool_name, tool_args, final_answer = _parse_response(response_text)

        if thought is None and tool_name is None and final_answer is None:
            print("[PARSE] No XML tags found, treating as direct answer")
            print(f"FINAL: {response_text.strip()}")
            break

        if thought:
            print(f"THOUGHT: {thought}")

        if final_answer is not None:
            print(f"\nFINAL: {final_answer}")
            break

        # Format A — dispatch to a pipeline meta-tool
        args_display = ", ".join(repr(a) for a in tool_args) if tool_args else ""
        print(f"ACTION: {tool_name}({args_display})")

        action_key = (tool_name,) + (tool_args or ())
        if check_stuck(seen_actions, action_key):
            print("[STUCK] Same action repeated. Stopping.")
            break

        fn = _TOOL_FUNCTIONS.get(tool_name)
        if fn is None:
            observation = f"Error: unknown tool '{tool_name}'"
        else:
            observation = fn(*(tool_args or ()))

        print(f"\nOBSERVATION: {observation}")

        # Reflection — cheap Haiku call to check if the observation is sufficient
        action_str = f"{tool_name}({args_display})"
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

    else:
        print(f"\n[MAX STEPS] Reached {max_steps} steps without a FINAL answer.")

    print(f"\n{'=' * 60}")
    print(
        f"[TOKENS] Outer agent (Sonnet) — "
        f"input={total_in}  output={total_out}  total={total_in + total_out}"
    )
    print(
        f"[TOKENS] Reflection (Haiku)   — "
        f"input={haiku_in}  output={haiku_out}  total={haiku_in + haiku_out}"
    )


# ── entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    """
    Run the hybrid agent on the compound test goal.

    Expected flow:
      Step 1: run_document_pipeline("project_notes.txt")
              internally: extract_information → assess_project → write_report
              agent sees: executive summary + [Metadata — word_count: N, health: ...]
      Step 2: run_calculation_pipeline("<word_count> * 10 * 0.25", "...")
              internally: validate_expression → calculate_expression → explain_result
              agent sees: plain-English explanation
      FINAL:  agent synthesizes both results into one answer.

    The agent processes 2 tool calls. Internally, 6 pipeline stages ran.
    """
    logging.basicConfig(level=logging.WARNING)

    client       = APIClient(model=_SONNET_MODEL)
    haiku_client = APIClient(model=_HAIKU_MODEL)

    goal = (
        "Analyze sandbox/project_notes.txt and then calculate "
        "what 25% of the word count would be in a document 10 times longer."
    )

    print("=== Agent Pipeline Hybrid ===")
    print(f"Goal: {goal}\n")
    print("Outer agent tools: 2")
    print("Internal pipeline stages per tool: 3")
    print("Total internal stages (if both tools run): 6\n")

    try:
        run_react_loop(goal, client, haiku_client, max_steps=8)
    except APIError as exc:
        print(f"\n[API ERROR] {exc}")
    except Exception as exc:
        print(f"\n[ERROR] {exc}")


if __name__ == "__main__":
    main()
