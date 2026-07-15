"""
tests/test_basic.py

Phase 1 & 2 basic sanity checks:
  - config loads all required keys
  - database connection works
  - ExamRepository.seed_defaults() is idempotent
  - UserRepository.get_or_create() works correctly
"""
import pytest
from sqlalchemy import select
from config import settings
from database.session import async_session_maker, engine
from database.models import Base, User
from database.repositories.user_repository import UserRepository, ExamRepository


# ---------------------------------------------------------------------------
# Config tests
# ---------------------------------------------------------------------------

def test_settings_bot_token() -> None:
    """BOT_TOKEN must be loaded and non-empty."""
    assert settings.bot_token, "BOT_TOKEN is empty"


def test_settings_groq_keys() -> None:
    """All three Groq API keys must be loaded."""
    assert settings.groq_api_key_1, "GROQ_API_KEY_1 is empty"
    assert settings.groq_api_key_2, "GROQ_API_KEY_2 is empty"
    assert settings.groq_api_key_3, "GROQ_API_KEY_3 is empty"


def test_settings_database_url() -> None:
    """DATABASE_URL must be non-empty."""
    assert settings.database_url, "DATABASE_URL is empty"


# ---------------------------------------------------------------------------
# Database tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_db_connection() -> None:
    """Database connection must work and return a valid result for SELECT 1."""
    async with async_session_maker() as session:
        result = await session.execute(select(1))
        assert result.scalar() == 1


@pytest.mark.asyncio
async def test_exam_seed_idempotent() -> None:
    """seed_defaults() must be safe to call multiple times without error."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_session_maker() as session:
        repo = ExamRepository(session)
        await repo.seed_defaults()
        exams_first = await repo.get_all()
        await repo.seed_defaults()  # second call must be a no-op
        exams_second = await repo.get_all()
    assert len(exams_first) == len(exams_second)
    assert len(exams_first) > 0


@pytest.mark.asyncio
async def test_user_get_or_create() -> None:
    """get_or_create must create a user on first call and return existing on second."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_session_maker() as session:
        repo = UserRepository(session)
        user, created = await repo.get_or_create(
            telegram_id=99999999,
            name="Test User",
            username="test_user",
        )
        assert created is True
        assert user.telegram_id == 99999999

        user2, created2 = await repo.get_or_create(
            telegram_id=99999999,
            name="Test User",
            username="test_user",
        )
        assert created2 is False
        assert user2.id == user.id
