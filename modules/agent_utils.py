"""
modules/agent_utils.py

Shared utilities for week5-agents.

Exports:
    extract_tag(text, tag)          — Return content of the first matching XML tag.
    reflect_on_observation(...)     — Evaluate a tool observation via a Haiku call.
    check_stuck(seen_actions, key)  — Stuck-loop detection and recording.
"""

import re

from modules.api_client import APIClient


def extract_tag(text: str, tag: str) -> str | None:
    """Return the content of the first matching XML tag, or None if absent."""
    pattern = rf"<{tag}>(.*?)</{tag}>"
    match = re.search(pattern, text, re.DOTALL)
    return match.group(1).strip() if match else None


def reflect_on_observation(
    goal: str,
    step_num: int,
    action_taken: str,
    observation: str,
    steps_remaining: int,
    haiku_client: APIClient,
) -> tuple[str, str, str, dict]:
    """
    Evaluate an observation via a cheap Haiku call before deciding the next action.

    Observation is truncated to 500 chars — pipeline output can be long.

    Args:
        goal: The user's original goal.
        step_num: Current loop step number.
        action_taken: The ACTION string that produced this observation.
        observation: The tool result to evaluate.
        steps_remaining: How many steps remain before max_steps.
        haiku_client: Initialised APIClient using the Haiku model.

    Returns:
        (sufficient, missing, suggestion, usage)
        sufficient: 'yes' or 'no'
        missing: what is missing, or 'nothing'
        suggestion: revised next action, or 'continue with plan'
        usage: raw usage dict from the API call
    """
    obs_preview = observation[:500] + ("..." if len(observation) > 500 else "")
    prompt = (
        f"Goal: {goal}\n"
        f"Action taken: {action_taken}\n"
        f"Observation: {obs_preview}\n"
        f"Steps remaining: {steps_remaining}\n"
        "\n"
        "Evaluate this observation:\n"
        "1. Does it fully answer what the action was meant to find?\n"
        "2. Is anything missing or unclear?\n"
        "3. Should the next step change based on what was found?\n"
        "\n"
        "Reply with:\n"
        "SUFFICIENT: <yes/no>\n"
        "MISSING: <what's missing, or 'nothing'>\n"
        "SUGGESTION: <revised next action if needed, or 'continue with plan'>"
    )
    text, usage = haiku_client.complete(
        system="You are a concise evaluator. Follow the output format exactly.",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=256,
    )

    sufficient = "yes"
    missing    = "nothing"
    suggestion = "continue with plan"

    m = re.search(r"SUFFICIENT:\s*(yes|no)", text, re.IGNORECASE)
    if m:
        sufficient = m.group(1).lower()

    m = re.search(r"MISSING:\s*(.+?)(?=\nSUGGESTION:|$)", text, re.DOTALL)
    if m:
        missing = m.group(1).strip()

    m = re.search(r"SUGGESTION:\s*(.+)", text, re.DOTALL)
    if m:
        suggestion = m.group(1).strip()

    return sufficient, missing, suggestion, usage


def check_stuck(seen_actions: set[tuple], action_key: tuple) -> bool:
    """
    Detect and record an action key for stuck-loop prevention.

    Adds action_key to seen_actions on first call; returns True on repeat.
    The caller owns the print/break/return since those vary per file.

    Args:
        seen_actions: Mutable set of previously seen action key tuples.
        action_key: The current action represented as a tuple.

    Returns:
        True if action_key was already in seen_actions (stuck), False otherwise.
    """
    if action_key in seen_actions:
        return True
    seen_actions.add(action_key)
    return False
