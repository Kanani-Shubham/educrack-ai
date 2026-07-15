"""
rag/vector_store.py

ChromaDB persistent vector store wrapper.
Collections are namespaced as 'u{user_db_id}_e{exam_id}' to keep each
student's knowledge base fully isolated.

All functions are synchronous — async callers must use run_in_executor.
"""
import logging
from typing import Optional

from config import settings

logger = logging.getLogger("vector_store")

_client_instance = None


def _get_client():
    """Lazy-initialise the ChromaDB persistent client (singleton)."""
    global _client_instance
    if _client_instance is None:
        import chromadb
        logger.info("Initialising ChromaDB at: %s", settings.chroma_persist_directory)
        _client_instance = chromadb.PersistentClient(
            path=settings.chroma_persist_directory
        )
    return _client_instance


def _collection_name(user_id: int, exam_id: int) -> str:
    return f"u{user_id}_e{exam_id}"


def add_document(
    user_id: int,
    exam_id: int,
    chunks: list[str],
    embeddings: list[list[float]],
    document_id: int,
) -> None:
    """
    Add text chunks and their pre-computed embeddings to the user's collection.
    IDs are namespaced per document to allow safe re-ingestion.

    Args:
        user_id: Database User.id (not telegram_id).
        exam_id: Database Exam.id.
        chunks: List of text chunks.
        embeddings: Pre-computed embedding vectors (same length as chunks).
        document_id: SyllabusDocument.id for metadata tracking.
    """
    if not chunks:
        logger.warning("No chunks to add for user=%s exam=%s", user_id, exam_id)
        return

    client = _get_client()
    import chromadb
    collection = client.get_or_create_collection(
        name=_collection_name(user_id, exam_id),
        metadata={"hnsw:space": "cosine"},
    )

    ids = [f"doc{document_id}_chunk{i}" for i in range(len(chunks))]
    metadatas = [
        {"document_id": document_id, "chunk_index": i}
        for i in range(len(chunks))
    ]

    # Delete existing chunks for this document before re-inserting (idempotent)
    try:
        existing_ids = [f"doc{document_id}_chunk{i}" for i in range(len(chunks) + 500)]
        collection.delete(ids=existing_ids)
    except Exception:
        pass  # Collection may not have these IDs yet

    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=chunks,
        metadatas=metadatas,
    )
    logger.info(
        "Added %d chunks to collection '%s'.",
        len(chunks), _collection_name(user_id, exam_id),
    )


def query(
    user_id: int,
    exam_id: int,
    query_embedding: list[float],
    n_results: int = 6,
) -> list[str]:
    """
    Retrieve the top-k most relevant chunks for a query embedding.

    Args:
        user_id: Database User.id.
        exam_id: Database Exam.id.
        query_embedding: Pre-computed embedding of the query.
        n_results: Number of top results to return.

    Returns:
        List of document strings (may be empty if no collection found).
    """
    client = _get_client()
    name = _collection_name(user_id, exam_id)

    try:
        collection = client.get_collection(name=name)
    except Exception:
        logger.info(
            "No ChromaDB collection for user=%s exam=%s — empty context.",
            user_id, exam_id,
        )
        return []

    count = collection.count()
    if count == 0:
        return []

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(n_results, count),
        include=["documents"],
    )
    return results.get("documents", [[]])[0]


def collection_exists(user_id: int, exam_id: int) -> bool:
    """Return True if the user has any embedded documents for this exam."""
    client = _get_client()
    try:
        col = client.get_collection(name=_collection_name(user_id, exam_id))
        return col.count() > 0
    except Exception:
        return False
