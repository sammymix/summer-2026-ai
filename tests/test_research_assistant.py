"""
tests/test_research_assistant.py

Unit tests for the three-layer Research Assistant capstone.
All Anthropic API calls are mocked — no network I/O.

Run with:
    pytest tests/test_research_assistant.py -v
"""

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

# ── path bootstrap ─────────────────────────────────────────────────────────────
_REPO_ROOT = Path(__file__).resolve().parent.parent
_W2 = _REPO_ROOT / "week2-streaming"
_CAPSTONE = _REPO_ROOT / "week5-agents" / "capstone"

for _p in (str(_REPO_ROOT), str(_W2), str(_CAPSTONE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Load APIClient via importlib (package name contains a dash)
_API_CLIENT_PATH = _W2 / "modules" / "api_client.py"
if "week2_streaming.modules.api_client" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "week2_streaming.modules.api_client", _API_CLIENT_PATH
    )
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["week2_streaming.modules.api_client"] = _mod
    _spec.loader.exec_module(_mod)

APIClient = sys.modules["week2_streaming.modules.api_client"].APIClient

from planner import ResearchPlanner, ResearchStep  # noqa: E402
from executor import StepExecutor, StepResult       # noqa: E402
from output_pipeline import (                       # noqa: E402
    OutputPipeline, ResearchReport, PipelineError,
)

# Load via importlib so the week5 capstone module doesn't collide with the
# same-named week7-rag/capstone/research_assistant.py that may already be
# cached in sys.modules under the bare "research_assistant" key.
_RA_PATH = _CAPSTONE / "research_assistant.py"
_RA_KEY = "week5_capstone.research_assistant"
if _RA_KEY not in sys.modules:
    _ra_spec = importlib.util.spec_from_file_location(_RA_KEY, _RA_PATH)
    _ra_mod = importlib.util.module_from_spec(_ra_spec)
    sys.modules[_RA_KEY] = _ra_mod
    _ra_spec.loader.exec_module(_ra_mod)
ResearchAssistant = sys.modules[_RA_KEY].ResearchAssistant


# ── helpers ────────────────────────────────────────────────────────────────────

def _fake_usage(input_tokens: int = 100, output_tokens: int = 50) -> dict:
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "estimated_cost_usd": 0.0005,
    }


def _mock_client(response_text: str, usage: dict | None = None) -> MagicMock:
    """Return a mock APIClient whose complete() returns (response_text, usage)."""
    client = MagicMock(spec=APIClient)
    client.complete.return_value = (response_text, usage or _fake_usage())
    return client


def _make_step(
    description: str = "Do something",
    tool_hint: str = "calculate",
    expected_output: str = "a number",
) -> ResearchStep:
    return ResearchStep(
        description=description,
        tool_hint=tool_hint,
        expected_output=expected_output,
    )


def _make_step_result(
    observation: str = "42",
    sufficient: bool = True,
    reflection: str = "Observation sufficient.",
    tokens_used: int = 150,
) -> StepResult:
    return StepResult(
        step=_make_step(),
        observation=observation,
        reflection=reflection,
        sufficient=sufficient,
        tokens_used=tokens_used,
    )


# ══════════════════════════════════════════════════════════════════════════════
# Layer 1 — ResearchPlanner
# ══════════════════════════════════════════════════════════════════════════════

