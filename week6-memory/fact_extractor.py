"""
week6-memory/fact_extractor.py

Extracts structured entity-attribute-value facts from text using Haiku,
and optionally saves them directly to a FactStore.
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
import sys

# ── path setup ────────────────────────────────────────────────────────────────
_REPO_ROOT = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(_REPO_ROOT / "week2-streaming"))
sys.path.insert(0, str(Path(__file__).parent.resolve()))

from modules.api_client import APIClient, APIError  # noqa: E402
from fact_store import Fact, FactStore              # noqa: E402

logger = logging.getLogger(__name__)

_SYSTEM = "You extract structured facts from text as typed entity-attribute-value triples."

_PROMPT_TEMPLATE = """\
Extract structured facts from this text as typed triples.
Return ONLY raw JSON. No markdown. No code fences. No backticks. Start your response with [ and end with ].

Each object must have exactly these keys:
entity: the person, project, or concept this fact is about
attribute: the property or characteristic
value: the actual value
confidence: 'high' if stated explicitly, 'medium' if implied,
            'low' if inferred

Rules:
- Only extract facts that are clearly stated or strongly implied
- entity and attribute should be lowercase, no spaces \
(use underscores): 'tech_stack', 'latest_version'
- Skip procedural facts ('I called this tool')
- Skip ephemeral facts (current time, today's date)
- Skip facts that are too specific to be reusable

Text: {text}

Example input: 'Samuel is building a SaaS in Python using FastAPI'
Example output: [
  {{"entity": "samuel", "attribute": "language", \
"value": "Python", "confidence": "high"}},
  {{"entity": "samuel", "attribute": "framework", \
"value": "FastAPI", "confidence": "high"}},
  {{"entity": "samuel", "attribute": "product_type", \
"value": "SaaS", "confidence": "high"}}
]

Output format: [{{"entity": "x", "attribute": "y", "value": "z", "confidence": "high"}}]"""

_REQUIRED_KEYS = {"entity", "attribute", "value", "confidence"}
_VALID_CONFIDENCE = {"high", "medium", "low"}


class FactExtractor:
    """
    Extracts structured entity-attribute-value facts from arbitrary text
    using a single Haiku call per invocation.

    Pairs with FactStore to form a save pipeline: extract_facts() gives
    you the list to inspect; extract_and_save() does both in one step.
    """

    def __init__(self, model: str = "claude-haiku-4-5") -> None:
        """
        Initialize the extractor.

        Args:
            model: Claude model to use for extraction. Defaults to Haiku
                for cost efficiency — runs once per text block.
        """
        self._client = APIClient(model=model)
        self._model = model
        logger.info("FactExtractor ready — model=%s", model)

    def extract_facts(
        self,
        text: str,
        source: str = "unknown",
    ) -> list[Fact]:
        """
        Extract structured facts from text using Haiku.

        Sends a single non-streaming call and parses the JSON array response.
        Skips any item that is missing required keys or has an invalid
        confidence value, logging a warning for each malformed entry.

        Args:
            text: The text to analyse for extractable facts.
            source: Provenance label stored on each Fact (e.g. "user_message",
                "tool_observation", "agent_scratchpad").

        Returns:
            List of Fact objects. Returns [] (with a warning log) if the
            model response cannot be parsed as a JSON array.
        """
        prompt = _PROMPT_TEMPLATE.format(text=text)

        try:
            raw_text, usage = self._client.complete(
                system=_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=512,
                use_cache=False,
            )
            logger.debug(
                "extract_facts() input=%d output=%d",
                usage["input_tokens"],
                usage["output_tokens"],
            )
        except APIError as exc:
            logger.warning("extract_facts() API call failed (%s) — returning []", exc)
            return []

        try:
            parsed = json.loads(raw_text.strip())
        except json.JSONDecodeError as exc:
            logger.warning(
                "extract_facts() JSON parse failed (%s) — raw=%r — returning []",
                exc,
                raw_text[:200],
            )
            return []

        if not isinstance(parsed, list):
            logger.warning(
                "extract_facts() response is not a list (got %s) — returning []",
                type(parsed).__name__,
            )
            return []

        now = datetime.now(tz=timezone.utc).isoformat()
        context = text[:500]
        facts: list[Fact] = []

        for i, item in enumerate(parsed):
            if not isinstance(item, dict):
                logger.warning("extract_facts() item[%d] is not a dict — skipping", i)
                continue
            if not _REQUIRED_KEYS.issubset(item.keys()):
                missing = _REQUIRED_KEYS - item.keys()
                logger.warning(
                    "extract_facts() item[%d] missing keys %s — skipping", i, missing
                )
                continue
            if item["confidence"] not in _VALID_CONFIDENCE:
                logger.warning(
                    "extract_facts() item[%d] invalid confidence %r — skipping",
                    i,
                    item["confidence"],
                )
                continue

            facts.append(
                Fact(
                    fact_id=str(uuid.uuid4()),
                    entity=str(item["entity"]),
                    attribute=str(item["attribute"]),
                    value=str(item["value"]),
                    confidence=str(item["confidence"]),
                    source=source,
                    timestamp=now,
                    raw_context=context,
                )
            )

        logger.debug("extract_facts() extracted=%d from source=%s", len(facts), source)
        return facts

    def extract_and_save(
        self,
        text: str,
        fact_store: FactStore,
        source: str = "unknown",
    ) -> list[Fact]:
        """
        Extract facts from text and save each one to the provided FactStore.

        Convenience wrapper around extract_facts() + FactStore.save_fact().
        Supersession of existing entity+attribute pairs is handled by
        FactStore.save_fact() automatically.

        Args:
            text: The text to analyse for extractable facts.
            fact_store: FactStore instance to save extracted facts into.
            source: Provenance label forwarded to extract_facts().

        Returns:
            List of Fact objects that were extracted and saved. Returns []
            if no facts were extracted.
        """
        facts = self.extract_facts(text, source=source)
        for fact in facts:
            fact_store.save_fact(fact)
        logger.debug(
            "extract_and_save() saved=%d source=%s", len(facts), source
        )
        return facts
