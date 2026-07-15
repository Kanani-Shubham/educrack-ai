"""
main.py

Application entry point.
- Initialises database
- Seeds exams
- Runs startup validation (DB / Groq / ChromaDB / upload folder)
- Registers all routers in correct order
- Attaches logging + error middlewares
- Starts Aiogram long-polling loop
"""
import asyncio
import logging
import os
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import settings

# ---------------------------------------------------------------------------
# Logging — must be configured before any module imports that log
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("main")

# ---------------------------------------------------------------------------
# Handler routers — imported in registration order
# (dashboard MUST be last — contains the fallback F.text handler)
# ---------------------------------------------------------------------------
from app.handlers.start import router as start_router
from app.handlers.upload import router as upload_router
from app.handlers.quiz import router as quiz_router
from app.handlers.dashboard import router as dashboard_router

# ---------------------------------------------------------------------------
# Middlewares
# ---------------------------------------------------------------------------
from app.middlewares.logging_middleware import LoggingMiddleware
from app.middlewares.error_middleware import ErrorMiddleware

# ---------------------------------------------------------------------------
# DB
# ---------------------------------------------------------------------------
from database.models import Base
from database.session import engine, async_session_maker
from database.repositories.user_repository import ExamRepository


# ===========================================================================
# Startup helpers
# ===========================================================================

async def init_db() -> None:
    logger.info("⏳ Initialising database schemas…")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("✓ Database schemas OK")


async def seed_exams() -> None:
    async with async_session_maker() as session:
        repo = ExamRepository(session)
        await repo.seed_defaults()
    logger.info("✓ Exam seed OK")


async def validate_groq() -> None:
    """Quick sync check that at least one Groq key is present."""
    key1 = os.getenv("GROQ_API_KEY_1", "")
    if not key1:
        logger.warning("⚠️  GROQ_API_KEY_1 not set — LLM calls will fail!")
    else:
        logger.info("✓ Groq keys present")


async def validate_chroma() -> None:
    chroma_dir = Path(settings.chroma_persist_directory)
    chroma_dir.mkdir(parents=True, exist_ok=True)
    logger.info("✓ ChromaDB directory: %s", chroma_dir.resolve())


async def validate_upload_folder() -> None:
    upload_dir = Path("uploads")
    upload_dir.mkdir(parents=True, exist_ok=True)
    logger.info("✓ Upload folder: %s", upload_dir.resolve())


async def startup_validation() -> None:
    """Run all startup checks and print a summary."""
    logger.info("=" * 55)
    logger.info("  EduCrack AI — Startup Validation")
    logger.info("=" * 55)

    checks = [
        ("Database", init_db),
        ("Exam seed", seed_exams),
        ("Groq keys", validate_groq),
        ("ChromaDB", validate_chroma),
        ("Upload folder", validate_upload_folder),
    ]

    all_ok = True
    for name, fn in checks:
        try:
            await fn()
        except Exception as e:
            logger.critical("✗ %s FAILED: %s", name, e)
            all_ok = False

    logger.info("=" * 55)
    if all_ok:
        logger.info("  All checks passed — bot is ready 🚀")
    else:
        logger.warning("  Some checks failed — review errors above")
    logger.info("=" * 55)


# ===========================================================================
# Router registration summary (logged at startup)
# ===========================================================================

_ROUTERS = [
    ("start_router", start_router),
    ("upload_router", upload_router),
    ("quiz_router", quiz_router),
    ("dashboard_router [fallback last]", dashboard_router),
]


def _log_router_summary() -> None:
    logger.info("Registered routers:")
    for name, _ in _ROUTERS:
        logger.info("  + %s", name)


# ===========================================================================
# Main
# ===========================================================================

async def main() -> None:
    if not settings.bot_token:
        logger.critical("BOT_TOKEN missing — exiting.")
        return

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    # ── Middlewares (outer — wrap ALL handlers) ──────────────────────────
    dp.update.outer_middleware(LoggingMiddleware())
    dp.update.outer_middleware(ErrorMiddleware())

    # ── Routers (ORDER MATTERS — dashboard last for fallback) ────────────
    for _, r in _ROUTERS:
        dp.include_router(r)
    _log_router_summary()

    # ── Lifecycle hooks ──────────────────────────────────────────────────
    async def on_startup(bot: Bot) -> None:
        await startup_validation()

    dp.startup.register(on_startup)

    # ── Polling ──────────────────────────────────────────────────────────
    logger.info("Starting polling loop…")
    try:
        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types(),
            drop_pending_updates=True,   # ignore updates queued while bot was offline
        )
    except (KeyboardInterrupt, SystemExit):
        logger.info("Polling stopped by user.")
    except Exception as e:
        logger.critical("Polling loop crashed: %s", e, exc_info=True)
    finally:
        logger.info("Closing bot session…")
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