class TestResearchPlannerParse:
    """Tests for _parse() via plan() — API call mocked."""

    TWO_STEP_RESPONSE = """\
STEP 1:
DO: Read the file report.txt
TOOL: read_file
EXPECT: file contents

STEP 2:
DO: Count words in the file text
TOOL: word_count
EXPECT: total word count
"""

    FOUR_STEP_RESPONSE = """\
STEP 1:
DO: Read sales.txt
TOOL: read_file
EXPECT: sales data

STEP 2:
DO: Count words in the data
TOOL: word_count
EXPECT: word count integer

STEP 3:
DO: Get current time in UTC
TOOL: get_current_time
EXPECT: ISO timestamp

STEP 4:
DO: Calculate total * 1.1
TOOL: calculate
EXPECT: result of expression
"""

    ASK_HUMAN_RESPONSE = """\
STEP 1:
DO: ask_human for clarification
TOOL: ask_human
EXPECT: clarification from user
"""

    def test_two_step_plan_count(self):
        client = _mock_client(self.TWO_STEP_RESPONSE)
        planner = ResearchPlanner(api_client=client)
        steps = planner.plan("count words in report.txt")
        assert len(steps) == 2

    def test_two_step_plan_fields(self):
        client = _mock_client(self.TWO_STEP_RESPONSE)
        planner = ResearchPlanner(api_client=client)
        steps = planner.plan("count words in report.txt")

        assert steps[0].description == "Read the file report.txt"
        assert steps[0].tool_hint == "read_file"
        assert steps[0].expected_output == "file contents"

        assert steps[1].description == "Count words in the file text"
        assert steps[1].tool_hint == "word_count"
        assert steps[1].expected_output == "total word count"

    def test_four_step_plan_count(self):
        client = _mock_client(self.FOUR_STEP_RESPONSE)
        planner = ResearchPlanner(api_client=client)
        steps = planner.plan("analyse sales data")
        assert len(steps) == 4

    def test_four_step_plan_tools(self):
        client = _mock_client(self.FOUR_STEP_RESPONSE)
        planner = ResearchPlanner(api_client=client)
        steps = planner.plan("analyse sales data")
        expected_tools = ["read_file", "word_count", "get_current_time", "calculate"]
        assert [s.tool_hint for s in steps] == expected_tools

    def test_ask_human_step_for_ambiguous_goal(self):
        client = _mock_client(self.ASK_HUMAN_RESPONSE)
        planner = ResearchPlanner(api_client=client)
        steps = planner.plan("do something")
        assert len(steps) == 1
        assert steps[0].tool_hint.lower() == "ask_human"

    def test_ask_human_step_description(self):
        client = _mock_client(self.ASK_HUMAN_RESPONSE)
        planner = ResearchPlanner(api_client=client)
        steps = planner.plan("do something")
        assert "clarification" in steps[0].description.lower() or \
               "ask_human" in steps[0].description.lower()

    def test_returns_research_step_instances(self):
        client = _mock_client(self.TWO_STEP_RESPONSE)
        planner = ResearchPlanner(api_client=client)
        steps = planner.plan("count words")
        assert all(isinstance(s, ResearchStep) for s in steps)

    def test_makes_exactly_one_api_call(self):
        client = _mock_client(self.TWO_STEP_RESPONSE)
        planner = ResearchPlanner(api_client=client)
        planner.plan("count words in report.txt")
        assert client.complete.call_count == 1

    def test_raises_on_no_steps(self):
        client = _mock_client("No steps here at all.")
        planner = ResearchPlanner(api_client=client)
        with pytest.raises(ValueError, match="STEP"):
            planner.plan("count words")

    def test_raises_on_missing_tool_field(self):
        bad_response = "STEP 1:\nDO: Read file\nEXPECT: contents\n"
        client = _mock_client(bad_response)
        planner = ResearchPlanner(api_client=client)
        with pytest.raises(ValueError, match="TOOL"):
            planner.plan("count words")

    def test_case_insensitive_step_header(self):
        response = "step 1:\nDO: Read file\nTOOL: read_file\nEXPECT: text\n"
        client = _mock_client(response)
        planner = ResearchPlanner(api_client=client)
        steps = planner.plan("read something")
        assert len(steps) == 1


# ══════════════════════════════════════════════════════════════════════════════
# Layer 2 — StepExecutor
# ══════════════════════════════════════════════════════════════════════════════

