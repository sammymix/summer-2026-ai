"""
week6-memory/embeddings.py

Shared sentence-transformers model singleton.
All stores (MemoryStore, EpisodeStore, FactStore) call get_embedding_model()
instead of constructing SentenceTransformer directly, so the model is
loaded only once per process.
"""

import logging

from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

_DEFAULT_MODEL = "all-MiniLM-L6-v2"
_cache: dict[str, SentenceTransformer] = {}


def get_embedding_model(model_name: str = _DEFAULT_MODEL) -> SentenceTransformer:
    """
    Return a cached SentenceTransformer instance for model_name.

    Loads the model on first call; returns the cached instance on every
    subsequent call with the same model_name. Thread-safety is sufficient
    for CPython (GIL) but not for multi-process scenarios.

    Args:
        model_name: sentence-transformers model identifier.

    Returns:
        A SentenceTransformer ready for .encode() calls.
    """
    if model_name not in _cache:
        logger.info("Loading embedding model: %s", model_name)
        _cache[model_name] = SentenceTransformer(model_name)
    return _cache[model_name]
