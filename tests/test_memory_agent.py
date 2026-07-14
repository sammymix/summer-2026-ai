"""
tests/test_memory_agent.py

Unit tests for week6-memory/memory_agent.py.

All API calls (APIClient) and MemoryStore are mocked throughout —
no network calls, no ChromaDB, no sentence-transformers downloads.
"""
import os
import sys

# Inject path so memory_agent.py can resolve its own imports first.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week6-memory"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week2-streaming"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "week5-agents"))

import pytest
from unittest.mock import MagicMock, patch, call


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

def _make_memory_store(count: int = 0, search_results: list | None = None) -> MagicMock:
    """Return a MagicMock that behaves like a MemoryStore."""
    ms = MagicMock()
    ms.count.return_value = count
    ms.search.return_value = search_results if search_results is not None else []
    ms.save.return_value = "abcdef12-0000-0000-0000-000000000000"
    ms.format_for_prompt.return_value = "1. Paris is the capital of France [similarity: 0.92]"
    return ms


def _make_api_client(response_text: str = "", input_tokens: int = 10, output_tokens: int = 5) -> MagicMock:
    """Return a MagicMock that behaves like an APIClient."""
    client = MagicMock()
    usage = {"input_tokens": input_tokens, "output_tokens": output_tokens}
    client.complete.return_value = (response_text, usage)
    return client


def _make_agent(
    memory_store: MagicMock | None = None,
    sonnet_response: str = "<thought>done</thought><final>answer</final>",
    haiku_response: str = "SKIP",
) -> tuple:
    """
    Construct a MemoryAgent with fully mocked internals.

    Returns (agent, memory_store, sonnet_client, haiku_client).
    """
    if memory_store is None:
        memory_store = _make_memory_store()

    with patch("memory_agent.APIClient") as MockAPIClient:
        sonnet_client = _make_api_client(response_text=sonnet_response)
        haiku_client = _make_api_client(response_text=haiku_response)
        MockAPIClient.side_effect = [sonnet_client, haiku_client]

        from memory_agent import MemoryAgent
        agent = MemoryAgent(memory_store=memory_store)

    return agent, memory_store, sonnet_client, haiku_client


# ---------------------------------------------------------------------------
# Initialisation
# ---------------------------------------------------------------------------

class TestMemoryAgentInit:
    def test_tool_list_has_six_entries(self):
        """MemoryAgent._tool_functions must contain exactly 6 tools."""
        agent, *_ = _make_agent()
        assert len(agent._tool_functions) == 6

    def test_tool_list_contains_four_react_tools(self):
        """The four inherited react_agent tools must be present."""
        agent, *_ = _make_agent()
        for name in ("get_current_time", "calculate", "read_file", "word_count"):
            assert name in agent._tool_functions, f"Missing tool: {name}"

    def test_tool_list_contains_remember_and_recall(self):
        """remember and recall must be present."""
        agent, *_ = _make_agent()
        assert "remember" in agent._tool_functions
        assert "recall" in agent._tool_functions


# ---------------------------------------------------------------------------
# remember() tool
# ---------------------------------------------------------------------------

class TestRememberTool:
    def test_remember_saves_to_memory_store(self):
        """remember() must call memory_store.save() with the fact."""
        from memory_agent import remember
        ms = _make_memory_store()

        remember("Paris is the capital of France", ms)

        ms.save.assert_called_once()
        saved_text = ms.save.call_args[0][0]
        assert saved_text == "Paris is the capital of France"

    def test_remember_returns_confirmation_string(self):
        """remember() must return a non-empty confirmation string."""
        from memory_agent import remember
        ms = _make_memory_store()
        ms.save.return_value = "abcdef12-0000-0000-0000-000000000000"

        result = remember("Some fact", ms)

        assert isinstance(result, str)
        assert len(result) > 0
        assert "Some fact" in result

    def test_remember_includes_short_id_in_result(self):
        """remember() must include the first 8 chars of the memory id."""
        from memory_agent import remember
        ms = _make_memory_store()
        ms.save.return_value = "abcdef12-0000-0000-0000-000000000000"

        result = remember("fact", ms)

        assert "abcdef12" in result

    def test_remember_passes_metadata_with_source_agent(self):
        """remember() must pass metadata with source='agent'."""
        from memory_agent import remember
        ms = _make_memory_store()

        remember("any fact", ms)

        _, kwargs = ms.save.call_args
        metadata = kwargs.get("metadata") or ms.save.call_args[1].get("metadata") or ms.save.call_args[0][1] if len(ms.save.call_args[0]) > 1 else ms.save.call_args.kwargs.get("metadata")
        # Accept either positional or keyword
        call_kwargs = ms.save.call_args.kwargs
        call_args = ms.save.call_args.args
        if "metadata" in call_kwargs:
            assert call_kwargs["metadata"]["source"] == "agent"
        else:
            # metadata is second positional arg
            assert call_args[1]["source"] == "agent"


