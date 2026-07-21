"""
week7-rag/chunking_strategies.py

Five document chunking strategies for RAG preprocessing, plus
ChunkingEvaluator for comparing retrieval quality across strategies.
"""

import os
import re
import sys
import time
import logging
import shutil
import tempfile
import uuid
from pathlib import Path

import chromadb
import numpy as np

# ---------------------------------------------------------------------------
# Path setup
# ---------------------------------------------------------------------------
_WEEK6_PATH = str(Path(__file__).parent.parent / "week6-memory")
if _WEEK6_PATH not in sys.path:
    sys.path.insert(0, _WEEK6_PATH)

_WEEK7_PATH = str(Path(__file__).parent)
if _WEEK7_PATH not in sys.path:
    sys.path.insert(0, _WEEK7_PATH)

from embeddings import get_embedding_model          # noqa: E402
from document_store import DocumentChunk, RAGDocumentStore  # noqa: E402

os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ.setdefault("CHROMA_TELEMETRY", "False")

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _make_document_id(document_name: str) -> str:
    return f"doc_{hash(document_name) % 10000:04d}"


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two vectors; returns 0.0 for zero vectors."""
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return 0.0 if denom == 0.0 else float(np.dot(a, b) / denom)


def _sentence_positions(text: str, sentences: list[str]) -> list[tuple[int, int]]:
    """
    Return (start, end) character offsets in *text* for each sentence.
    Advances a cursor to avoid matching earlier duplicates.
    """
    positions: list[tuple[int, int]] = []
    cursor = 0
    for sent in sentences:
        pos = text.find(sent, cursor)
        if pos == -1:
            pos = cursor          # fallback: shouldn't happen with well-formed input
        positions.append((pos, pos + len(sent)))
        cursor = pos + len(sent)
    return positions


# ---------------------------------------------------------------------------
# Strategy 1 — Fixed-size character chunking
# ---------------------------------------------------------------------------

def chunk_fixed_size(
    text: str,
    document_name: str,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
) -> list[DocumentChunk]:
    """
    Split text into sliding windows of exactly chunk_size characters.

    No respect for word or sentence boundaries.  Each chunk starts
    (chunk_size - chunk_overlap) characters after the previous one.

    Args:
        text: Raw document text.
        document_name: Human-readable document label.
        chunk_size: Maximum character length per chunk.
        chunk_overlap: Characters shared between adjacent chunks.

    Returns:
        Ordered list of DocumentChunk objects.
    """
    if not text.strip():
        return []

    document_id = _make_document_id(document_name)
    step = max(1, chunk_size - chunk_overlap)
    chunks: list[DocumentChunk] = []
    idx = 0
    i = 0

    while i < len(text):
        end = min(i + chunk_size, len(text))
        content = text[i:end]
        if content.strip():
            chunks.append(DocumentChunk(
                chunk_id=f"{document_id}_chunk_{idx}",
                document_id=document_id,
                document_name=document_name,
                content=content,
                chunk_index=idx,
                start_char=i,
                end_char=end,
            ))
            idx += 1
        if end >= len(text):
            break
        i += step

    print(f"[CHUNKING] fixed_size: {document_name}: {len(chunks)} chunks")
    return chunks


# ---------------------------------------------------------------------------
# Strategy 2 — Sentence-based chunking
# ---------------------------------------------------------------------------

def chunk_by_sentence(
    text: str,
    document_name: str,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
) -> list[DocumentChunk]:
    """
    Accumulate sentences until chunk_size would be exceeded, then emit.

    Overlap is applied by re-including sentences from the end of the
    previous chunk until overlap chars are covered.  A single sentence
    that exceeds chunk_size is included as its own chunk.

    Args:
        text: Raw document text.
        document_name: Human-readable document label.
        chunk_size: Target character length per chunk.
        chunk_overlap: Characters re-included from the previous chunk.

    Returns:
        Ordered list of DocumentChunk objects.
    """
    if not text.strip():
        return []

    document_id = _make_document_id(document_name)
    sentences = [s for s in re.split(r'(?<=[.!?])\s+', text) if s.strip()]
    if not sentences:
        return []

    positions = _sentence_positions(text, sentences)
    chunks: list[DocumentChunk] = []
    chunk_idx = 0
    current: list[int] = []          # sentence indices in the current chunk

    def _emit(indices: list[int]) -> None:
        nonlocal chunk_idx
        start = positions[indices[0]][0]
        end = positions[indices[-1]][1]
        chunks.append(DocumentChunk(
            chunk_id=f"{document_id}_chunk_{chunk_idx}",
            document_id=document_id,
            document_name=document_name,
            content=text[start:end],
            chunk_index=chunk_idx,
            start_char=start,
            end_char=end,
        ))
        chunk_idx += 1

    def _overlap_tail(indices: list[int]) -> list[int]:
        """Return a suffix of *indices* whose combined text is <= chunk_overlap."""
        tail: list[int] = []
        total = 0
        for si in reversed(indices):
            s_len = len(sentences[si])
            if total > 0 and total + 1 + s_len > chunk_overlap:
                break
            tail.insert(0, si)
            total += (1 if total > 0 else 0) + s_len
        return tail

    for i in range(len(sentences)):
        if not current:
            current.append(i)
            continue

        # Span from start of current chunk to end of sentence i
        span_len = positions[i][1] - positions[current[0]][0]

        if span_len <= chunk_size:
            current.append(i)
        else:
            _emit(current)
            overlap = _overlap_tail(current)
            current = overlap + [i]   # single long sentence is included regardless

    if current:
        _emit(current)

    print(f"[CHUNKING] sentence: {document_name}: {len(chunks)} chunks")
    return chunks


# ---------------------------------------------------------------------------
# Strategy 3 — Paragraph-based chunking
# ---------------------------------------------------------------------------

def chunk_by_paragraph(
    text: str,
    document_name: str,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
) -> list[DocumentChunk]:
    """
    Split on paragraph boundaries (\\n\\n); fall back to sentence chunking
    for paragraphs that exceed chunk_size.

    Overlap is applied by prepending the last sentence of the previous
    chunk to the start of the next chunk.

    Args:
        text: Raw document text.
        document_name: Human-readable document label.
        chunk_size: Target character length per chunk.
        chunk_overlap: Controls sentence-level fallback overlap.

    Returns:
        Ordered list of DocumentChunk objects.
    """
    if not text.strip():
        return []

    document_id = _make_document_id(document_name)
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    # Expand oversized paragraphs via sentence chunking.
    # Pass "_para_" as document_name so the inner call doesn't print a
    # spurious [CHUNKING] line attributed to document_name.
    raw_chunks: list[str] = []
    for para in paragraphs:
        if len(para) <= chunk_size:
            raw_chunks.append(para)
        else:
            sub = chunk_by_sentence(para, "_para_", chunk_size, chunk_overlap)
            raw_chunks.extend(c.content for c in sub)

    if not raw_chunks:
        return []

    chunks: list[DocumentChunk] = []
    search_cursor = 0                # advance through text to avoid false find() matches

    for i, core in enumerate(raw_chunks):
        # Overlap: prepend last sentence of previous raw chunk
        prefix = ""
        if i > 0:
            prev_sents = [s for s in re.split(r'(?<=[.!?])\s+', raw_chunks[i - 1]) if s.strip()]
            if prev_sents:
                prefix = prev_sents[-1]

        content = (prefix + " " + core).strip() if prefix else core

        # Locate core's position in original text
        core_pos = text.find(core[:min(60, len(core))], search_cursor)
        if core_pos == -1:
            core_pos = search_cursor

        # Extend start backwards if we prepended an overlap sentence
        start = core_pos
        if prefix:
            prefix_pos = text.rfind(prefix, 0, core_pos)
            if prefix_pos != -1:
                start = prefix_pos

        end = min(core_pos + len(core), len(text))
        search_cursor = core_pos + len(core)

        chunks.append(DocumentChunk(
            chunk_id=f"{document_id}_chunk_{i}",
            document_id=document_id,
            document_name=document_name,
            content=content,
            chunk_index=i,
            start_char=max(0, start),
            end_char=end,
        ))

    print(f"[CHUNKING] paragraph: {document_name}: {len(chunks)} chunks")
    return chunks


# ---------------------------------------------------------------------------
# Strategy 4 — Recursive (delegates to RAGDocumentStore._chunk_text)
# ---------------------------------------------------------------------------

def chunk_recursive(
    text: str,
    document_name: str,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
) -> list[DocumentChunk]:
    """
    Reuse RAGDocumentStore._chunk_text — paragraph → sentence → word.

    Creates a temporary RAGDocumentStore in a temp directory solely to
    access the private _chunk_text method; the directory is cleaned up
    immediately after.

    Args:
        text: Raw document text.
        document_name: Human-readable document label.
        chunk_size: Target character length per chunk.
        chunk_overlap: Characters shared between adjacent chunks.

    Returns:
        Ordered list of DocumentChunk objects.
    """
    tmp_dir = tempfile.mkdtemp(prefix="rag_recursive_")
    try:
        store = RAGDocumentStore(
            persist_directory=tmp_dir,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        document_id = _make_document_id(document_name)
        # _chunk_text already prints its own [CHUNKING] line
        return store._chunk_text(text, document_id, document_name)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# Strategy 5 — Semantic chunking
# ---------------------------------------------------------------------------

def chunk_semantic(
    text: str,
    document_name: str,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
    similarity_threshold: float = 0.5,
    embedding_model=None,
) -> list[DocumentChunk]:
    """
    Split on semantic boundaries detected by consecutive sentence embeddings.

    A new chunk begins when the cosine similarity between sentence i-1 and
    sentence i drops below *similarity_threshold*, or when the current chunk
    exceeds *chunk_size*.  Overlap carries the last sentence of the previous
    chunk as a prefix.

    This is the most expensive strategy — prints progress.

    Args:
        text: Raw document text.
        document_name: Human-readable document label.
        chunk_size: Maximum character length per chunk.
        chunk_overlap: Characters re-included from the previous chunk
            (implemented as the last sentence of the previous chunk).
        similarity_threshold: Cosine similarity below which a boundary fires.
        embedding_model: Pre-loaded model; loaded via get_embedding_model() if None.

    Returns:
        Ordered list of DocumentChunk objects.
    """
    if not text.strip():
        return []

    document_id = _make_document_id(document_name)
    model = embedding_model or get_embedding_model()

    sentences = [s for s in re.split(r'(?<=[.!?])\s+', text) if s.strip()]
    if not sentences:
        return []

    print(f"[SEMANTIC] Embedding {len(sentences)} sentences for {document_name}...")
    embeddings = model.encode(sentences, show_progress_bar=False)
    print(f"[SEMANTIC] Done.")

    positions = _sentence_positions(text, sentences)
    chunks: list[DocumentChunk] = []
    chunk_idx = 0
    current: list[int] = [0]
    overlap_prefix = ""              # last sentence from the previous chunk

    def _emit(indices: list[int], prefix: str) -> None:
        nonlocal chunk_idx
        start = positions[indices[0]][0]
        end = positions[indices[-1]][1]
        core = text[start:end]
        content = (prefix + " " + core).strip() if prefix else core
        actual_start = text.rfind(prefix, 0, start) if prefix else start
        chunks.append(DocumentChunk(
            chunk_id=f"{document_id}_chunk_{chunk_idx}",
            document_id=document_id,
            document_name=document_name,
            content=content,
            chunk_index=chunk_idx,
            start_char=actual_start if prefix and actual_start >= 0 else start,
            end_char=end,
        ))
        chunk_idx += 1

    for i in range(1, len(sentences)):
        sim = _cosine_similarity(embeddings[i - 1], embeddings[i])
        current_len = positions[current[-1]][1] - positions[current[0]][0]

        if sim < similarity_threshold or current_len + 1 + len(sentences[i]) > chunk_size:
            _emit(current, overlap_prefix)
            overlap_prefix = sentences[current[-1]]
            current = [i]
        else:
            current.append(i)

    if current:
        _emit(current, overlap_prefix)

    print(f"[CHUNKING] semantic: {document_name}: {len(chunks)} chunks")
    return chunks


# ---------------------------------------------------------------------------
# ChunkingEvaluator
# ---------------------------------------------------------------------------

class ChunkingEvaluator:
    """
    Evaluates multiple chunking strategies against retrieval quality benchmarks.

    For each strategy, chunks a document, indexes it in an ephemeral Chroma
    collection (no disk persistence), and measures how often the correct
    passage appears in the top-k retrieved chunks.
    """

    def __init__(
        self,
        strategies: dict[str, callable],
        embedding_model=None,
    ) -> None:
        """
        Initialise the evaluator.

        Args:
            strategies: Maps strategy name → chunking function with signature
                fn(text, document_name, chunk_size, chunk_overlap).
            embedding_model: Pre-loaded sentence-transformers model; loaded
                via get_embedding_model() if None.
        """
        self.strategies = strategies
        self._model = embedding_model or get_embedding_model()

    def evaluate_retrieval(
        self,
        text: str,
        document_name: str,
        eval_cases: list[dict],
        chunk_size: int = 512,
        k: int = 3,
    ) -> dict:
        """
        Run all strategies and score their retrieval quality.

        For each strategy:
          1. Chunk the document.
          2. Index chunks in an ephemeral Chroma collection.
          3. For each eval case, embed the question and retrieve top-k chunks.
          4. Score = fraction of cases where any retrieved chunk contains
             eval_case["expected_chunk_contains"] (case-insensitive).

        Args:
            text: Document text to chunk and index.
            document_name: Human-readable label.
            eval_cases: List of dicts with keys:
                - "question": str
                - "expected_keywords": list[str]   (stored but unused in scoring)
                - "expected_chunk_contains": str   (substring match against retrieved)
            chunk_size: Passed to every chunking function.
            k: Number of top chunks retrieved per question.

        Returns:
            Dict mapping strategy_name → {
                chunk_count, avg_chunk_size, retrieval_score,
                hits, misses, miss_details, eval_time_seconds
            }
        """
        results: dict = {}

        for strategy_name, chunk_fn in self.strategies.items():
            t0 = time.time()
            print(f"\n[EVAL] Running strategy: {strategy_name}")

            # 1. Chunk
            chunks = chunk_fn(text, document_name, chunk_size=chunk_size, chunk_overlap=64)

            if not chunks:
                results[strategy_name] = {
                    "chunk_count": 0,
                    "avg_chunk_size": 0.0,
                    "retrieval_score": 0.0,
                    "hits": 0,
                    "misses": len(eval_cases),
                    "miss_details": [
                        {"question": c["question"], "best_chunk": ""}
                        for c in eval_cases
                    ],
                    "eval_time_seconds": round(time.time() - t0, 2),
                }
                continue

            # 2. Ephemeral Chroma collection (no disk I/O).
            # EphemeralClient is a process-level singleton so collection names
            # must be unique across multiple evaluate_retrieval() calls.
            safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", strategy_name)
            collection_name = f"eval_{safe_name}_{uuid.uuid4().hex[:8]}"
            chroma = chromadb.EphemeralClient()
            collection = chroma.create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"},
            )

            # 3. Embed and index
            ids = [c.chunk_id for c in chunks]
            embeddings = [self._model.encode(c.content).tolist() for c in chunks]
            documents = [c.content for c in chunks]
            collection.upsert(ids=ids, embeddings=embeddings, documents=documents)

            # 4. Score each eval case
            hits = 0
            miss_details: list[dict] = []

            for case in eval_cases:
                question = case["question"]
                expected = case.get("expected_chunk_contains", "").lower()

                q_vec = self._model.encode(question).tolist()
                n = min(k, len(chunks))
                raw = collection.query(query_embeddings=[q_vec], n_results=n)
                retrieved = raw["documents"][0] if raw["documents"] else []

                if any(expected in doc.lower() for doc in retrieved):
                    hits += 1
                else:
                    best = retrieved[0][:200] if retrieved else ""
                    miss_details.append({"question": question, "best_chunk": best})

            total = len(eval_cases)
            misses = total - hits
            score = hits / total if total > 0 else 0.0
            avg_size = sum(len(c.content) for c in chunks) / len(chunks)
            elapsed = time.time() - t0

            results[strategy_name] = {
                "chunk_count": len(chunks),
                "avg_chunk_size": round(avg_size, 1),
                "retrieval_score": round(score, 3),
                "hits": hits,
                "misses": misses,
                "miss_details": miss_details,
                "eval_time_seconds": round(elapsed, 2),
            }

            print(f"  chunks={len(chunks)}  score={score:.2f}  time={elapsed:.1f}s")

        self._print_comparison_table(results)
        return results

    def _print_comparison_table(self, results: dict) -> None:
        """Print a formatted side-by-side comparison of all strategy results."""
        header  = f"{'Strategy':<20} | {'Chunks':>6} | {'Avg Size':>8} | {'Retrieval Score':>15}"
        divider = "─" * 20 + "─|─" + "─" * 6 + "─|─" + "─" * 8 + "─|─" + "─" * 15
        print("\n" + header)
        print(divider)
        for name, r in results.items():
            print(
                f"{name:<20} | {r['chunk_count']:>6} | "
                f"{r['avg_chunk_size']:>8.0f} | "
                f"{r['retrieval_score']:>15.2f}"
            )
        print()