class TestStepExecutorBasic:
    """Tests for StepExecutor.execute() — happy path."""

    def test_returns_step_result_type(self):
        sonnet = _mock_client(
            '<thought>Use calculate</thought><action>calculate("2+2")</action>'
        )
        haiku = MagicMock(spec=APIClient)
        step = _make_step(tool_hint="calculate", expected_output="4")

        with patch(
            "executor.reflect_on_observation",
            return_value=("yes", "", "", _fake_usage()),
        ):
            executor = StepExecutor(sonnet_client=sonnet, haiku_client=haiku)
            result = executor.execute(step, [])

        assert isinstance(result, StepResult)

    def test_result_has_all_fields(self):
        sonnet = _mock_client(
            '<thought>Use calculate</thought><action>calculate("2+2")</action>'
        )
        haiku = MagicMock(spec=APIClient)
        step = _make_step(tool_hint="calculate")

        with patch(
            "executor.reflect_on_observation",
            return_value=("yes", "", "", _fake_usage()),
        ):
            executor = StepExecutor(sonnet_client=sonnet, haiku_client=haiku)
            result = executor.execute(step, [])

        assert result.step is step
        assert isinstance(result.observation, str)
        assert isinstance(result.reflection, str)
        assert isinstance(result.sufficient, bool)
        assert isinstance(result.tokens_used, int)

    def test_sufficient_true_when_reflection_says_yes(self):
        sonnet = _mock_client(
            '<thought>Use calculate</thought><action>calculate("2+2")</action>'
        )
        haiku = MagicMock(spec=APIClient)
        step = _make_step(tool_hint="calculate")

        with patch(
            "executor.reflect_on_observation",
            return_value=("yes", "", "", _fake_usage()),
        ):
            executor = StepExecutor(sonnet_client=sonnet, haiku_client=haiku)
            result = executor.execute(step, [])

        assert result.sufficient is True

    def test_observation_is_tool_output(self):
        sonnet = _mock_client(
            '<thought>Add</thought><action>calculate("1+1")</action>'
        )
        haiku = MagicMock(spec=APIClient)
        step = _make_step(tool_hint="calculate", expected_output="2")

        with patch(
            "executor.reflect_on_observation",
            return_value=("yes", "", "", _fake_usage()),
        ):
            executor = StepExecutor(sonnet_client=sonnet, haiku_client=haiku)
            result = executor.execute(step, [])

        # calculate("1+1") should return "2.0" or "2"
        assert "2" in result.observation

    def test_tokens_used_accumulates(self):
        sonnet = _mock_client(
            '<thought>Use calculate</thought><action>calculate("3*3")</action>',
            _fake_usage(input_tokens=80, output_tokens=40),
        )
        haiku = MagicMock(spec=APIClient)
        step = _make_step()

        reflect_usage = _fake_usage(input_tokens=60, output_tokens=30)
        with patch(
            "executor.reflect_on_observation",
            return_value=("yes", "", "", reflect_usage),
        ):
            executor = StepExecutor(sonnet_client=sonnet, haiku_client=haiku)
            result = executor.execute(step, [])

        assert result.tokens_used == (80 + 40) + (60 + 30)