# ---------------------------------------------------------------------------
# recall() tool
# ---------------------------------------------------------------------------

class TestRecallTool:
    def test_recall_calls_search(self):
        """recall() must call memory_store.search() with the query."""
        from memory_agent import recall
        ms = _make_memory_store(search_results=[
            {"id": "1", "text": "Paris is the capital", "metadata": {}, "distance": 0.05}
        ])

        recall("capital of France", ms)

        ms.search.assert_called_once_with("capital of France", k=3)

    def test_recall_returns_format_for_prompt_result(self):
        """recall() must return the result of format_for_prompt() when results exist."""
        from memory_agent import recall
        ms = _make_memory_store(search_results=[
            {"id": "1", "text": "Paris is the capital", "metadata": {}, "distance": 0.05}
        ])
        ms.format_for_prompt.return_value = "1. Paris is the capital [similarity: 0.95]"

        result = recall("capital of France", ms)

        assert result == "1. Paris is the capital [similarity: 0.95]"

    def test_recall_returns_no_memories_when_empty(self):
        """recall() must return the no-memories sentinel when search returns []."""
        from memory_agent import recall
        ms = _make_memory_store(search_results=[])

        result = recall("anything", ms)

        assert result == "No relevant memories found."

    def test_recall_does_not_call_format_for_prompt_when_empty(self):
        """recall() must not call format_for_prompt() when search returns nothing."""
        from memory_agent import recall
        ms = _make_memory_store(search_results=[])

        recall("anything", ms)

        ms.format_for_prompt.assert_not_called()


# ---------------------------------------------------------------------------
# _inject_memory_context()
# ---------------------------------------------------------------------------

class TestInjectMemoryContext:
    def test_returns_empty_string_when_no_memories(self):
        """_inject_memory_context() must return '' when memory is empty."""
        agent, ms, *_ = _make_agent()
        ms.count.return_value = 0

        result = agent._inject_memory_context("any goal")

        assert result == ""
        ms.search.assert_not_called()

    def test_returns_empty_string_when_all_below_threshold(self):
        """_inject_memory_context() must return '' when no result exceeds similarity > 0.15."""
        # distance > 0.85 means similarity = 1 - distance < 0.15
        low_relevance = [
            {"id": "1", "text": "unrelated text", "metadata": {}, "distance": 0.90}
        ]
        ms = _make_memory_store(count=1, search_results=low_relevance)
        agent, ms, *_ = _make_agent(memory_store=ms)

        result = agent._inject_memory_context("some goal")

        assert result == ""

    def test_returns_formatted_string_when_memories_pass_threshold(self):
        """_inject_memory_context() must return formatted context when similarity > 0.15."""
        relevant = [
            {"id": "1", "text": "Paris is the capital of France", "metadata": {}, "distance": 0.05}
        ]
        ms = _make_memory_store(count=1, search_results=relevant)
        ms.format_for_prompt.return_value = "1. Paris is the capital of France [similarity: 0.95]"
        agent, ms, *_ = _make_agent(memory_store=ms)

        result = agent._inject_memory_context("capital of France")

        assert "Relevant context from memory:" in result
        assert "Paris is the capital of France" in result

    def test_searches_with_goal_text(self):
        """_inject_memory_context() must pass the goal to search()."""
        relevant = [
            {"id": "1", "text": "some memory", "metadata": {}, "distance": 0.10}
        ]
        ms = _make_memory_store(count=1, search_results=relevant)
        agent, ms, *_ = _make_agent(memory_store=ms)

        agent._inject_memory_context("What is the population of France?")

        ms.search.assert_called_once_with("What is the population of France?", k=3)

    def test_similarity_boundary_below_threshold_excluded(self):
        """A result with distance=0.86 (similarity=0.14) must be excluded (< 0.15)."""
        boundary = [
            {"id": "1", "text": "boundary case", "metadata": {}, "distance": 0.86}
        ]
        ms = _make_memory_store(count=1, search_results=boundary)
        agent, ms, *_ = _make_agent(memory_store=ms)

        result = agent._inject_memory_context("goal")

        assert result == ""


# ---------------------------------------------------------------------------
# _auto_save_observation()
# ---------------------------------------------------------------------------

