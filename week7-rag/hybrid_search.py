"""
week7-rag/hybrid_search.py

Hybrid search combining vector similarity (Chroma) and BM25 keyword search,
fused with Reciprocal Rank Fusion (RRF).
"""

import logging
import sys
from pathlib import Path

from rank_bm25 import BM25Okapi

_WEEK7_PATH = str(Path(__file__).parent)
if _WEEK7_PATH not in sys.path:
    sys.path.insert(0, _WEEK7_PATH)

from document_store import DocumentChunk, RAGDocumentStore  # noqa: E402

logger = logging.getLogger(__name__)


class BM25Index:
    """
    Wraps rank_bm25.BM25Okapi to index and search DocumentChunk objects.

    The index is rebuilt in full each time chunks are added, since BM25Okapi
    is not incrementally updatable.
    """

    def __init__(self) -> None:
        """Initialise an empty BM25 index."""
        self._chunks: list[DocumentChunk] = []
        self._bm25: BM25Okapi | None = None
        self._tokenize = lambda text: text.lower().split()

    def add_chunks(self, chunks: list[DocumentChunk]) -> None:
        """
        Append *chunks* to the index and rebuild BM25Okapi.

        Args:
            chunks: DocumentChunk objects to add.
        """
        self._chunks.extend(chunks)
        tokenized = [self._tokenize(c.content) for c in self._chunks]
        self._bm25 = BM25Okapi(tokenized)

    def search(self, query: str, k: int = 20) -> list[tuple[DocumentChunk, float]]:
        """
        Return the top-k chunks ranked by BM25 score.

        Args:
            query: Free-text search query.
            k: Maximum number of results to return.

        Returns:
            List of (DocumentChunk, score) tuples sorted by score descending.
            Returns [] if the index is empty.
        """
        if self._bm25 is None or not self._chunks:
            return []

        tokens = self._tokenize(query)
        scores: list[float] = self._bm25.get_scores(tokens).tolist()

        ranked = sorted(
            zip(self._chunks, scores),
            key=lambda pair: pair[1],
            reverse=True,
        )
        return ranked[:k]

    def clear(self) -> None:
        """Reset the index to its initial empty state."""
        self._chunks = []
        self._bm25 = None


