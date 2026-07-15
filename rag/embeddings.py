"""
rag/embeddings.py

Sentence embedding model wrapper using BAAI/bge-small-en-v1.5.
The model is loaded lazily on first call and reused (singleton pattern)
to avoid re-loading 130 MB weights on every request.

All functions are synchronous — callers in async contexts must wrap them
in asyncio.get_event_loop().run_in_executor(None, ...) to avoid blocking.
"""
import logging
from typing import Optional

logger = logging.getLogger("embeddings")

_MODEL_NAME = "BAAI/bge-small-en-v1.5"
_model_instance = None


def _get_model():
    """Lazy-load the embedding model singleton."""
    global _model_instance
    if _model_instance is None:
        logger.info(
            "Loading embedding model '%s' — first-time download may take a minute...",
            _MODEL_NAME,
        )
        from sentence_transformers import SentenceTransformer
        _model_instance = SentenceTransformer(_MODEL_NAME)
        logger.info("Embedding model loaded successfully.")
    return _model_instance


def embed_texts(texts: list[str]) -> list[list[float]]:
    """
    Embed a list of strings. Returns one vector per input string.
    Vectors are L2-normalized (cosine-similarity ready).

    Args:
        texts: List of non-empty strings to embed.

    Returns:
        List of float lists, length matches input.
    """
    if not texts:
        return []
    model = _get_model()
    embeddings = model.encode(
        texts,
        show_progress_bar=False,
        normalize_embeddings=True,
        batch_size=32,
    )
    return embeddings.tolist()


def embed_single(text: str) -> list[float]:
    """Convenience wrapper to embed a single string."""
    return embed_texts([text])[0]