class TestStepExecutorReflexion:
    """Tests for Reflexion retry behaviour."""

    def _make_executor(self, sonnet_response: str) -> StepExecutor:
        sonnet = _mock_client(sonnet_response)
        haiku = MagicMock(spec=APIClient)
        return StepExecutor(sonnet_client=sonnet, haiku_client=haiku)

    def test_retries_when_first_reflection_insufficient(self):
        """Executor should call the sonnet client twice when attempt 1 is insufficient."""
        sonnet = _mock_client(
            '<thought>Use calculate</thought><action>calculate("2+2")</action>'
        )
        haiku = MagicMock(spec=APIClient)
        step = _make_step()

        reflect_side_effects = [
            ("no", "missing detail", "try again", _fake_usage()),
            ("yes", "", "", _fake_usage()),
        ]
        with patch(
            "executor.reflect_on_observation",
            side_effect=reflect_side_effects,
        ):
            executor = StepExecutor(sonnet_client=sonnet, haiku_client=haiku)
            result = executor.execute(step, [])

        assert sonnet.complete.call_count == 2
        assert result.sufficient is True

    def test_insufficient_false_after_two_failed_attempts(self):
        """After MAX_ATTEMPTS with always-insufficient reflection, sufficient=False."""
        sonnet = _mock_client(
            '<thought>Use calculate</thought><action>calculate("2+2")</action>'
        )
        haiku = MagicMock(spec=APIClient)
        step = _make_step()

        # Both attempts return insufficient
        reflect_side_effects = [
            ("no", "still missing", "try something else", _fake_usage()),
            ("no", "still missing", "try something else", _fake_usage()),
        ]
        with patch(
            "executor.reflect_on_observation",
            side_effect=reflect_side_effects,
        ):
            executor = StepExecutor(sonnet_client=sonnet, haiku_client=haiku)
            result = executor.execute(step, [])

        assert result.sufficient is False

    def test_makes_at_most_max_attempts_api_calls(self):
        """Executor never exceeds MAX_ATTEMPTS Sonnet calls per step."""
        sonnet = _mock_client(
            '<thought>Use calculate</thought><action>calculate("2+2")</action>'
        )
        haiku = MagicMock(spec=APIClient)
        step = _make_step()

        always_insufficient = [
            ("no", "missing", "hint", _fake_usage()),
            ("no", "missing", "hint", _fake_usage()),
        ]
        with patch(
            "executor.reflect_on_observation",
            side_effect=always_insufficient,
        ):
            executor = StepExecutor(sonnet_client=sonnet, haiku_client=haiku)
            executor.execute(step, [])

        assert sonnet.complete.call_count == StepExecutor.MAX_ATTEMPTS

    def test_reflection_text_stored_on_failure(self):
        """When insufficient after retries, reflection should be the missing text."""
        sonnet = _mock_client(
            '<thought>Use calculate</thought><action>calculate("2+2")</action>'
        )
        haiku = MagicMock(spec=APIClient)
        step = _make_step()

        missing_msg = "the exact value is not given"
        with patch(
            "executor.reflect_on_observation",
            side_effect=[
                ("no", missing_msg, "try again", _fake_usage()),
                ("no", missing_msg, "try again", _fake_usage()),
            ],
        ):
            executor = StepExecutor(sonnet_client=sonnet, haiku_client=haiku)
            result = executor.execute(step, [])

        assert result.reflection == missing_msg

    def test_sufficient_reflection_is_canonical_string(self):
        sonnet = _mock_client(
            '<thought>Use calculate</thought><action>calculate("1+1")</action>'
        )
        haiku = MagicMock(spec=APIClient)
        step = _make_step()

        with patch(
            "executor.reflect_on_observation",
            return_value=("yes", "", "", _fake_usage()),
        ):
            executor = StepExecutor(sonnet_client=sonnet, haiku_client=haiku)
            result = executor.execute(step, [])

        assert result.reflection == "Observation sufficient."


# ══════════════════════════════════════════════════════════════════════════════
# Layer 3 — OutputPipeline
# ══════════════════════════════════════════════════════════════════════════════

class TestOutputPipelineStage1:
    """Stage 1: _extract_findings validates finding count matches steps."""

    def _pipeline(self, haiku_response: str) -> OutputPipeline:
        haiku = _mock_client(haiku_response)
        sonnet = MagicMock(spec=APIClient)
        return OutputPipeline(sonnet_client=sonnet, haiku_client=haiku)

    def _two_results(self) -> list[StepResult]:
        return [_make_step_result("obs1"), _make_step_result("obs2")]

    def test_stage1_returns_one_finding_per_step(self):
        pipeline = self._pipeline('{"findings": ["finding A", "finding B"]}')
        findings, tokens, cost = pipeline._extract_findings(self._two_results())
        assert len(findings) == 2

    def test_stage1_finding_content_preserved(self):
        pipeline = self._pipeline('{"findings": ["finding A", "finding B"]}')
        findings, _, _ = pipeline._extract_findings(self._two_results())
        assert findings[0] == "finding A"
        assert findings[1] == "finding B"

    def test_stage1_raises_when_count_mismatches_steps(self):
        # 3 findings but only 2 step results → PipelineError
        pipeline = self._pipeline('{"findings": ["a", "b", "c"]}')
        with pytest.raises(PipelineError, match="findings"):
            pipeline._extract_findings(self._two_results())

    def test_stage1_raises_when_findings_not_list(self):
        pipeline = self._pipeline('{"findings": "just a string"}')
        with pytest.raises(PipelineError):
            pipeline._extract_findings(self._two_results())

    def test_stage1_raises_on_empty_findings_with_nonempty_steps(self):
        pipeline = self._pipeline('{"findings": []}')
        with pytest.raises(PipelineError):
            pipeline._extract_findings(self._two_results())

    def test_stage1_strips_whitespace_from_findings(self):
        pipeline = self._pipeline('{"findings": ["  padded  ", "  also padded  "]}')
        findings, _, _ = pipeline._extract_findings(self._two_results())
        assert findings[0] == "padded"
        assert findings[1] == "also padded"


