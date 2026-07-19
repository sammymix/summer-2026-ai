"""
week6-memory/episode_extractor.py

Extracts key facts from agent run data and builds Episode records
for storage in EpisodeStore.
"""

import json
import logging
import uuid
from datetime import datetime
from pathlib import Path
import sys

# ── path setup ────────────────────────────────────────────────────────────────
_REPO_ROOT = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(_REPO_ROOT / "week2-streaming"))
sys.path.insert(0, str(Path(__file__).parent.resolve()))

from modules.api_client import APIClient, APIError  # noqa: E402
from episode_store import Episode                   # noqa: E402

logger = logging.getLogger(__name__)


class EpisodeExtractor:
    """
    Extracts key facts from agent run data and assembles Episode records.

    Uses a single Haiku call to distil reusable facts from a completed
    agent run — keeping only information worth recalling in future sessions.
    """

    def __init__(self, model: str = "claude-haiku-4-5") -> None:
        """
        Initialize the extractor.

        Args:
            model: Claude model to use for key-fact extraction.
                Defaults to Haiku for cost efficiency — runs once per episode.
        """
        self._client = APIClient(model=model)
        self._model = model
        logger.info("EpisodeExtractor ready — model=%s", model)

    def extract_key_facts(
        self,
        goal: str,
        observations: list[str],
        final_answer: str,
    ) -> list[str]:
        """
        Call Haiku once to extract 2-5 reusable key facts from a run.

        Args:
            goal: The original research goal or question.
            observations: List of tool observation strings collected during the run.
            final_answer: The agent's final answer text.

        Returns:
            List of fact strings (2-5 items). Falls back to
            [final_answer[:200]] if the model response cannot be parsed as JSON.
        """
        observations_formatted = (
            "\n".join(f"- {obs}" for obs in observations)
            if observations
            else "(none)"
        )

        prompt = (
            "Extract 2-5 key facts from this research session that "
            "would be useful to remember for future similar questions.\n\n"
            f"Goal: {goal}\n"
            f"Observations: {observations_formatted}\n"
            f"Final answer: {final_answer}\n\n"
            "Return ONLY raw JSON. No markdown. No code fences. No backticks. "
            "Start your response with [ and end with ].\n"
            'Example: ["Python 3.14.6 released June 2026", '
            '"Official release notes at python.org/downloads"]\n'
            'Output format: ["fact one", "fact two"]\n\n'
            "Only include facts, not process notes.\n"
            "Exclude: file paths, calculation steps, error messages."
        )

        try:
            text, usage = self._client.complete(
                system="You extract concise, reusable facts from research sessions.",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=256,
                use_cache=False,
            )
            logger.debug(
                "extract_key_facts() input=%d output=%d",
                usage["input_tokens"],
                usage["output_tokens"],
            )
            facts = json.loads(text.strip())
            if isinstance(facts, list) and all(isinstance(f, str) for f in facts):
                return facts
            logger.warning("extract_key_facts() response not a list[str] — falling back")
        except (json.JSONDecodeError, APIError, Exception) as exc:
            logger.warning("extract_key_facts() failed (%s) — falling back", exc)

        return [final_answer[:200]]

    def create_episode(
        self,
        goal: str,
        observations: list[str],
        tools_used: list[str],
        final_answer: str,
        steps_taken: int,
        duration_seconds: float,
        total_tokens: int,
        success: bool,
    ) -> Episode:
        """
        Build a complete Episode record from agent run data.

        Calls extract_key_facts() to distil reusable facts via Haiku,
        then assembles the Episode dataclass.

        Args:
            goal: The original user goal or question.
            observations: Tool observation strings collected during the run.
            tools_used: List of tool names invoked (may include duplicates).
            final_answer: The agent's final answer text.
            steps_taken: Number of ReAct loop iterations executed.
            duration_seconds: Wall-clock run time in seconds.
            total_tokens: Combined input + output token count for the run.
            success: True if the agent reached a FINAL answer, False otherwise.

        Returns:
            A fully populated Episode dataclass ready to pass to
            EpisodeStore.save_episode().
        """
        key_facts = self.extract_key_facts(goal, observations, final_answer)

        episode = Episode(
            episode_id=str(uuid.uuid4()),
            goal=goal,
            timestamp=datetime.utcnow().isoformat() + "Z",
            steps_taken=steps_taken,
            tools_used=tools_used,
            outcome=final_answer,
            success=success,
            key_facts=key_facts,
            duration_seconds=duration_seconds,
            total_tokens=total_tokens,
        )

        logger.debug(
            "create_episode() id=%s facts=%d success=%s",
            episode.episode_id[:8],
            len(key_facts),
            success,
        )
        return episode
