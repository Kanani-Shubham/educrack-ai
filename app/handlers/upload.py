"""
app/handlers/upload.py

Phase 3 — PDF ingestion handler.

Flow:
  1. User taps 'Upload PDF' dashboard button  → prompt_upload()
  2. User sends a PDF document               → handle_pdf_upload()
  3. Background task runs full ingestion pipeline:
       extract_text → analyze_syllabus (Groq) → store topics
       → chunk → embed → ChromaDB
  4. Bot notifies user when done (or failed)

FSM State: * (any) for both handlers.
"""
import asyncio
import logging
from pathlib import Path

from aiogram import Router, F, Bot, types
from aiogram.filters import Command

from ai.mcq_service import analyze_syllabus
from database.repositories.document_repository import DocumentRepository, TopicRepository
from database.repositories.user_repository import ExamRepository, UserRepository
from database.session import async_session_maker
from rag import embeddings as emb
from rag import vector_store
from rag.chunker import chunk_text
from rag.pdf_parser import extract_text

logger = logging.getLogger("handler.upload")
router = Router()

UPLOADS_DIR = Path("uploads")
MAX_FILE_MB = 20
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024

_TRIGGER_TEXTS = {"📂 Upload PDF", "📂 PDF अपलोड"}


# ---------------------------------------------------------------------------
# Background ingestion pipeline
# ---------------------------------------------------------------------------

async def _ingest_pdf(
    bot: Bot,
    chat_id: int,
    doc_id: int,
    file_path: str,
    exam_name: str,
    user_db_id: int,
    exam_id: int,
) -> None:
    """
    Full PDF processing pipeline running as an asyncio background task.
    All CPU-bound operations (parsing, embedding) run in a thread-pool
    executor to keep the event loop responsive.
    """
    loop = asyncio.get_event_loop()

    async with async_session_maker() as session:
        doc_repo = DocumentRepository(session)
        topic_repo = TopicRepository(session)

        try:
            await doc_repo.update_status(doc_id, "processing")

            # Step 1 — Extract text (CPU-bound, run in thread pool)
            await bot.send_message(chat_id, "📄 Extracting text from PDF…")
            text = await loop.run_in_executor(None, extract_text, file_path)
            logger.info("Extracted %d chars from doc_id=%d", len(text), doc_id)

            # Step 2 — Syllabus analysis via Groq
            await bot.send_message(chat_id, "🧠 Analysing syllabus with AI…")
            analysis = await analyze_syllabus(text, exam_name)
            topics_data = analysis.get("topics", [])
            if topics_data:
                await topic_repo.create_many(topics_data, exam_id, doc_id)

            # Step 3 — Chunk text
            chunks = chunk_text(text)
            logger.info("Created %d chunks for doc_id=%d", len(chunks), doc_id)

            # Step 4 — Embed + store in ChromaDB (CPU-bound)
            if chunks:
                await bot.send_message(chat_id, "🔢 Creating vector embeddings…")
                embeddings = await loop.run_in_executor(None, emb.embed_texts, chunks)
                await loop.run_in_executor(
                    None,
                    vector_store.add_document,
                    user_db_id, exam_id, chunks, embeddings, doc_id,
                )

            # Step 5 — Mark done
            await doc_repo.update_status(doc_id, "done")

            topic_lines = "\n".join(
                f"  • {t.get('topic', '')}" for t in (topics_data or [])[:6]
            )
            extra = f"\n  …and {len(topics_data) - 6} more" if len(topics_data) > 6 else ""

            await bot.send_message(
                chat_id,
                f"✅ <b>PDF processed successfully!</b>\n\n"
                f"📚 <b>Topics detected:</b>\n{topic_lines}{extra}\n\n"
                "You can now use <b>📝 Practice MCQ</b> to start quizzing!",
                parse_mode="HTML",
            )
            logger.info("Ingestion complete: doc_id=%d user=%d", doc_id, user_db_id)

        except Exception as e:
            logger.error("Ingestion failed doc_id=%d: %s", doc_id, e, exc_info=True)
            await doc_repo.update_status(doc_id, "failed")
            await bot.send_message(
                chat_id,
                f"❌ <b>Processing failed.</b>\n\n"
                f"Could not process the PDF. Please try another file.\n\n"
                f"<i>Error: {str(e)[:120]}</i>",
                parse_mode="HTML",
            )


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_TRIGGER_TEXTS))
async def prompt_upload(message: types.Message) -> None:
    """
    FSM State: * (any).
    Responds to the 'Upload PDF' dashboard button.
    """
    await message.answer(
        "📤 <b>Upload Study Material</b>\n\n"
        "Please send me a PDF file:\n"
        "  • Syllabus\n"
        "  • Notes\n"
        "  • Previous Year Questions\n"
        "  • Textbook chapters\n\n"
        f"<i>Maximum size: {MAX_FILE_MB} MB  |  Format: PDF only</i>",
        parse_mode="HTML",
    )


@router.message(F.document)
async def handle_pdf_upload(message: types.Message, bot: Bot) -> None:
    """
    FSM State: * (any).
    Validates the uploaded file, saves it to disk, creates the DB record,
    and fires the ingestion pipeline as a background task.
    """
    doc = message.document

    # --- Validation ---
    if doc.mime_type != "application/pdf":
        await message.reply(
            "⚠️ <b>Invalid file type.</b>\n\n"
            "Please send a <b>PDF file</b> only (.pdf).",
            parse_mode="HTML",
        )
        return

    if doc.file_size > MAX_FILE_BYTES:
        size_mb = doc.file_size / 1024 / 1024
        await message.reply(
            f"⚠️ <b>File too large ({size_mb:.1f} MB).</b>\n\n"
            f"Maximum allowed size is <b>{MAX_FILE_MB} MB</b>.",
            parse_mode="HTML",
        )
        return

    # --- Load user from DB ---
    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_telegram_id(message.from_user.id)

        if not user or not user.current_exam_id:
            await message.reply(
                "⚠️ Please complete the setup first by sending /start."
            )
            return

        exam_repo = ExamRepository(session)
        exam = await exam_repo.get_by_id(user.current_exam_id)
        exam_name = exam.name if exam else "General"

        # --- Save file to disk ---
        user_dir = UPLOADS_DIR / str(user.id)
        user_dir.mkdir(parents=True, exist_ok=True)

        file_name = doc.file_name or f"{doc.file_id}.pdf"
        save_path = user_dir / file_name

        tg_file = await bot.get_file(doc.file_id)
        await bot.download_file(tg_file.file_path, destination=str(save_path))
        logger.info("Saved PDF '%s' for user_id=%d", file_name, user.id)

        # --- Create DB record ---
        doc_repo = DocumentRepository(session)
        db_doc = await doc_repo.create(
            user_id=user.id,
            exam_id=user.current_exam_id,
            file_name=file_name,
            storage_path=str(save_path),
        )

        # Capture primitives before session closes
        user_db_id = user.id
        exam_id = user.current_exam_id

    await message.reply(
        f"📄 <b>'{file_name}' received!</b>\n\n"
        "Processing has started. I'll notify you when it's ready — "
        "this usually takes 30–90 seconds.",
        parse_mode="HTML",
    )

    # Fire and forget — ingestion runs in background
    asyncio.create_task(
        _ingest_pdf(
            bot=bot,
            chat_id=message.chat.id,
            doc_id=db_doc.id,
            file_path=str(save_path),
            exam_name=exam_name,
            user_db_id=user_db_id,
            exam_id=exam_id,
        )
    )
