"""
week6-memory/memory_store.py

Vector-store-backed memory for agents.
Wraps ChromaDB + sentence-transformers into a save/search/delete API.
"""

import logging
import uuid
from pathlib import Path

import chromadb
from embeddings import get_embedding_model

logger = logging.getLogger(__name__)


class MemoryInitError(RuntimeError):
    """Raised when the store fails to initialise its ChromaDB backend."""


class MemoryStore:
    """
    Persistent vector memory store backed by ChromaDB and sentence-transformers.

    Stores text memories as embeddings. Supports semantic search so agents
    can recall relevant context from past sessions.
    """

    def __init__(
        self,
        collection_name: str = "agent_memories",
        persist_directory: str = "data/memory",
        embedding_model: str = "all-MiniLM-L6-v2",
    ) -> None:
        """
        Initialize the memory store.

        Args:
            collection_name: Name of the ChromaDB collection to use.
            persist_directory: Directory where ChromaDB persists data to disk.
                Resolved to an absolute path to avoid CWD-relative issues
                (see Known Mistakes in CLAUDE.md) — same fix already applied
                to EpisodeStore and FactStore.
            embedding_model: sentence-transformers model name for embeddings.
        """
        abs_dir = str(Path(persist_directory).resolve())
        Path(abs_dir).mkdir(parents=True, exist_ok=True)

        try:
            self._client = chromadb.PersistentClient(path=abs_dir)
        except Exception as exc:
            logger.error("MemoryStore failed to init ChromaDB at '%s': %s", abs_dir, exc)
            raise MemoryInitError(
                f"MemoryStore could not open ChromaDB at '{abs_dir}': {exc}"
            ) from exc
        self._embedder = get_embedding_model(embedding_model)
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "MemoryStore ready — collection=%s persist=%s model=%s count=%d",
            collection_name,
            abs_dir,
            embedding_model,
            self._collection.count(),
        )

    def save(
        self,
        text: str,
        metadata: dict | None = None,
        memory_id: str | None = None,
    ) -> str:
        """
        Embed and store a memory.

        Args:
            text: The text content to store.
            metadata: Optional key-value metadata attached to the memory
                (e.g. {"source": "user", "goal": "research task"}).
            memory_id: Explicit ID to use. Generated with uuid4 if omitted.
                Upserts if the id already exists.

        Returns:
            The memory_id of the stored memory.
        """
        if memory_id is None:
            memory_id = str(uuid.uuid4())

        embedding = self._embedder.encode(text)

        self._collection.upsert(
            ids=[memory_id],
            embeddings=[embedding.tolist()],
            documents=[text],
            metadatas=[metadata or None],
        )

        print(f"[MEMORY SAVED] {memory_id[:8]}... : {text[:60]}")
        logger.debug("save() id=%s text_len=%d", memory_id[:8], len(text))
        return memory_id

    def search(
        self,
        query: str,
        k: int = 5,
        where: dict | None = None,
    ) -> list[dict]:
        """
        Retrieve the k most semantically similar memories for a query.

        Args:
            query: Natural-language query to embed and search against.
            k: Maximum number of results to return.
            where: Optional ChromaDB metadata filter
                (e.g. {"source": {"$eq": "user"}}).

        Returns:
            List of result dicts sorted by ascending distance (most similar
            first), each with keys:
                id (str), text (str), metadata (dict), distance (float)
        """
        embedding = self._embedder.encode(query)

        kwargs: dict = {
            "n_results": k,
            "query_embeddings": [embedding.tolist()],
        }
        if where is not None:
            kwargs["where"] = where

        raw = self._collection.query(**kwargs)

        results: list[dict] = []
        ids = raw.get("ids", [[]])[0]
        documents = raw.get("documents", [[]])[0]
        metadatas = raw.get("metadatas", [[]])[0]
        distances = raw.get("distances", [[]])[0]

        for mem_id, doc, meta, dist in zip(ids, documents, metadatas, distances):
            results.append(
                {
                    "id": mem_id,
                    "text": doc,
                    "metadata": meta,
                    "distance": dist,
                }
            )

        # ChromaDB returns results sorted by distance already, but be explicit.
        results.sort(key=lambda r: r["distance"])

        print(f"[MEMORY SEARCH] '{query[:40]}' → {len(results)} results")
        logger.debug("search() query='%s' k=%d hits=%d", query[:40], k, len(results))
        return results

    def delete(self, memory_id: str) -> None:
        """
        Remove a single memory by id.

        Args:
            memory_id: The id returned by save().
        """
        self._collection.delete(ids=[memory_id])
        print(f"[MEMORY DELETED] {memory_id[:8]}...")
        logger.debug("delete() id=%s", memory_id[:8])

    def save_if_new(
        self,
        text: str,
        metadata: dict | None = None,
        similarity_threshold: float = 0.95,
    ) -> str | None:
        """
        Save a memory only if no sufficiently similar memory already exists.

        Args:
            text: The text content to store.
            metadata: Optional metadata passed through to save().
            similarity_threshold: Cosine similarity cutoff (0–1). If any
                existing memory scores >= this value, the save is skipped.

        Returns:
            The memory_id if saved, or None if a duplicate was detected.
        """
        if self._collection.count() > 0:
            results = self.search(text, k=1)
            if results and (1 - results[0]["distance"]) >= similarity_threshold:
                print("[MEMORY SKIPPED] too similar to existing memory")
                logger.debug(
                    "save_if_new() skipped — similarity=%.3f threshold=%.3f",
                    1 - results[0]["distance"],
                    similarity_threshold,
                )
                return None

        return self.save(text, metadata=metadata)

    def clear(self) -> None:
        """
        Remove all memories from the collection.
        """
        count = self._collection.count()
        # Fetch all ids then delete them — ChromaDB has no bulk-clear method.
        if count > 0:
            all_ids = self._collection.get(include=[])["ids"]
            self._collection.delete(ids=all_ids)
        print(f"[MEMORY CLEARED] {count} memories removed")
        logger.debug("clear() removed=%d", count)

    def count(self) -> int:
        """
        Return the total number of stored memories.

        Returns:
            Integer count of memories in the collection.
        """
        return self._collection.count()

    def format_for_prompt(
        self,
        results: list[dict],
        max_chars: int = 1000,
    ) -> str:
        """
        Format search results for injection into an agent system prompt.

        Args:
            results: List of dicts as returned by search().
            max_chars: Hard character limit on the returned string.

        Returns:
            Formatted string ready for prompt injection, or empty string
            if results is empty.
        """
        if not results:
            return ""

        lines = ["Relevant memories (most relevant first):"]
        for i, r in enumerate(results, start=1):
            similarity = 1 - r["distance"]
            lines.append(f"{i}. {r['text']} [similarity: {similarity:.2f}]")

        full = "\n".join(lines)
        if len(full) > max_chars:
            full = full[:max_chars].rsplit("\n", 1)[0]
        return full