class TestOutputPipelineStage2:
    """Stage 2: _assess_confidence validates confidence value."""

    def _pipeline(self, haiku_response: str) -> OutputPipeline:
        haiku = _mock_client(haiku_response)
        sonnet = MagicMock(spec=APIClient)
        return OutputPipeline(sonnet_client=sonnet, haiku_client=haiku)

    def _findings(self) -> list[str]:
        return ["finding one", "finding two"]

    def _results(self) -> list[StepResult]:
        return [_make_step_result(sufficient=True), _make_step_result(sufficient=False)]

    def test_stage2_accepts_high(self):
        pipeline = self._pipeline('{"confidence": "high", "limitations": ""}')
        confidence, limitations, _, _ = pipeline._assess_confidence(
            self._findings(), self._results()
        )
        assert confidence == "high"

    def test_stage2_accepts_medium(self):
        pipeline = self._pipeline('{"confidence": "medium", "limitations": "some gaps"}')
        confidence, limitations, _, _ = pipeline._assess_confidence(
            self._findings(), self._results()
        )
        assert confidence == "medium"
        assert limitations == "some gaps"

    def test_stage2_accepts_low(self):
        pipeline = self._pipeline('{"confidence": "low", "limitations": "many failed"}')
        confidence, _, _, _ = pipeline._assess_confidence(
            self._findings(), self._results()
        )
        assert confidence == "low"

    def test_stage2_raises_on_invalid_confidence(self):
        pipeline = self._pipeline('{"confidence": "excellent", "limitations": ""}')
        with pytest.raises(PipelineError, match="confidence"):
            pipeline._assess_confidence(self._findings(), self._results())

    def test_stage2_raises_on_empty_confidence(self):
        pipeline = self._pipeline('{"confidence": "", "limitations": ""}')
        with pytest.raises(PipelineError):
            pipeline._assess_confidence(self._findings(), self._results())

    def test_stage2_limitations_can_be_empty_string(self):
        pipeline = self._pipeline('{"confidence": "high", "limitations": ""}')
        _, limitations, _, _ = pipeline._assess_confidence(
            self._findings(), self._results()
        )
        assert limitations == ""