class TestAutoSaveObservation:
    def test_saves_when_haiku_returns_save(self):
        """_auto_save_observation() must save to memory when Haiku says SAVE."""
        ms = _make_memory_store()
        agent, ms, sonnet_client, haiku_client = _make_agent(memory_store=ms)
        haiku_client.complete.return_value = ("SAVE\nReason: reusable fact", {"input_tokens": 5, "output_tokens": 3})

        result = agent._auto_save_observation("The Eiffel Tower is 330m tall", 'read_file("eiffel.txt")')

        assert result is True
        ms.save.assert_called_once()
        saved_text = ms.save.call_args[0][0]
        assert "Eiffel Tower" in saved_text

    def test_skips_when_haiku_returns_skip(self):
        """_auto_save_observation() must not save when Haiku says SKIP."""
        ms = _make_memory_store()
        agent, ms, sonnet_client, haiku_client = _make_agent(memory_store=ms)
        haiku_client.complete.return_value = ("SKIP\nReason: calculation detail", {"input_tokens": 5, "output_tokens": 3})

        result = agent._auto_save_observation("2 + 2 = 4", 'calculate("2+2")')

        assert result is False
        ms.save.assert_not_called()

    def test_returns_false_on_api_error(self):
        """_auto_save_observation() must return False (not raise) when Haiku call fails."""
        ms = _make_memory_store()
        agent, ms, sonnet_client, haiku_client = _make_agent(memory_store=ms)
        haiku_client.complete.side_effect = Exception("Network error")

        result = agent._auto_save_observation("any observation", "any step")

        assert result is False
        ms.save.assert_not_called()

    def test_save_called_with_auto_metadata(self):
        """_auto_save_observation() must pass metadata with source='auto'."""
        ms = _make_memory_store()
        agent, ms, sonnet_client, haiku_client = _make_agent(memory_store=ms)
        haiku_client.complete.return_value = ("SAVE\nReason: useful", {"input_tokens": 5, "output_tokens": 3})

        agent._auto_save_observation("some observation", "some step")

        call_kwargs = ms.save.call_args.kwargs
        call_args = ms.save.call_args.args
        if "metadata" in call_kwargs:
            metadata = call_kwargs["metadata"]
        else:
            metadata = call_args[1]
        assert metadata["source"] == "auto"

    def test_save_not_called_when_response_is_skip_uppercase(self):
        """SKIP (case-insensitive) must not trigger a save."""
        ms = _make_memory_store()
        agent, ms, sonnet_client, haiku_client = _make_agent(memory_store=ms)
        haiku_client.complete.return_value = ("skip", {"input_tokens": 5, "output_tokens": 3})

        result = agent._auto_save_observation("observation", "step")

        assert result is False
        ms.save.assert_not_called()


# ---------------------------------------------------------------------------
# run() — history reset and memory injection
# ---------------------------------------------------------------------------

