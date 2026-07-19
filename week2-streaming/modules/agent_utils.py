"""
week2-streaming/modules/agent_utils.py

Shared utilities for ReAct agents across week5-agents/.

Provides:
  extract_tag             — extract content from an XML-style tag
  parse_agent_response    — parse a full agent response into components
  parse_action            — parse "tool_name('arg')" into (tool, arg)
  detect_stuck            — read-only check: has this (tool, arg) been seen?
  accumulate_tokens       — add a Usage object into a running totals dict
  format_token_summary    — format token totals as a readable string
  check_stuck             — mutation-based stuck-loop guard (used by existing agents)
  reflect_on_observation  — Haiku reflection step for the ReAct loop
"""

import json
import logging
import re

logger = logging.getLogger(__name__)

# ── shared regex patterns ──────────────────────────────────────────────────────
_ACTION_CALL_PAT = r"(\w+)\((.+)\)\s*$"


# ── 1. extract_tag ─────────────────────────────────────────────────────────────

def extract_tag(text: str, tag: str) -> str | None:
    """
    Extract the content of an XML-style tag from text.

    Args:
        text: The text to search.
        tag:  Tag name (e.g. "thought", "action", "final").

    Returns:
        Stripped tag content, or None if the tag is absent.
    """
    match = re.search(rf"<{tag}>(.*?)</{tag}>", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return None


# ── 2. parse_agent_response ────────────────────────────────────────────────────

def parse_agent_response(text: str) -> dict:
    """
    Parse a full agent XML response into its named components.

    Args:
        text: Raw text returned by Claude.

    Returns:
        Dict with keys:
          "thought" (str | None): content of <thought> tag
          "action"  (str | None): content of <action> tag
          "final"   (str | None): content of <final> tag
          "raw"     (str):        original text unchanged
        All of thought/action/final are None when no XML tags are found.
    """
    return {
        "thought": extract_tag(text, "thought"),
        "action":  extract_tag(text, "action"),
        "final":   extract_tag(text, "final"),
        "raw":     text,
    }


# ── 3. parse_action ────────────────────────────────────────────────────────────

def parse_action(action_text: str) -> tuple[str, str] | None:
    """
    Parse "tool_name('argument')" into (tool_name, argument).

    Handles both single and double quotes around the argument.
    The outer quote layer is stripped so the tool receives a clean string.

    Args:
        action_text: Content of an <action> tag, e.g. get_current_time("UTC").

    Returns:
        (tool_name, argument) tuple, or None if the text is unparseable.
    """
    match = re.search(_ACTION_CALL_PAT, action_text.strip(), re.DOTALL)
    if not match:
        return None
    tool_name = match.group(1).strip()
    raw_arg   = match.group(2).strip()
    if len(raw_arg) >= 2 and raw_arg[0] in ('"', "'") and raw_arg[0] == raw_arg[-1]:
        arg = raw_arg[1:-1]
    else:
        arg = raw_arg
    return (tool_name, arg)


# ── 4. detect_stuck ────────────────────────────────────────────────────────────

def detect_stuck(
    action_history: list[tuple[str, str]],
    current_tool: str,
    current_arg: str,
) -> bool:
    """
    Return True if (current_tool, current_arg) already appears in action_history.

    Read-only — does not mutate action_history. The caller is responsible for
    appending (current_tool, current_arg) to the list after calling this.

    Args:
        action_history: Previously executed (tool_name, argument) pairs.
        current_tool:   Tool name being considered for this step.
        current_arg:    Argument being passed to the tool.

    Returns:
        True if the exact (tool, arg) pair has been seen before, False otherwise.
    """
    return (current_tool, current_arg) in action_history


# ── 5. accumulate_tokens ───────────────────────────────────────────────────────

def accumulate_tokens(total: dict, new_usage) -> dict:
    """
    Add new_usage token counts into the running total dict.

    Handles all four token types tracked by the Anthropic SDK:
    input_tokens, output_tokens, cache_read_input_tokens,
    cache_creation_input_tokens.

    Args:
        total:     Running total dict (mutated in-place and returned).
                   Missing keys are initialised to 0 automatically.
        new_usage: Anthropic Usage object (attribute access).

    Returns:
        The updated total dict (same object, mutated).
    """
    total["input_tokens"] = (
        total.get("input_tokens", 0)
        + (getattr(new_usage, "input_tokens", 0) or 0)
    )
    total["output_tokens"] = (
        total.get("output_tokens", 0)
        + (getattr(new_usage, "output_tokens", 0) or 0)
    )
    total["cache_read_input_tokens"] = (
        total.get("cache_read_input_tokens", 0)
        + (getattr(new_usage, "cache_read_input_tokens", 0) or 0)
    )
    total["cache_creation_input_tokens"] = (
        total.get("cache_creation_input_tokens", 0)
        + (getattr(new_usage, "cache_creation_input_tokens", 0) or 0)
    )
    return total


# ── 6. format_token_summary ────────────────────────────────────────────────────

def format_token_summary(totals: dict, prices: dict | None = None) -> str:
    """
    Format token totals as a human-readable summary string.

    Args:
        totals: Dict with input_tokens, output_tokens, and optionally
                cache_read_input_tokens and cache_creation_input_tokens.
        prices: Optional cost-per-million-tokens dict with keys:
                "input", "output", "cache_read", "cache_write".
                When provided, appends a cost estimate to the output.

    Returns:
        Summary string, e.g.:
          "input=1234  output=567  total=1801  cost=$0.002345"
        Cache keys are omitted when zero.
    """
    inp   = totals.get("input_tokens", 0)
    out   = totals.get("output_tokens", 0)
    cr    = totals.get("cache_read_input_tokens", 0)
    cw    = totals.get("cache_creation_input_tokens", 0)
    total = inp + out

    parts = [f"input={inp}", f"output={out}", f"total={total}"]
    if cr:
        parts.append(f"cache_read={cr}")
    if cw:
        parts.append(f"cache_write={cw}")

    if prices is not None:
        cost = (
            inp * prices.get("input", 0)
            + out * prices.get("output", 0)
            + cr  * prices.get("cache_read", 0)
            + cw  * prices.get("cache_write", 0)
        ) / 1_000_000
        parts.append(f"cost=${cost:.6f}")

    return "  ".join(parts)


# ── check_stuck (mutation-based variant used by existing agents) ───────────────

def check_stuck(seen: set, key: tuple) -> bool:
    """
    Guard against stuck loops by tracking seen action keys in a set.

    If key is already in seen, returns True (stuck). Otherwise adds it
    and returns False. The set is mutated in-place — callers do not need
    to add the key separately.

    For a read-only check against a list, use detect_stuck() instead.

    Args:
        seen: Mutable set of previously executed action keys.
        key:  Current action key, typically (tool_name, tool_arg).

    Returns:
        True if the key was already present (loop detected), False otherwise.
    """
    if key in seen:
        return True
    seen.add(key)
    return False


# ── reflect_on_observation ────────────────────────────────────────────────────

_REFLECT_SYSTEM = """\
You are a reflection assistant evaluating whether an observation answers the agent's goal.
Reply with a JSON object containing exactly these keys:
  sufficient: "yes" or "no"
  missing: "" if sufficient, otherwise one sentence describing what is still needed
  suggestion: "" if sufficient, otherwise a concrete suggestion for the agent's next action
Reply with ONLY valid JSON. No explanation outside the JSON.
Return ONLY raw JSON. No markdown. No code fences.
Start with { and end with }.
Format: {"sufficient": "yes", "reason": "..."}"""


def reflect_on_observation(
    goal: str,
    step_num: int,
    action_taken: str,
    observation: str,
    steps_remaining: int,
    haiku_client,
) -> tuple[str, str, str, dict]:
    """
    Use Haiku to evaluate whether an observation is sufficient to progress toward the goal.

    Called after each OBSERVE step in the ReAct loop. If the observation is
    insufficient, returns a hint that is injected into the next agent context.

    Args:
        goal:            The user's original question or task.
        step_num:        Current loop step number (1-based).
        action_taken:    String description of what was called, e.g. 'read_file("notes.txt")'.
        observation:     The tool's output string.
        steps_remaining: Steps left before max_steps is exhausted.
        haiku_client:    APIClient instance using the Haiku model.

    Returns:
        (sufficient, missing, suggestion, usage_dict) where:
          sufficient: "yes" if the observation is enough to proceed, "no" otherwise.
          missing:    What information is still needed (empty string if sufficient).
          suggestion: Concrete next-action hint (empty string if sufficient).
          usage_dict: Token usage dict from the Haiku call.
    """
    prompt = (
        f"Goal: {goal}\n"
        f"Step {step_num} action: {action_taken}\n"
        f"Observation: {observation}\n"
        f"Steps remaining after this one: {steps_remaining}\n\n"
        "Is this observation sufficient to make progress toward the goal? "
        "If not, what is missing and what should the agent do next?"
    )

    try:
        text, usage = haiku_client.complete(
            system=_REFLECT_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=256,
            use_cache=False,
        )
        parsed     = json.loads(text.strip())
        sufficient = str(parsed.get("sufficient", "yes")).lower()
        missing    = str(parsed.get("missing", ""))
        suggestion = str(parsed.get("suggestion", ""))
    except Exception as exc:
        logger.warning(
            "reflect_on_observation failed: %s — defaulting to sufficient=yes", exc
        )
        sufficient = "yes"
        missing    = ""
        suggestion = ""
        usage      = {"input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0.0}

    return sufficient, missing, suggestion, usage
