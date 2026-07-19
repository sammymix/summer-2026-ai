"""
week6-memory/episode_store.py

Stores structured agent episodes (goal → run → outcome) as searchable vectors.
Backs cross-session episodic memory for ReAct and plan-execute agents.
"""

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import chromadb
from embeddings import get_embedding_model

logger = logging.getLogger(__name__)


class MemoryInitError(RuntimeError):
    """Raised when the store fails to initialise its ChromaDB backend."""


@dataclass
class Episode:
    """Structured record of a single agent run."""

    episode_id: str
    goal: str
    timestamp: str           # ISO format UTC
    steps_taken: int
    tools_used: list[str]
    outcome: str             # the FINAL answer text
    success: bool
    key_facts: list[str]     # extracted by Haiku, added after run
    duration_seconds: float
    total_tokens: int


class EpisodeStore:
    """
    Persistent vector store for agent episodes backed by ChromaDB
    and sentence-transformers.

    Each episode (goal + outcome + key_facts) is embedded and stored so
    agents can recall similar past runs via semantic search.
    """

    def __init__(
        self,
        persist_directory: str = "data/episodes",
        embedding_model: str = "all-MiniLM-L6-v2",
    ) -> None:
        """
        Initialize the episode store.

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
            logger.error("EpisodeStore failed to init ChromaDB at '%s': %s", abs_dir, exc)
            raise MemoryInitError(
                f"EpisodeStore could not open ChromaDB at '{abs_dir}': {exc}"
            ) from exc
        self._embedder = get_embedding_model(embedding_model)
        self._collection = self._client.get_or_create_collection(
            name="episodes",
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "EpisodeStore ready — persist=%s model=%s count=%d",
            abs_dir,
            embedding_model,
            self._collection.count(),
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def save_episode(self, episode: Episode) -> str:
        """
        Embed and store an episode.

        The searchable text is derived from goal, outcome, and key_facts.
        The full episode is serialized to JSON in Chroma metadata, since
        Chroma metadata values must be str/int/float/bool.

        Args:
            episode: The Episode dataclass instance to store.

        Returns:
            The episode_id of the stored episode.
        """
        text = (
            f"Goal: {episode.goal}. "
            f"Outcome: {episode.outcome}. "
            f"Key facts: {', '.join(episode.key_facts)}"
        )

        ep_ts = datetime.fromisoformat(episode.timestamp)
        if ep_ts.tzinfo is None:
            ep_ts = ep_ts.replace(tzinfo=timezone.utc)

        metadata = {
            "episode_json": json.dumps(asdict(episode)),
            "timestamp_epoch": ep_ts.timestamp(),
        }

        embedding = self._embedder.encode(text)
        self._collection.upsert(
            ids=[episode.episode_id],
            embeddings=[embedding.tolist()],
            documents=[text],
            metadatas=[metadata],
        )

        print(
            f"[EPISODE SAVED] {episode.episode_id[:8]}... "
            f"goal: {episode.goal[:50]}"
        )
        logger.debug(
            "save_episode() id=%s goal='%s'",
            episode.episode_id[:8],
            episode.goal[:50],
        )
        return episode.episode_id

    def search_episodes(
        self,
        query: str,
        k: int = 3,
        max_age_hours: float | None = None,
    ) -> list[Episode]:
        """
        Retrieve episodes semantically similar to query.

        Args:
            query: Natural-language description of the goal or context to search.
            k: Maximum number of results to return.
            max_age_hours: If provided, exclude episodes older than this many hours.

        Returns:
            List of Episode objects. When similarity distances are close (within
            0.05), results within the same bucket are sorted by recency (newest
            first); otherwise by similarity.
        """
        if self._collection.count() == 0:
            return []

        # Fetch extra candidates when age-filtering so we have k to return
        # after the filter removes stale results.
        fetch_k = max(k * 3, 10) if max_age_hours is not None else k
        n_results = min(fetch_k, self._collection.count())

        embedding = self._embedder.encode(query)
        raw = self._collection.query(
            query_embeddings=[embedding.tolist()],
            n_results=n_results,
        )

        ids = raw.get("ids", [[]])[0]
        metadatas = raw.get("metadatas", [[]])[0]
        distances = raw.get("distances", [[]])[0]

        # Fallback: ChromaDB HNSW silently returns 0 results for very small
        # collections (index not yet built). get() is a metadata scan and
        # always works. Fall back to it so episodes are never lost.
        if not ids and self._collection.count() > 0:
            fallback = self._collection.get(include=["metadatas"])
            metadatas = fallback.get("metadatas", [])
            ids = fallback.get("ids", [])
            distances = [0.5] * len(ids)   # neutral; recency sort handles ordering
            logger.debug(
                "search_episodes() HNSW returned 0; fell back to get() (%d items)",
                len(ids),
            )

        now = datetime.now(tz=timezone.utc)
        candidates: list[tuple[Episode, float]] = []  # (episode, distance)

        for _ep_id, meta, dist in zip(ids, metadatas, distances):
            episode = self._deserialize(meta)

            if max_age_hours is not None:
                ep_ts = datetime.fromisoformat(episode.timestamp)
                if ep_ts.tzinfo is None:
                    ep_ts = ep_ts.replace(tzinfo=timezone.utc)
                age_hours = (now - ep_ts).total_seconds() / 3600
                if age_hours > max_age_hours:
                    continue

            candidates.append((episode, dist))

        def _sort_key(item: tuple[Episode, float]) -> tuple[float, float]:
            """Sort by 0.05-bucket distance, then by recency within bucket."""
            ep, dist = item
            bucket = round(dist / 0.05) * 0.05
            ep_ts = datetime.fromisoformat(ep.timestamp)
            if ep_ts.tzinfo is None:
                ep_ts = ep_ts.replace(tzinfo=timezone.utc)
            return (bucket, -ep_ts.timestamp())  # negative = newest first

        candidates.sort(key=_sort_key)
        episodes = [ep for ep, _ in candidates[:k]]

        print(
            f"[EPISODE SEARCH] '{query[:40]}' → {len(episodes)} results"
            + (f" (max_age={max_age_hours}h)" if max_age_hours is not None else "")
        )
        logger.debug(
            "search_episodes() query='%s' k=%d hits=%d",
            query[:40],
            k,
            len(episodes),
        )
        return episodes

    def get_recent(self, n: int = 5) -> list[Episode]:
        """
        Return the n most recent episodes, regardless of content.

        Args:
            n: Number of episodes to return.

        Returns:
            List of Episode objects sorted by timestamp descending (newest first).
        """
        if self._collection.count() == 0:
            return []

        raw = self._collection.get(include=["metadatas"])
        metadatas = raw.get("metadatas", [])

        episodes = [self._deserialize(meta) for meta in metadatas]
        episodes.sort(key=lambda ep: ep.timestamp, reverse=True)
        return episodes[:n]

    def format_episodes_for_prompt(
        self,
        episodes: list[Episode],
        include_staleness_warning: bool = True,
    ) -> str:
        """
        Format a list of episodes for injection into an agent system prompt.

        Args:
            episodes: Episodes to format, typically from search_episodes()
                or get_recent().
            include_staleness_warning: If True, append a staleness note for
                episodes older than 24 hours.

        Returns:
            Multi-line formatted string ready for system prompt injection,
            or empty string if episodes is empty.
        """
        if not episodes:
            return ""

        now = datetime.now(tz=timezone.utc)
        lines: list[str] = []

        for ep in episodes:
            ep_ts = datetime.fromisoformat(ep.timestamp)
            if ep_ts.tzinfo is None:
                ep_ts = ep_ts.replace(tzinfo=timezone.utc)

            age_str = self._compute_age_string(ep.timestamp)
            tools_str = ", ".join(ep.tools_used) if ep.tools_used else "none"
            outcome_preview = ep.outcome[:150]

            line = (
                f"Past run [{age_str}]: Goal: {ep.goal}\n"
                f"  Outcome: {outcome_preview}\n"
                f"  Tools used: {tools_str} ({ep.steps_taken} steps)"
            )

            if include_staleness_warning:
                age_hours = (now - ep_ts).total_seconds() / 3600
                if age_hours > 24:
                    line += " (may be outdated — verify if important)"

            lines.append(line)

        return "\n\n".join(lines)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _deserialize(self, meta: dict) -> Episode:
        """Reconstruct an Episode from Chroma metadata."""
        data = json.loads(meta["episode_json"])
        return Episode(**data)

    def _compute_age_string(self, timestamp: str) -> str:
        """
        Return a human-readable age string for a UTC ISO timestamp.

        Args:
            timestamp: ISO format UTC timestamp string.

        Returns:
            Strings like "just now", "5 minutes ago", "2 hours ago", "3 days ago".
        """
        ts = datetime.fromisoformat(timestamp)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)

        delta_seconds = (datetime.now(tz=timezone.utc) - ts).total_seconds()

        if delta_seconds < 60:
            return "just now"
        if delta_seconds < 3600:
            minutes = int(delta_seconds / 60)
            return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
        if delta_seconds < 86400:
            hours = int(delta_seconds / 3600)
            return f"{hours} hour{'s' if hours != 1 else ''} ago"
        days = int(delta_seconds / 86400)
        return f"{days} day{'s' if days != 1 else ''} ago"
