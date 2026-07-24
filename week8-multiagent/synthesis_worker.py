"""
week8-multiagent/synthesis_worker.py

Factory for a SynthesisWorker that turns research findings and
verified facts into a structured, cited report.
"""

from base_worker import WorkerDefinition

_SYSTEM_PROMPT = (
    "You are a research synthesis specialist. You receive research "
    "findings and produce clear, structured reports.\n\n"
    "Your output must be:\n"
    "- Factually grounded (only state what the research supports)\n"
    "- Well-organized (clear sections, logical flow)\n"
    "- Properly cited (note which document supports each claim)\n"
    "- Appropriately confident (hedge uncertain claims)\n\n"
    "Do NOT add information beyond what you receive.\n"
    "Do NOT use your general knowledge to fill gaps."
)

# Overrides the generic _RESULT_FORMAT_SUFFIX shape with the specific
# synthesis schema.  BaseWorker appends _RESULT_FORMAT_SUFFIX after this,
# which reinforces the XML mechanics without conflicting on field names.
_RESULT_FORMAT_OVERRIDE = """

Return your report in this EXACT format — no preamble, no prose outside the tags:
<thought>I have synthesized the findings into a structured report.</thought>
<result>
{
  "status": "success",
  "result": {
    "report": "<the complete formatted report as a single string>",
    "section_count": <integer number of top-level sections>,
    "word_count": <integer word count of the report field>
  },
  "confidence": "high | medium | low",
  "sources": ["<document names cited in the report>"]
}
</result>"""


def create_synthesis_worker() -> WorkerDefinition:
    """
    Build a WorkerDefinition for the SynthesisWorker.

    The synthesizer has no tools — it processes whatever content is
    passed in the task string and returns a formatted report in one
    generation step.  BaseWorker will find <result> on step 1 and
    return immediately without entering the tool-dispatch branch.

    Returns:
        WorkerDefinition configured for report synthesis with Sonnet.
    """
    return WorkerDefinition(
        name="synthesizer",
        description=(
            "Writes structured reports from research findings. "
            "Given retrieved facts and verified claims, produces a "
            "well-organized, readable report. Use as the final step "
            "after retrieval and fact-checking are complete."
        ),
        system_prompt=_SYSTEM_PROMPT + _RESULT_FORMAT_OVERRIDE,
        tools=[],
        tool_functions={},
        model="claude-sonnet-4-5",
        max_steps=1,
    )
