"""
week7-rag/document_store.py

RAG document ingestion and retrieval system.
Splits documents into overlapping chunks, embeds them with
sentence-transformers, persists them in Chroma, and retrieves
the most relevant chunks for a query.
"""

import logging
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import chromadb

# ---------------------------------------------------------------------------
# Embed week6-memory on the path so get_embedding_model() is importable
# ---------------------------------------------------------------------------
_WEEK6_PATH = str(Path(__file__).parent.parent / "week6-memory")
if _WEEK6_PATH not in sys.path:
    sys.path.insert(0, _WEEK6_PATH)

from embeddings import get_embedding_model  # noqa: E402

logger = logging.getLogger(__name__)

os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ.setdefault("CHROMA_TELEMETRY", "False")


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------


@dataclass
class DocumentChunk:
    """A single chunk of text extracted from a larger document."""

    chunk_id: str
    document_id: str
    document_name: str
    content: str
    chunk_index: int
    start_char: int
    end_char: int
    metadata: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------


class RAGDocumentStore:
    """
    Stores and retrieves document chunks using Chroma + sentence-transformers.

    Documents are split into overlapping chunks, embedded, and upserted into
    a persistent Chroma collection named "document_chunks".  Retrieval embeds
    the query and returns the top-k most similar chunks.
    """

    def __init__(
        self,
        persist_directory: str = "data/rag",
        embedding_model: str = "all-MiniLM-L6-v2",
        chunk_size: int = 512,
        chunk_overlap: int = 64,
    ) -> None:
        """
        Initialise the store.

        Args:
            persist_directory: Directory for the Chroma persistent database.
            embedding_model: sentence-transformers model identifier.
            chunk_size: Target character length of each chunk.
            chunk_overlap: Number of characters shared between adjacent chunks.
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

        abs_dir = str(Path(persist_directory).resolve())
        os.makedirs(abs_dir, exist_ok=True)

        self._model = get_embedding_model(embedding_model)

        self._client = chromadb.PersistentClient(path=abs_dir)
        self._collection = self._client.get_or_create_collection(
            name="document_chunks",
            metadata={"hnsw:space": "cosine"},
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _split_on_boundaries(self, text: str, separator: str) -> list[str]:
        """Split *text* on *separator*, keeping non-empty parts."""
        return [p for p in text.split(separator) if p.strip()]

    def _chunk_text(
        self,
        text: str,
        document_id: str,
        document_name: str,
        metadata: dict | None = None,
    ) -> list[DocumentChunk]:
        """
        Recursively split *text* into overlapping DocumentChunks.

        Split order: paragraph boundaries (\\n\\n) → sentence boundaries
        (". ") → word boundaries (" ").  Each chunk is at most chunk_size
        characters.  Consecutive chunks share chunk_overlap characters of
        context.

        Args:
            text: Raw document text.
            document_id: Unique identifier for the parent document.
            document_name: Human-readable document name.
            metadata: Arbitrary key/value pairs attached to every chunk.

        Returns:
            Ordered list of DocumentChunk objects with correct positional
            offsets into the original text.
        """
        meta = metadata or {}
        raw_chunks: list[tuple[int, int]] = []  # (start, end) in `text`

        def collect(segment: str, offset: int) -> None:
            """Recursively collect (start, end) spans from *segment*."""
            if len(segment) <= self.chunk_size:
                if segment.strip():
                    raw_chunks.append((offset, offset + len(segment)))
                return

            # Try paragraph split
            paragraphs = self._split_on_boundaries(segment, "\n\n")
            if len(paragraphs) > 1:
                cursor = 0
                for para in paragraphs:
                    rel = segment.find(para, cursor)
                    actual_start = offset + rel
                    collect(para, actual_start)
                    cursor = rel + len(para)
                return

            # Try sentence split
            sentences = self._split_on_boundaries(segment, ". ")
            if len(sentences) > 1:
                cursor = 0
                for i, sent in enumerate(sentences):
                    # Re-attach the ". " separator to all but the last piece
                    piece = sent if i == len(sentences) - 1 else sent + ". "
                    rel = segment.find(sent, cursor)
                    actual_start = offset + rel
                    collect(piece, actual_start)
                    cursor = rel + len(sent)
                return

            # Fall back to word split
            words = segment.split(" ")
            current = ""
            current_start = offset
            for word in words:
                candidate = current + (" " if current else "") + word
                if len(candidate) <= self.chunk_size:
                    current = candidate
                else:
                    if current.strip():
                        raw_chunks.append(
                            (current_start, current_start + len(current))
                        )
                    current_start = current_start + len(current) + 1  # +1 for space
                    current = word
            if current.strip():
                raw_chunks.append((current_start, current_start + len(current)))

        collect(text, 0)

        if not raw_chunks:
            return []

        # Apply overlap: each chunk starts overlap chars before where the
        # previous one ended, clamped to 0.
        chunks: list[DocumentChunk] = []
        for i, (start, end) in enumerate(raw_chunks):
            overlap_start = max(0, start - self.chunk_overlap) if i > 0 else start
            content = text[overlap_start:end]
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{document_id}_chunk_{i}",
                    document_id=document_id,
                    document_name=document_name,
                    content=content,
                    chunk_index=i,
                    start_char=overlap_start,
                    end_char=end,
                    metadata=meta,
                )
            )

        print(f"[CHUNKING] {document_name}: {len(chunks)} chunks")
        return chunks

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def ingest_text(
        self,
        text: str,
        document_name: str,
        metadata: dict | None = None,
    ) -> str:
        """
        Chunk, embed, and persist *text* as a searchable document.

        Args:
            text: Full document text.
            document_name: Human-readable label (used as the document filter
                key and as part of the generated document_id).
            metadata: Extra fields stored alongside every chunk in Chroma.

        Returns:
            The generated document_id string.
        """
        document_id = f"doc_{hash(document_name) % 10000:04d}"
        chunks = self._chunk_text(text, document_id, document_name, metadata)

        if not chunks:
            logger.warning("ingest_text: no chunks produced for %r", document_name)
            return document_id

        ids = [c.chunk_id for c in chunks]
        embeddings = [self._model.encode(c.content).tolist() for c in chunks]
        documents = [c.content for c in chunks]
        metadatas = [
            {
                **c.metadata,
                "document_id": c.document_id,
                "document_name": c.document_name,
                "chunk_index": c.chunk_index,
                "start_char": c.start_char,
                "end_char": c.end_char,
            }
            for c in chunks
        ]

        self._collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

        total_chars = sum(len(c.content) for c in chunks)
        print(
            f"[INGESTED] {document_name} → {document_id} "
            f"({len(chunks)} chunks, ~{total_chars} chars)"
        )
        return document_id

    def ingest_file(self, filepath: str, metadata: dict | None = None) -> str:
        """
        Read a UTF-8 text file and ingest its contents.

        Args:
            filepath: Absolute or relative path to the file.
            metadata: Extra fields forwarded to ingest_text().

        Returns:
            The generated document_id string.

        Raises:
            FileNotFoundError: If *filepath* does not exist.
        """
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(
                f"ingest_file: file not found — {filepath!r}"
            )
        if filepath.endswith(".pdf"):
            return self.ingest_pdf(filepath, metadata=metadata)
        text = path.read_text(encoding="utf-8")
        return self.ingest_text(text, document_name=path.name, metadata=metadata)

    def ingest_pdf(self, filepath: str, metadata: dict | None = None) -> str:
        """
        Extract text from a PDF and ingest it as a searchable document.

        Args:
            filepath: Absolute or relative path to the PDF file.
            metadata: Extra fields forwarded to ingest_text().

        Returns:
            The generated document_id string.

        Raises:
            FileNotFoundError: If *filepath* does not exist.
        """
        from pypdf import PdfReader

        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(
                f"ingest_pdf: file not found — {filepath!r}"
            )
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n\n".join(pages)
        if not text.strip():
            raise ValueError(
                f"Could not extract text from {filepath}. "
                "It may be a scanned PDF without OCR text layer."
            )
        meta = {
            **(metadata or {}),
            "page_count": len(pages),
            "file_size_bytes": path.stat().st_size,
            "original_filename": path.name,
        }
        print(f"[PDF] {filepath}: {len(pages)} pages → {len(text)} chars")
        return self.ingest_text(text, document_name=path.name, metadata=meta)

    def search(
        self,
        query: str,
        k: int = 5,
        document_filter: str | None = None,
        category_filter: str | None = None,
    ) -> tuple[list[DocumentChunk], list[float]]:
        """
        Return the top-k chunks most similar to *query* with their distances.

        Args:
            query: Free-text search query.
            k: Maximum number of chunks to return.
            document_filter: If provided, restrict results to chunks whose
                document_name matches this value exactly.
            category_filter: If provided, restrict results to chunks whose
                category metadata field matches this value exactly.

        Returns:
            Tuple of (chunks, distances) where chunks are DocumentChunk objects
            ordered by ascending cosine distance (most relevant first) and
            distances are the corresponding Chroma cosine distances
            (0.0 = identical, higher = less similar).
        """
        query_embedding = self._model.encode(query).tolist()

        # Build the where clause, combining filters with $and if both are set
        doc_clause = (
            {"document_name": {"$eq": document_filter}} if document_filter else None
        )
        cat_clause = (
            {"category": {"$eq": category_filter}} if category_filter else None
        )

        if doc_clause and cat_clause:
            where: dict | None = {"$and": [doc_clause, cat_clause]}
        elif doc_clause:
            where = doc_clause
        elif cat_clause:
            where = cat_clause
        else:
            where = None

        kwargs: dict = {
            "query_embeddings": [query_embedding],
            "n_results": k,
            "include": ["metadatas", "documents", "distances"],
        }
        if where:
            kwargs["where"] = where

        results = self._collection.query(**kwargs)

        chunks: list[DocumentChunk] = []
        distances: list[float] = []

        if not results["ids"] or not results["ids"][0]:
            print(f"[SEARCH] '{query[:40]}' → 0 chunks")
            return chunks, distances

        raw_distances: list[float] = results["distances"][0]

        for i, chunk_id in enumerate(results["ids"][0]):
            meta = results["metadatas"][0][i]
            content = results["documents"][0][i]
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=meta.get("document_id", ""),
                    document_name=meta.get("document_name", ""),
                    content=content,
                    chunk_index=int(meta.get("chunk_index", 0)),
                    start_char=int(meta.get("start_char", 0)),
                    end_char=int(meta.get("end_char", 0)),
                    metadata={
                        kk: v
                        for kk, v in meta.items()
                        if kk
                        not in {
                            "document_id",
                            "document_name",
                            "chunk_index",
                            "start_char",
                            "end_char",
                        }
                    },
                )
            )
            distances.append(raw_distances[i])

        print(f"[SEARCH] '{query[:40]}' → {len(chunks)} chunks")
        return chunks, distances

    def format_context(
        self,
        chunks: list[DocumentChunk],
        max_chars: int = 3000,
    ) -> str:
        """
        Format retrieved chunks into a prompt-ready context block.

        Chunks are grouped by document_name.  The result is truncated to
        *max_chars* on a line boundary to avoid splitting mid-sentence.

        Args:
            chunks: Ordered list of DocumentChunk objects (typically from
                search()).
            max_chars: Hard character cap on the returned string.

        Returns:
            Formatted context string, or "" if *chunks* is empty.
        """
        seen_ids: set[str] = set()
        unique_chunks: list[DocumentChunk] = []
        for chunk in chunks:
            if chunk.chunk_id not in seen_ids:
                seen_ids.add(chunk.chunk_id)
                unique_chunks.append(chunk)
        chunks = unique_chunks

        if not chunks:
            return ""

        # Group by document, preserving the relevance order within each doc
        grouped: dict[str, list[DocumentChunk]] = {}
        for chunk in chunks:
            grouped.setdefault(chunk.document_name, []).append(chunk)

        parts: list[str] = []
        for doc_name, doc_chunks in grouped.items():
            for chunk in doc_chunks:
                parts.append(f"Source: {doc_name}\n...{chunk.content}...")

        context = "\n\n".join(parts)

        if len(context) > max_chars:
            context = context[:max_chars].rsplit("\n", 1)[0]

        return context

    def list_documents(self) -> list[dict]:
        """
        Return a summary of every ingested document.

        Returns:
            List of dicts with keys: document_name, document_id, chunk_count.
            Sorted by document_name.
        """
        results = self._collection.get(include=["metadatas"])
        seen: dict[str, dict] = {}  # document_id → entry

        for meta in results["metadatas"]:
            doc_id = meta.get("document_id", "")
            doc_name = meta.get("document_name", "")
            if doc_id not in seen:
                seen[doc_id] = {
                    "document_name": doc_name,
                    "document_id": doc_id,
                    "chunk_count": 0,
                }
            seen[doc_id]["chunk_count"] += 1

        return sorted(seen.values(), key=lambda d: d["document_name"])

    def delete_document(self, document_id: str) -> None:
        """
        Delete all chunks belonging to *document_id*.

        Args:
            document_id: The document_id string returned by ingest_text().
        """
        self._collection.delete(where={"document_id": {"$eq": document_id}})
        logger.info("delete_document: removed all chunks for %r", document_id)

    def clear(self) -> None:
        """Delete all chunks from the collection."""
        self._collection.delete(where={"document_id": {"$ne": ""}})
        logger.info("clear: removed all documents from collection")

    def add_document(self, text: str, source: str) -> str:
        """
        Convenience wrapper around ingest_text() with a source name.

        Args:
            text: Raw document text.
            source: Human-readable source name (e.g. filename).

        Returns:
            The document_id assigned by ingest_text().
        """
        return self.ingest_text(text, document_name=source)
