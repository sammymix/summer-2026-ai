"""
week8-multiagent/base_worker.py

Foundation layer for the multi-agent document research system.

Provides:
  WorkerDefinition  — configuration dataclass for a worker agent
  WorkerResult      — structured output returned by every worker
  BaseWorker        — ReAct loop with XML tags, tool dispatch, structured output
"""

import json
import logging
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "week2-streaming"))

from modules.api_client import APIClient
from modules.agent_utils import extract_tag, parse_action

logger = logging.getLogger(__name__)

_RESULT_FORMAT_SUFFIX = """

You are working on a specific task. Use the available tools to gather information, then return your findings.

To call a tool:
<thought>I need to find X</thought>
<action>tool_name("your argument here")</action>

You will receive the result as an <observation>. Call tools as many times as needed.

When you have enough information, return your findings in this EXACT format:
<thought>I have completed the task because...</thought>
<result>
{
  "status": "success",
  "result": <your findings here>,
  "confidence": "high|medium|low",
  "sources": ["source1", "source2"]
}
</result>

The result field must contain valid JSON.
Return <result> when you have enough information."""


def _build_tool_instructions(definition: "WorkerDefinition") -> str:
    """Build a tool listing to inject into the system prompt."""
    if not definition.tool_functions:
        return ""
    lines = ["\nAvailable tools:"]
    for tool in definition.tools:
        lines.append(f"- {tool['name']}: {tool.get('description', '')}")
    return "\n".join(lines)


@dataclass
class WorkerDefinition:
    name: str
    description: str
    system_prompt: str
    tools: list[dict]
    tool_functions: dict[str, callable]
    model: str = "claude-sonnet-4-5"
    max_steps: int = 6


@dataclass
class WorkerResult:
    status: str        # 'success' | 'failure' | 'partial'
    result: dict | str
    confidence: str    # 'high' | 'medium' | 'low'
    sources: list[str]
    steps_taken: int
    tokens_used: int
    worker_name: str


class BaseWorker:
    """
    Generic ReAct worker that drives a Claude model via XML tags.

    The worker loops up to definition.max_steps times. Each iteration:
      1. Sends messages to Claude.
      2. Checks for <result> — returns a WorkerResult immediately if found.
      3. Checks for <action> — executes the tool and appends the observation.
      4. If neither tag appears, prompts Claude to continue.
    """

    def __init__(self, definition: WorkerDefinition, max_retries: int = 2) -> None:
        self._def = definition
        self._api = APIClient(model=definition.model)
        self._max_retries = max_retries

    def run(self, task: str) -> WorkerResult:
        """
        Execute the task and return a WorkerResult.

        Args:
            task: Natural-language task description for this worker.

        Returns:
            WorkerResult with status 'success', 'partial', or 'failure'.
        """
        system = self._def.system_prompt + _build_tool_instructions(self._def) + _RESULT_FORMAT_SUFFIX
        messages: list[dict] = [{"role": "user", "content": task}]
        total_input = 0
        total_output = 0
        steps = 0

        try:
            for step in range(self._def.max_steps):
                steps = step + 1

                text, usage = self._api.complete(
                    system=system,
                    messages=messages,
                    max_tokens=2048,
                    use_cache=False,
                    stop_sequences=["</action>"],
                )
                total_input += usage.get("input_tokens", 0)
                total_output += usage.get("output_tokens", 0)

                # Restore the stop token so extract_tag can find </action>
                if "<action>" in text and "</action>" not in text:
                    text = text + "</action>"

                messages.append({"role": "assistant", "content": text})

                result_tag = extract_tag(text, "result")
                if result_tag:
                    parsed: dict | None = None
                    try:
                        parsed = json.loads(result_tag)
                    except json.JSONDecodeError:
                        m = re.search(r"\{.*\}", result_tag, re.DOTALL)
                        if m:
                            try:
                                parsed = json.loads(m.group())
                            except json.JSONDecodeError:
                                parsed = None
                    if parsed is None:
                        return WorkerResult(
                            status="failure",
                            result="Worker returned a <result> tag with unparseable JSON.",
                            confidence="low",
                            sources=[],
                            steps_taken=steps,
                            tokens_used=total_input + total_output,
                            worker_name=self._def.name,
                        )
                    return WorkerResult(
                        status=parsed.get("status", "success"),
                        result=parsed.get("result", parsed),
                        confidence=parsed.get("confidence", "medium"),
                        sources=parsed.get("sources", []),
                        steps_taken=steps,
                        tokens_used=total_input + total_output,
                        worker_name=self._def.name,
                    )

                action_tag = extract_tag(text, "action")
                if action_tag:
                    observation = self._execute_tool(action_tag)
                    messages.append({
                        "role": "user",
                        "content": f"<observation>{observation}</observation>",
                    })
                    continue

                # No <result> and no <action> — nudge Claude forward
                messages.append({
                    "role": "user",
                    "content": "Continue. Use a tool or return <result> when ready.",
                })

            # Exhausted max_steps without a <result>
            return WorkerResult(
                status="partial",
                result="Max steps reached without completing the task.",
                confidence="low",
                sources=[],
                steps_taken=steps,
                tokens_used=total_input + total_output,
                worker_name=self._def.name,
            )

        except Exception as exc:
            logger.exception("BaseWorker '%s' run() failed: %s", self._def.name, exc)
            return WorkerResult(
                status="failure",
                result=str(exc),
                confidence="low",
                sources=[],
                steps_taken=steps,
                tokens_used=total_input + total_output,
                worker_name=self._def.name,
            )

    def run_with_retry(self, task: str) -> WorkerResult:
        """
        Run the task, retrying on non-success up to self._max_retries times.

        Each retry reformulates the task to tell the worker what went wrong
        and asks it to try a more focused approach.  The last result is
        returned regardless of status once retries are exhausted.

        Args:
            task: Natural-language task description for this worker.

        Returns:
            WorkerResult from the first successful attempt, or the final
            attempt's result if all retries fail.
        """
        current_task = task
        result: WorkerResult | None = None

        for attempt in range(self._max_retries + 1):
            result = self.run(current_task)

            if result.status == "success":
                return result

            if attempt < self._max_retries:
                print(
                    f"  [RETRY] {self._def.name} "
                    f"attempt {attempt + 2}/{self._max_retries + 1} "
                    f"(prev status: {result.status})"
                )
                current_task = (
                    f"Previous attempt failed with status: {result.status}\n"
                    f"Original task: {task}\n"
                    f"Please try again with a more focused approach. "
                    f"If the information is not available, explicitly "
                    f"return status='failure' with a clear explanation."
                )

        return result  # type: ignore[return-value]  # always set after loop

    def _execute_tool(self, action_text: str) -> str:
        """
        Parse an <action> tag and dispatch to the matching tool function.

        Args:
            action_text: Raw content of the <action> tag,
                         e.g. search_documents("retrieval augmented generation").

        Returns:
            Tool output as a string, or an ERROR: prefixed string on failure.
            Never raises — all errors are returned as strings for Claude to read.
        """
        parsed = parse_action(action_text)
        if parsed is None:
            return f"ERROR: Could not parse action: {action_text!r}"

        tool_name, arg = parsed
        fn = self._def.tool_functions.get(tool_name)
        if fn is None:
            available = ", ".join(self._def.tool_functions.keys()) or "(none)"
            return f"ERROR: Unknown tool '{tool_name}'. Available: {available}"

        try:
            return str(fn(arg))
        except Exception as exc:
            return f"ERROR: Tool '{tool_name}' raised {type(exc).__name__}: {exc}"