class TestOutputPipelineAssemblies:
    """OutputPipeline.run() assembles a correct ResearchReport from all stages."""

    def _build_pipeline(self) -> tuple[OutputPipeline, MagicMock, MagicMock]:
        haiku = MagicMock(spec=APIClient)
        sonnet = MagicMock(spec=APIClient)
        pipeline = OutputPipeline(sonnet_client=sonnet, haiku_client=haiku)
        return pipeline, sonnet, haiku

    def test_run_returns_research_report(self):
        pipeline, sonnet, haiku = self._build_pipeline()
        step_results = [_make_step_result("obs A"), _make_step_result("obs B")]

        haiku.complete.side_effect = [
            ('{"findings": ["finding A", "finding B"]}', _fake_usage()),
            ('{"confidence": "high", "limitations": "none"}', _fake_usage()),
        ]
        sonnet.complete.return_value = (
            '{"title": "Report Title", "summary": "Two sentence summary here. Second sentence."}',
            _fake_usage(),
        )

        report = pipeline.run("test goal", step_results)
        assert isinstance(report, ResearchReport)

    def test_run_report_title_populated(self):
        pipeline, sonnet, haiku = self._build_pipeline()
        step_results = [_make_step_result("obs")]

        haiku.complete.side_effect = [
            ('{"findings": ["one finding"]}', _fake_usage()),
            ('{"confidence": "medium", "limitations": ""}', _fake_usage()),
        ]
        sonnet.complete.return_value = (
            '{"title": "My Report", "summary": "Summary text. End."}',
            _fake_usage(),
        )

        report = pipeline.run("test goal", step_results)
        assert report.title == "My Report"

    def test_run_report_findings_match_step_count(self):
        pipeline, sonnet, haiku = self._build_pipeline()
        step_results = [_make_step_result("obs1"), _make_step_result("obs2")]

        haiku.complete.side_effect = [
            ('{"findings": ["f1", "f2"]}', _fake_usage()),
            ('{"confidence": "high", "limitations": ""}', _fake_usage()),
        ]
        sonnet.complete.return_value = (
            '{"title": "T", "summary": "S. End."}',
            _fake_usage(),
        )

        report = pipeline.run("goal", step_results)
        assert len(report.findings) == 2
        assert report.findings == ["f1", "f2"]

    def test_run_report_confidence_propagated(self):
        pipeline, sonnet, haiku = self._build_pipeline()
        step_results = [_make_step_result()]

        haiku.complete.side_effect = [
            ('{"findings": ["f1"]}', _fake_usage()),
            ('{"confidence": "low", "limitations": "lots failed"}', _fake_usage()),
        ]
        sonnet.complete.return_value = (
            '{"title": "T", "summary": "S. End."}',
            _fake_usage(),
        )

        report = pipeline.run("goal", step_results)
        assert report.confidence == "low"
        assert report.limitations == "lots failed"

    def test_run_total_tokens_sums_all_stages(self):
        pipeline, sonnet, haiku = self._build_pipeline()
        step_results = [_make_step_result()]

        u = _fake_usage(input_tokens=100, output_tokens=50)  # each call: 150
        haiku.complete.side_effect = [
            ('{"findings": ["f1"]}', u),
            ('{"confidence": "high", "limitations": ""}', u),
        ]
        sonnet.complete.return_value = (
            '{"title": "T", "summary": "S. End."}',
            u,
        )

        report = pipeline.run("goal", step_results)
        assert report.total_tokens == 150 * 3

    def test_run_raises_pipeline_error_on_empty_title(self):
        pipeline, sonnet, haiku = self._build_pipeline()
        step_results = [_make_step_result()]

        haiku.complete.side_effect = [
            ('{"findings": ["f1"]}', _fake_usage()),
            ('{"confidence": "high", "limitations": ""}', _fake_usage()),
        ]
        sonnet.complete.return_value = (
            '{"title": "", "summary": "Non-empty summary."}',
            _fake_usage(),
        )

        with pytest.raises(PipelineError, match="title"):
            pipeline.run("goal", step_results)


# ══════════════════════════════════════════════════════════════════════════════
# Layer 4 — ResearchAssistant (orchestrator)
# ══════════════════════════════════════════════════════════════════════════════

