"""
rag/chunker.py

Character-based text chunker with configurable size and overlap.
Attempts to break chunks at natural boundaries (paragraphs > sentences > words)
to preserve semantic coherence for embedding and retrieval.
"""
import re
import logging

logger = logging.getLogger("chunker")

DEFAULT_CHUNK_SIZE = 1000   # characters per chunk
DEFAULT_OVERLAP = 150        # overlap between consecutive chunks
MIN_CHUNK_LENGTH = 60        # discard chunks shorter than this


def chunk_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
    min_chunk_length: int = MIN_CHUNK_LENGTH,
) -> list[str]:
    """
    Split text into overlapping chunks with natural boundary detection.

    Priority for break points (descending):
      1. Double newline (paragraph break)
      2. Single newline
      3. Period followed by space (sentence end)
      4. Hard character cut

    Args:
        text: Raw input text.
        chunk_size: Target maximum characters per chunk.
        overlap: Characters shared between consecutive chunks.
        min_chunk_length: Chunks shorter than this are discarded.

    Returns:
        List of non-empty text chunks.
    """
    if not text:
        return []

    # Normalize whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = text.strip()

    chunks: list[str] = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + chunk_size, text_len)

        if end < text_len:
            # Find the best break point within the window
            search_start = start + chunk_size // 2  # search in the latter half only

            # 1. Paragraph break
            bp = text.rfind("\n\n", search_start, end)
            if bp != -1:
                end = bp + 2
            else:
                # 2. Single newline
                bp = text.rfind("\n", search_start, end)
                if bp != -1:
                    end = bp + 1
                else:
                    # 3. Sentence-ending period
                    bp = text.rfind(". ", search_start, end)
                    if bp != -1:
                        end = bp + 2

        chunk = text[start:end].strip()
        if len(chunk) >= min_chunk_length:
            chunks.append(chunk)

        # Next chunk starts with overlap
        start = end - overlap if end < text_len else text_len

    logger.debug(
        "Chunked %d chars into %d chunks (size=%d, overlap=%d).",
        text_len, len(chunks), chunk_size, overlap,
    )
    return chunks
