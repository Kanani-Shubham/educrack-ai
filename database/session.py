import logging
from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from config import settings

logger = logging.getLogger("database")

# Detect SQLite to apply thread safety arguments
is_sqlite = settings.database_url.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}

logger.info("Initializing database with URL: %s", settings.database_url)

# Create the async engine
engine = create_async_engine(
    settings.database_url,
    echo=False,  # Set to True for SQL query debugging
    connect_args=connect_args,
    pool_pre_ping=True,  # Test connections before using them
)

# Async session maker
async_session_maker = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency generator for obtaining an asynchronous database session.
    Ensures the session is closed after use.
    """
    async with async_session_maker() as session:
        try:
            yield session
        except Exception as e:
            logger.error("Database session transaction error: %s", e)
            await session.rollback()
            raise e
        finally:
            await session.close()