class TestResearchAssistantAskHuman:
    """ResearchAssistant handles ask_human step: clarifies, then replans."""

    def _make_assistant(self) -> ResearchAssistant:
        """Build a ResearchAssistant with all APIClient construction skipped."""
        _ra_mod = sys.modules["week5_capstone.research_assistant"]
        with patch.object(_ra_mod, "APIClient"):
            assistant = ResearchAssistant()
        return assistant

    def _fake_report(self) -> ResearchReport:
        return ResearchReport(
            title="Test Report",
            summary="Summary sentence one. Sentence two.",
            findings=["finding one"],
            confidence="high",
            limitations="",
            total_tokens=300,
            cost_usd=0.003,
        )

    def test_ask_human_triggers_replan(self):
        """When plan() returns a single ask_human step, research() calls plan() again."""
        assistant = self._make_assistant()

        ambiguous_step = ResearchStep(
            description="ask_human for clarification",
            tool_hint="ask_human",
            expected_output="clarification from user",
        )
        clear_step = ResearchStep(
            description="Calculate the result",
            tool_hint="calculate",
            expected_output="a number",
        )

        assistant.planner.plan = MagicMock(
            side_effect=[
                [ambiguous_step],
                [clear_step],
            ]
        )
        assistant.executor.execute = MagicMock(
            return_value=_make_step_result("42")
        )
        assistant.pipeline.run = MagicMock(return_value=self._fake_report())

        _ra_mod = sys.modules["week5_capstone.research_assistant"]
        with patch.object(_ra_mod, "_ask_human", return_value="more detail"):
            assistant.research("ambiguous goal")

        assert assistant.planner.plan.call_count == 2

    def test_ask_human_replan_incorporates_clarification(self):
        """After clarification, the second plan() call receives the updated goal."""
        assistant = self._make_assistant()

        ambiguous_step = ResearchStep(
            description="ask_human for clarification",
            tool_hint="ask_human",
            expected_output="clarification",
        )
        clear_step = ResearchStep(
            description="Read the file",
            tool_hint="read_file",
            expected_output="contents",
        )

        assistant.planner.plan = MagicMock(
            side_effect=[[ambiguous_step], [clear_step]]
        )
        assistant.executor.execute = MagicMock(
            return_value=_make_step_result("file contents")
        )
        assistant.pipeline.run = MagicMock(return_value=self._fake_report())

        _ra_mod = sys.modules["week5_capstone.research_assistant"]
        with patch.object(_ra_mod, "_ask_human", return_value="use notes.txt"):
            assistant.research("vague goal")

        second_call_goal = assistant.planner.plan.call_args_list[1][0][0]
        assert "vague goal" in second_call_goal
        assert "use notes.txt" in second_call_goal

    def test_normal_goal_does_not_trigger_replan(self):
        """A non-ambiguous plan (2+ steps) calls plan() exactly once."""
        assistant = self._make_assistant()

        steps = [_make_step("Step 1"), _make_step("Step 2")]
        assistant.planner.plan = MagicMock(return_value=steps)
        assistant.executor.execute = MagicMock(
            return_value=_make_step_result()
        )
        assistant.pipeline.run = MagicMock(return_value=self._fake_report())

        assistant.research("clear goal")

        assert assistant.planner.plan.call_count == 1

    def test_research_returns_research_report(self):
        """research() must return the ResearchReport from the pipeline."""
        assistant = self._make_assistant()
        expected_report = self._fake_report()

        assistant.planner.plan = MagicMock(return_value=[_make_step()])
        assistant.executor.execute = MagicMock(
            return_value=_make_step_result()
        )
        assistant.pipeline.run = MagicMock(return_value=expected_report)

        result = assistant.research("any goal")
        assert result is expected_report

    def test_executor_called_once_per_step(self):
        """StepExecutor.execute is called exactly len(steps) times."""
        assistant = self._make_assistant()
        steps = [_make_step(f"Step {i}") for i in range(3)]

        assistant.planner.plan = MagicMock(return_value=steps)
        assistant.executor.execute = MagicMock(
            return_value=_make_step_result()
        )
        assistant.pipeline.run = MagicMock(return_value=self._fake_report())

        assistant.research("three-step goal")
        assert assistant.executor.execute.call_count == 3

    def test_observations_passed_to_subsequent_steps(self):
        """Each step receives all previous observations in previous_observations.

        research_assistant passes the same list object to every execute() call
        and appends to it after each step — so we must snapshot at call time
        via a side_effect closure, not via call_args_list (which holds references).
        """
        assistant = self._make_assistant()

        steps = [_make_step("step1"), _make_step("step2"), _make_step("step3")]
        obs = ["obs_one", "obs_two", "obs_three"]
        captured_prior: list[list[str]] = []

        results = [
            _make_step_result(observation=obs[0]),
            _make_step_result(observation=obs[1]),
            _make_step_result(observation=obs[2]),
        ]
        result_iter = iter(results)

        def _capture_and_return(step, previous_observations):
            captured_prior.append(list(previous_observations))  # snapshot copy
            return next(result_iter)

        assistant.planner.plan = MagicMock(return_value=steps)
        assistant.executor.execute = MagicMock(side_effect=_capture_and_return)
        assistant.pipeline.run = MagicMock(return_value=self._fake_report())

        assistant.research("multi-step goal")

        assert captured_prior[0] == []
        assert captured_prior[1] == [obs[0]]
        assert captured_prior[2] == [obs[0], obs[1]]