class HybridSearcher:
    """
    Combines Chroma vector search with BM25 keyword search using
    Reciprocal Rank Fusion (RRF) to produce a single ranked result list.
    """

    def __init__(
        self,
        document_store: RAGDocumentStore,
        rrf_k: int = 60,
    ) -> None:
        """
        Initialise the hybrid searcher.

        Args:
            document_store: An already-initialised RAGDocumentStore instance.
            rrf_k: RRF smoothing constant. Higher values reduce the impact of
                rank differences between the two retrieval systems.
        """
        self.document_store = document_store
        self.rrf_k = rrf_k
        self.bm25_index = BM25Index()
        self._rebuild_bm25_index()

    def _rebuild_bm25_index(self) -> None:
        """
        Populate the BM25 index from all chunks currently in the Chroma collection.
        """
        results = self.document_store._collection.get(
            include=["metadatas", "documents"]
        )

        chunks: list[DocumentChunk] = []
        if results["ids"]:
            for i, chunk_id in enumerate(results["ids"]):
                meta = results["metadatas"][i]
                content = results["documents"][i]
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

        if chunks:
            self.bm25_index.add_chunks(chunks)

        print(f"[BM25] Index built: {len(chunks)} chunks")

    def ingest_text(
        self,
        text: str,
        document_name: str,
        metadata: dict | None = None,
    ) -> str:
        """
        Ingest text into both Chroma and the BM25 index.

        Args:
            text: Full document text.
            document_name: Human-readable label forwarded to the underlying store.
            metadata: Extra fields forwarded to the underlying store.

        Returns:
            The generated document_id string.
        """
        return self.add_document(text, document_name, metadata)

    def ingest_file(self, filepath: str, metadata: dict | None = None) -> str:
        """
        Read a UTF-8 text file and ingest into both Chroma and the BM25 index.

        Args:
            filepath: Absolute or relative path to the file.
            metadata: Extra fields forwarded to the underlying store.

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
        text = path.read_text(encoding="utf-8")
        return self.add_document(text, document_name=path.name, metadata=metadata)

    def ingest_pdf(self, filepath: str, metadata: dict | None = None) -> str:
        """
        Extract text from a PDF and ingest into both Chroma and the BM25 index.

        Args:
            filepath: Absolute or relative path to the PDF file.
            metadata: Extra fields forwarded to the underlying store.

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
        text = "\n\n".join(p for p in pages if p.strip())
        return self.add_document(text, document_name=path.name, metadata=metadata)

    def add_document(
        self,
        text: str,
        document_name: str,
        metadata: dict | None = None,
    ) -> str:
        """
        Ingest a document into both Chroma and the BM25 index.

        Args:
            text: Full document text.
            document_name: Human-readable label forwarded to ingest_text().
            metadata: Extra fields forwarded to ingest_text().

        Returns:
            The generated document_id string.
        """
        document_id = self.document_store.ingest_text(text, document_name, metadata)

        # Re-fetch from Chroma so BM25 sees the exact same content that was
        # stored (post-chunking), rather than reproducing the chunking logic.
        results = self.document_store._collection.get(
            where={"document_id": {"$eq": document_id}},
            include=["metadatas", "documents"],
        )

        new_chunks: list[DocumentChunk] = []
        for i, chunk_id in enumerate(results["ids"]):
            meta = results["metadatas"][i]
            content = results["documents"][i]
            new_chunks.append(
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

        if new_chunks:
            self.bm25_index.add_chunks(new_chunks)

        return document_id

    def add_document_file(self, filepath: str) -> str:
        """
        Ingest a file (PDF or TXT) into both Chroma and the BM25 index.

        Delegates to RAGDocumentStore.ingest_file() which handles PDF
        extraction automatically, then syncs the new chunks into BM25.

        Args:
            filepath: Absolute or relative path to the file.

        Returns:
            The generated document_id string.

        Raises:
            FileNotFoundError: If filepath does not exist.
        """
        document_id = self.document_store.ingest_file(filepath)

        results = self.document_store._collection.get(
            where={"document_id": {"$eq": document_id}},
            include=["metadatas", "documents"],
        )

        new_chunks: list[DocumentChunk] = []
        for i, chunk_id in enumerate(results["ids"]):
            meta = results["metadatas"][i]
            content = results["documents"][i]
            new_chunks.append(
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

        if new_chunks:
            self.bm25_index.add_chunks(new_chunks)

        return document_id

    def _rrf_fusion(
        self,
        vector_results: list[DocumentChunk],
        bm25_results: list[tuple[DocumentChunk, float]],
    ) -> list[DocumentChunk]:
        """
        Merge two ranked lists into one using Reciprocal Rank Fusion.

        Each chunk accumulates RRF scores from both lists:
            score += 1 / (rrf_k + rank + 1)   (rank is 0-based)

        Chunks appearing in both lists receive the sum of both contributions.

        Args:
            vector_results: Chunks ordered by ascending cosine distance
                (best first), as returned by RAGDocumentStore.search().
            bm25_results: (chunk, bm25_score) pairs ordered by descending
                BM25 score, as returned by BM25Index.search().

        Returns:
            Deduplicated list of DocumentChunk objects sorted by combined
            RRF score descending.
        """
        rrf_scores: dict[str, float] = {}
        chunk_map: dict[str, DocumentChunk] = {}

        for rank, chunk in enumerate(vector_results):
            rrf_scores[chunk.chunk_id] = (
                rrf_scores.get(chunk.chunk_id, 0.0)
                + 1.0 / (self.rrf_k + rank + 1)
            )
            chunk_map[chunk.chunk_id] = chunk

        for rank, (chunk, _score) in enumerate(bm25_results):
            rrf_scores[chunk.chunk_id] = (
                rrf_scores.get(chunk.chunk_id, 0.0)
                + 1.0 / (self.rrf_k + rank + 1)
            )
            chunk_map[chunk.chunk_id] = chunk

        sorted_ids = sorted(
            rrf_scores, key=lambda cid: rrf_scores[cid], reverse=True
        )
        return [chunk_map[cid] for cid in sorted_ids]

    def search(
        self,
        query: str,
        k: int = 5,
        vector_k: int = 20,
        bm25_k: int = 20,
    ) -> list[DocumentChunk]:
        """
        Run hybrid search and return the top-k fused results.

        Executes vector search via RAGDocumentStore and BM25 search via
        BM25Index, then combines the ranked lists with RRF.

        Args:
            query: Free-text search query.
            k: Number of chunks to return after fusion.
            vector_k: Candidate pool size for the vector retrieval leg.
            bm25_k: Candidate pool size for the BM25 retrieval leg.

        Returns:
            Up to *k* DocumentChunk objects sorted by fused RRF score.
        """
        v_results, _distances = self.document_store.search(query, k=vector_k)
        b_results = self.bm25_index.search(query, k=bm25_k)

        fused = self._rrf_fusion(v_results, b_results)

        print(
            f"[HYBRID] vector:{len(v_results)} + bm25:{len(b_results)}"
            f" → {k} after fusion"
        )

        return fused[:k]
