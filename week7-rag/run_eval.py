"""
week7-rag/run_eval.py

Runs the chunking strategy comparison and chunk-size sensitivity analysis.

Usage:
    cd week7-rag
    python run_eval.py
"""

import logging
import sys
from pathlib import Path

logging.basicConfig(level=logging.WARNING)

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------
_WEEK7 = str(Path(__file__).parent)
if _WEEK7 not in sys.path:
    sys.path.insert(0, _WEEK7)

from chunking_strategies import (   # noqa: E402
    ChunkingEvaluator,
    chunk_fixed_size,
    chunk_by_sentence,
    chunk_by_paragraph,
    chunk_recursive,
    chunk_semantic,
)
from eval_cases import AI_CONCEPTS_EVAL, PYTHON_NOTES_EVAL  # noqa: E402

# ---------------------------------------------------------------------------
# Load documents
# ---------------------------------------------------------------------------
DOCS_DIR = Path(__file__).parent / "documents"

ai_text     = (DOCS_DIR / "ai_concepts.txt").read_text(encoding="utf-8")
python_text = (DOCS_DIR / "python_notes.txt").read_text(encoding="utf-8")

# ---------------------------------------------------------------------------
# Full strategy comparison (chunk_size=512, k=3)
# ---------------------------------------------------------------------------
STRATEGIES = {
    "fixed_size": chunk_fixed_size,
    "sentence":   chunk_by_sentence,
    "paragraph":  chunk_by_paragraph,
    "recursive":  chunk_recursive,
    "semantic":   chunk_semantic,
}

evaluator = ChunkingEvaluator(strategies=STRATEGIES)

print("=" * 60)
print("=== Strategy comparison — ai_concepts ===")
print("=" * 60)
evaluator.evaluate_retrieval(ai_text, "ai_concepts", AI_CONCEPTS_EVAL, chunk_size=512, k=3)

print("=" * 60)
print("=== Strategy comparison — python_notes ===")
print("=" * 60)
evaluator.evaluate_retrieval(python_text, "python_notes", PYTHON_NOTES_EVAL, chunk_size=512, k=3)

# ---------------------------------------------------------------------------
# Chunk size sensitivity (recursive strategy only)
# ---------------------------------------------------------------------------
recursive_only = ChunkingEvaluator(strategies={"recursive": chunk_recursive})

print("=" * 60)
print("=== Chunk size sensitivity (recursive strategy) ===")
print("=" * 60)
print(f"{'chunk_size':>10} | {'chunks':>6} | {'avg chars':>9} | {'score':>5}")
print("-" * 40)
for size in [256, 512, 768, 1024]:
    result = recursive_only.evaluate_retrieval(
        ai_text, "ai_concepts", AI_CONCEPTS_EVAL,
        chunk_size=size, k=3,
    )
    r = result["recursive"]
    print(
        f"{size:>10} | {r['chunk_count']:>6} | "
        f"{r['avg_chunk_size']:>9.0f} | "
        f"{r['retrieval_score']:>5.2f}"
    )
print()