class TestRun:
    def _make_agent_for_run(
        self,
        memory_store: MagicMock,
        sonnet_responses: list[tuple[str, dict]],
        haiku_response: str = "SKIP",
    ):
        """
        Build a MemoryAgent where the Sonnet client returns multiple responses
        in sequence and the Haiku client is pre-configured.
        """
        with patch("memory_agent.APIClient") as MockAPIClient:
            sonnet_client = MagicMock()
            sonnet_client.complete.side_effect = sonnet_responses

            haiku_client = MagicMock()
            haiku_usage = {"input_tokens": 5, "output_tokens": 3}
            haiku_client.complete.return_value = (haiku_response, haiku_usage)

            MockAPIClient.side_effect = [sonnet_client, haiku_client]

            from memory_agent import MemoryAgent
            agent = MemoryAgent(memory_store=memory_store)

        return agent, sonnet_client, haiku_client

    def test_run_resets_history_between_calls(self):
        """Each run() call must start with a fresh single-message history."""
        ms = _make_memory_store(count=0)
        final_usage = {"input_tokens": 10, "output_tokens": 5}
        reflect_usage = {"input_tokens": 5, "output_tokens": 3}

        # Two sequential goals — each should see only its own message in history.
        sonnet_responses = [
            ("<thought>done</thought><final>answer1</final>", final_usage),
            ("<thought>done</thought><final>answer2</final>", final_usage),
        ]
        haiku_responses = [
            ("sufficient\nno missing\nno suggestion", reflect_usage),
            ("sufficient\nno missing\nno suggestion", reflect_usage),
        ]

        with patch("memory_agent.APIClient") as MockAPIClient:
            sonnet_client = MagicMock()
            sonnet_client.complete.side_effect = sonnet_responses

            haiku_client = MagicMock()
            haiku_client.complete.side_effect = haiku_responses

            MockAPIClient.side_effect = [sonnet_client, haiku_client]

            from memory_agent import MemoryAgent
            agent = MemoryAgent(memory_store=ms)

        with patch("memory_agent.reflect_on_observation") as mock_reflect:
            mock_reflect.return_value = ("yes", None, None, reflect_usage)
            agent.run("goal one")
            first_call_messages = sonnet_client.complete.call_args_list[0].kwargs.get(
                "messages"
            ) or sonnet_client.complete.call_args_list[0].args[1] if len(
                sonnet_client.complete.call_args_list[0].args
            ) > 1 else sonnet_client.complete.call_args_list[0].kwargs["messages"]

            agent.run("goal two")
            second_call_messages = sonnet_client.complete.call_args_list[1].kwargs.get(
                "messages"
            ) or sonnet_client.complete.call_args_list[1].args[1] if len(
                sonnet_client.complete.call_args_list[1].args
            ) > 1 else sonnet_client.complete.call_args_list[1].kwargs["messages"]

        # Each initial call should see exactly one user message.
        assert first_call_messages[0]["content"] == "goal one"
        assert second_call_messages[0]["content"] == "goal two"
        assert len(first_call_messages) == 1
        assert len(second_call_messages) == 1

    def test_run_injects_memory_context_into_system_prompt(self):
        """run() must include memory context in the system prompt when memories exist."""
        relevant = [
            {"id": "1", "text": "Paris is the capital of France", "metadata": {}, "distance": 0.05}
        ]
        ms = _make_memory_store(count=1, search_results=relevant)
        ms.format_for_prompt.return_value = "1. Paris is the capital of France [similarity: 0.95]"

        final_usage = {"input_tokens": 10, "output_tokens": 5}
        reflect_usage = {"input_tokens": 5, "output_tokens": 3}

        with patch("memory_agent.APIClient") as MockAPIClient:
            sonnet_client = MagicMock()
            sonnet_client.complete.return_value = (
                "<thought>I recall</thought><final>Paris</final>",
                final_usage,
            )

            haiku_client = MagicMock()
            haiku_client.complete.return_value = ("SKIP", reflect_usage)

            MockAPIClient.side_effect = [sonnet_client, haiku_client]

            from memory_agent import MemoryAgent
            agent = MemoryAgent(memory_store=ms)

        with patch("memory_agent.reflect_on_observation") as mock_reflect:
            mock_reflect.return_value = ("yes", None, None, reflect_usage)
            agent.run("What is the capital of France?")

        # The system prompt (first positional/keyword arg to complete()) must
        # contain the injected memory text.
        call_kwargs = sonnet_client.complete.call_args.kwargs
        call_args = sonnet_client.complete.call_args.args
        system_prompt = call_kwargs.get("system") or (call_args[0] if call_args else "")
        assert "Relevant context from memory:" in system_prompt
        assert "Paris is the capital of France" in system_prompt

    def test_run_returns_empty_string_for_empty_goal(self):
        """run() must return '' and skip the loop when goal is whitespace."""
        ms = _make_memory_store()
        agent, *_ = _make_agent(memory_store=ms)

        result = agent.run("   ")

        assert result == ""

    def test_run_no_memory_injection_when_store_empty(self):
        """run() must not inject memory context when the store is empty."""
        ms = _make_memory_store(count=0)

        final_usage = {"input_tokens": 10, "output_tokens": 5}
        reflect_usage = {"input_tokens": 5, "output_tokens": 3}

        with patch("memory_agent.APIClient") as MockAPIClient:
            sonnet_client = MagicMock()
            sonnet_client.complete.return_value = (
                "<thought>done</thought><final>42</final>",
                final_usage,
            )
            haiku_client = MagicMock()
            haiku_client.complete.return_value = ("SKIP", reflect_usage)
            MockAPIClient.side_effect = [sonnet_client, haiku_client]

            from memory_agent import MemoryAgent
            agent = MemoryAgent(memory_store=ms)

        with patch("memory_agent.reflect_on_observation") as mock_reflect:
            mock_reflect.return_value = ("yes", None, None, reflect_usage)
            agent.run("What is 6 times 7?")

        call_kwargs = sonnet_client.complete.call_args.kwargs
        call_args = sonnet_client.complete.call_args.args
        system_prompt = call_kwargs.get("system") or (call_args[0] if call_args else "")
        assert "Relevant context from memory:" not in system_prompt
