"""
rag/pdf_parser.py

PDF text extraction with a three-tier fallback chain:
  Tier 1: PyMuPDF (fitz)   — fast, handles most digital PDFs
  Tier 2: pdfplumber        — better for complex table/column layouts
  Tier 3: pytesseract OCR   — last resort for scanned image-only PDFs

MAX file size is enforced at the upload handler level, not here.
"""
import io
import logging
from pathlib import Path

logger = logging.getLogger("pdf_parser")

# If average characters per page is below this, the page is image-only
_MIN_CHARS_PER_PAGE = 50


def _extract_with_fitz(file_path: str) -> tuple[str, int]:
    """Extract text using PyMuPDF. Returns (text, page_count)."""
    import fitz  # PyMuPDF
    doc = fitz.open(file_path)
    page_count = doc.page_count
    pages = [page.get_text() for page in doc]
    doc.close()
    return "\n".join(pages), page_count


def _extract_with_pdfplumber(file_path: str) -> str:
    """Extract text using pdfplumber (handles complex layouts better)."""
    import pdfplumber
    pages = []
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            pages.append(text)
    return "\n".join(pages)


def _extract_with_ocr(file_path: str) -> str:
    """
    OCR fallback using pytesseract for scanned PDFs.
    Requires Tesseract to be installed on the system.
    """
    try:
        import fitz
        import pytesseract
        from PIL import Image
    except ImportError as e:
        logger.warning("OCR dependency not available: %s. Skipping OCR.", e)
        return ""

    doc = fitz.open(file_path)
    pages = []
    for page in doc:
        mat = fitz.Matrix(2, 2)  # 2x zoom improves OCR accuracy
        pix = page.get_pixmap(matrix=mat)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        try:
            text = pytesseract.image_to_string(img, lang="eng")
        except Exception as ocr_err:
            logger.warning("OCR failed on page %s: %s", page.number, ocr_err)
            text = ""
        pages.append(text)
    doc.close()
    return "\n".join(pages)


def _is_sparse(text: str, page_count: int) -> bool:
    """Return True if text density is too low — likely an image-based PDF."""
    if page_count == 0:
        return True
    return (len(text) / page_count) < _MIN_CHARS_PER_PAGE


def extract_text(file_path: str) -> str:
    """
    Main entry point. Attempts extraction in three tiers.

    Args:
        file_path: Absolute or relative path to the PDF file.

    Returns:
        Extracted text as a single string (stripped).

    Raises:
        ValueError: If the file is missing or no text could be extracted.
    """
    path = Path(file_path)
    if not path.exists():
        raise ValueError(f"PDF file not found: {file_path}")

    logger.info("Extracting text from: %s", path.name)

    # Tier 1 — PyMuPDF
    try:
        text, page_count = _extract_with_fitz(file_path)
        if not _is_sparse(text, page_count):
            logger.info("Extracted %d chars via PyMuPDF (%d pages).", len(text), page_count)
            return text.strip()
        logger.info("PyMuPDF text is sparse (%d chars / %d pages). Trying pdfplumber.", len(text), page_count)
    except Exception as e:
        logger.warning("PyMuPDF extraction failed: %s", e)
        page_count = 1

    # Tier 2 — pdfplumber
    try:
        text = _extract_with_pdfplumber(file_path)
        if not _is_sparse(text, page_count):
            logger.info("Extracted %d chars via pdfplumber.", len(text))
            return text.strip()
        logger.info("pdfplumber text is also sparse. Attempting OCR.")
    except Exception as e:
        logger.warning("pdfplumber extraction failed: %s", e)

    # Tier 3 — OCR
    try:
        text = _extract_with_ocr(file_path)
        if text.strip():
            logger.info("Extracted %d chars via OCR.", len(text))
            return text.strip()
    except Exception as e:
        logger.error("OCR extraction failed: %s", e)

    raise ValueError(
        f"Could not extract any text from '{path.name}'. "
        "The file may be corrupted, password-protected, or contain only images."
    )
