"""
week6-memory/fact_store.py

Stores structured entity-attribute-value facts as searchable vectors.
Supports superseding (updating) facts when new information replaces old.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import chromadb
from embeddings import get_embedding_model

logger = logging.getLogger(__name__)


class MemoryInitError(RuntimeError):
    """Raised when the store fails to initialise its ChromaDB backend."""


_CONFIDENCE_ORDER = {"high": 0, "medium": 1, "low": 2}


@dataclass
class Fact:
    """Structured entity-attribute-value triple with provenance."""

    fact_id: str
    entity: str
    attribute: str
    value: str
    confidence: str       # 'high' | 'medium' | 'low'
    source: str
    timestamp: str        # ISO UTC
    raw_context: str


class FactStore:
    """
    Persistent vector store for entity-attribute-value facts backed by
    ChromaDB and sentence-transformers.

    Facts are stored as embeddings so agents can retrieve relevant context
    semantically. When a new fact supersedes an old one (same entity +
    attribute), the old fact is marked as superseded rather than deleted,
    preserving history while keeping search results current.
    """

    def __init__(
        self,
        persist_directory: str = "data/facts",
        embedding_model: str = "all-MiniLM-L6-v2",
    ) -> None:
        """
        Initialize the fact store.

        Args:
            persist_directory: Directory where ChromaDB persists data.
                Resolved to an absolute path to avoid CWD-relative issues
                (see Known Mistakes in CLAUDE.md).
            embedding_model: sentence-transformers model name for embeddings.
        """
        abs_dir = str(Path(persist_directory).resolve())
        Path(abs_dir).mkdir(parents=True, exist_ok=True)

        try:
            self._client = chromadb.PersistentClient(path=abs_dir)
        except Exception as exc:
            logger.error("FactStore failed to init ChromaDB at '%s': %s", abs_dir, exc)
            raise MemoryInitError(
                f"FactStore could not open ChromaDB at '{abs_dir}': {exc}"
            ) from exc
        self._embedder = get_embedding_model(embedding_model)
        self._collection = self._client.get_or_create_collection(
            name="semantic_facts",
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "FactStore ready — persist=%s model=%s count=%d",
            abs_dir,
            embedding_model,
            self._collection.count(),
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def save_fact(self, fact: Fact) -> str:
        """
        Embed and store a fact, superseding any existing fact for the same
        entity + attribute.

        Args:
            fact: The Fact dataclass instance to store.

        Returns:
            The fact_id of the stored fact.
        """
        existing = self.search_by_entity_attribute(fact.entity, fact.attribute)
        # search_by_entity_attribute() may include fuzzy near-matches that
        # belong to different entity+attribute pairs. Only supersede facts
        # that are an exact entity+attribute match to avoid cross-contamination.
        exact_existing = [
            f for f in existing
            if f.entity == fact.entity and f.attribute == fact.attribute
        ]
        if exact_existing:
            old_fact = exact_existing[0]
            old_meta = self._metadata_from_fact(old_fact)
            old_meta["superseded"] = 1
            old_meta["superseded_by"] = fact.fact_id
            self._collection.update(
                ids=[old_fact.fact_id],
                metadatas=[old_meta],
            )
            logger.debug(
                "save_fact() superseded %s (%s.%s)",
                old_fact.fact_id[:8],
                old_fact.entity,
                old_fact.attribute,
            )

        embedding_text = f"{fact.entity} {fact.attribute}: {fact.value}"
        embedding = self._embedder.encode(embedding_text)

        metadata = self._metadata_from_fact(fact)
        metadata["superseded"] = 0
        metadata["superseded_by"] = ""

        self._collection.upsert(
            ids=[fact.fact_id],
            embeddings=[embedding.tolist()],
            documents=[embedding_text],
            metadatas=[metadata],
        )

        print(f"[FACT SAVED] {fact.entity}.{fact.attribute} = {fact.value}")
        logger.debug(
            "save_fact() id=%s entity=%s attr=%s",
            fact.fact_id[:8],
            fact.entity,
            fact.attribute,
        )
        return fact.fact_id

    def search_by_entity_attribute(
        self,
        entity: str,
        attribute: str,
    ) -> list[Fact]:
        """
        Look up facts for a specific entity + attribute pair.

        Returns exact metadata matches first (same entity AND attribute),
        followed by semantically similar facts that didn't match exactly.
        Only non-superseded facts are returned.

        Args:
            entity: The entity to look up (e.g. "Samuel", "project").
            attribute: The attribute to look up (e.g. "timezone", "framework").

        Returns:
            List of matching Fact objects. Exact matches come first.
        """
        if self._collection.count() == 0:
            return []

        # 1. Exact match via metadata filter.
        exact_raw = self._collection.get(
            where={
                "$and": [
                    {"entity": {"$eq": entity}},
                    {"attribute": {"$eq": attribute}},
                    {"superseded": {"$eq": 0}},
                ]
            },
            include=["metadatas"],
        )
        exact_ids: set[str] = set(exact_raw.get("ids", []))
        exact_facts: list[Fact] = [
            self._fact_from_metadata(meta)
            for meta in exact_raw.get("metadatas", [])
        ]

        # 2. Semantic fuzzy search for near-matches not caught by exact filter.
        query = f"{entity} {attribute}"
        embedding = self._embedder.encode(query)
        n = min(10, self._collection.count())
        fuzzy_raw = self._collection.query(
            query_embeddings=[embedding.tolist()],
            n_results=n,
            where={"superseded": {"$eq": 0}},
        )
        fuzzy_ids = fuzzy_raw.get("ids", [[]])[0]
        fuzzy_metas = fuzzy_raw.get("metadatas", [[]])[0]

        # Fallback: ChromaDB HNSW silently returns 0 results for very small
        # collections. Fall back to a full get() scan filtered by superseded=0.
        if not fuzzy_ids and self._collection.count() > 0:
            fallback = self._collection.get(
                where={"superseded": {"$eq": 0}},
                include=["metadatas"],
            )
            fuzzy_ids = fallback.get("ids", [])
            fuzzy_metas = fallback.get("metadatas", [])
            logger.debug(
                "search_by_entity_attribute() HNSW returned 0; fell back to get() (%d items)",
                len(fuzzy_ids),
            )

        fuzzy_facts: list[Fact] = [
            self._fact_from_metadata(meta)
            for fid, meta in zip(fuzzy_ids, fuzzy_metas)
            if fid not in exact_ids
        ]

        return exact_facts + fuzzy_facts

    def search_facts(
        self,
        query: str,
        k: int = 5,
        entity_filter: str | None = None,
    ) -> list[Fact]:
        """
        Retrieve facts semantically similar to query.

        Args:
            query: Natural-language query to embed and search against.
            k: Maximum number of results to return.
            entity_filter: If provided, restrict results to this entity.

        Returns:
            List of Fact objects sorted by confidence (high > medium > low)
            then by recency (newest first) within the same confidence tier.
        """
        if self._collection.count() == 0:
            return []

        where: dict
        if entity_filter is not None:
            where = {
                "$and": [
                    {"entity": {"$eq": entity_filter}},
                    {"superseded": {"$eq": 0}},
                ]
            }
        else:
            where = {"superseded": {"$eq": 0}}

        embedding = self._embedder.encode(query)
        n = min(k * 2, self._collection.count())
        raw = self._collection.query(
            query_embeddings=[embedding.tolist()],
            n_results=n,
            where=where,
        )

        metas = raw.get("metadatas", [[]])[0]
        facts = [self._fact_from_metadata(meta) for meta in metas]

        facts.sort(
            key=lambda f: (
                _CONFIDENCE_ORDER.get(f.confidence, 99),
                -datetime.fromisoformat(
                    f.timestamp.replace("Z", "+00:00")
                ).timestamp(),
            )
        )

        result = facts[:k]

        print(f"[FACT SEARCH] '{query[:40]}' → {len(result)} results")
        logger.debug(
            "search_facts() query='%s' k=%d hits=%d entity_filter=%s",
            query[:40],
            k,
            len(result),
            entity_filter,
        )
        return result

    def get_all_facts(self, entity: str | None = None) -> list[Fact]:
        """
        Return all non-superseded facts, optionally filtered by entity.

        Args:
            entity: If provided, restrict to facts for this entity.

        Returns:
            List of Fact objects sorted by entity then attribute.
        """
        if self._collection.count() == 0:
            return []

        where: dict
        if entity is not None:
            where = {
                "$and": [
                    {"entity": {"$eq": entity}},
                    {"superseded": {"$eq": 0}},
                ]
            }
        else:
            where = {"superseded": {"$eq": 0}}

        raw = self._collection.get(where=where, include=["metadatas"])
        facts = [self._fact_from_metadata(meta) for meta in raw.get("metadatas", [])]
        facts.sort(key=lambda f: (f.entity, f.attribute))
        return facts

    def format_facts_for_prompt(
        self,
        facts: list[Fact],
        group_by_entity: bool = True,
    ) -> str:
        """
        Format a list of facts for injection into an agent system prompt.

        Args:
            facts: Facts to format, typically from search_facts() or
                get_all_facts().
            group_by_entity: If True, group facts under entity headings.
                If False, return a flat bullet list.

        Returns:
            Multi-line formatted string ready for system prompt injection,
            or empty string if facts is empty.
        """
        if not facts:
            return ""

        if group_by_entity:
            grouped: dict[str, list[Fact]] = {}
            for fact in facts:
                grouped.setdefault(fact.entity, []).append(fact)

            lines: list[str] = []
            for entity in sorted(grouped):
                lines.append(f"{entity}:")
                for f in sorted(grouped[entity], key=lambda x: x.attribute):
                    lines.append(
                        f"  - {f.attribute}: {f.value} [{f.confidence} confidence]"
                    )
            return "\n".join(lines)

        lines = [
            f"- {f.entity}.{f.attribute}: {f.value} [{f.confidence} confidence]"
            for f in facts
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _metadata_from_fact(self, fact: Fact) -> dict:
        """Build a Chroma-compatible metadata dict from a Fact."""
        return {
            "fact_id": fact.fact_id,
            "entity": fact.entity,
            "attribute": fact.attribute,
            "value": fact.value,
            "confidence": fact.confidence,
            "source": fact.source,
            "timestamp": fact.timestamp,
            "raw_context": fact.raw_context,
        }

    def _fact_from_metadata(self, meta: dict) -> Fact:
        """Reconstruct a Fact from Chroma metadata."""
        return Fact(
            fact_id=meta["fact_id"],
            entity=meta["entity"],
            attribute=meta["attribute"],
            value=meta["value"],
            confidence=meta["confidence"],
            source=meta["source"],
            timestamp=meta["timestamp"],
            raw_context=meta["raw_context"],
        )
