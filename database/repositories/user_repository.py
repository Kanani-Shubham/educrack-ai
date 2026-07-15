"""
database/repositories/user_repository.py

Repository for User and Exam database operations.
All handlers must go through this repository — no raw queries in handlers.
"""
import logging
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from database.models import User, Exam

logger = logging.getLogger("user_repository")


class UserRepository:
    """Handles all database interactions for the User model."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_telegram_id(self, telegram_id: int) -> Optional[User]:
        """Fetch a user by their Telegram ID. Returns None if not found."""
        result = await self._session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        telegram_id: int,
        name: Optional[str],
        username: Optional[str],
        language: str = "en",
    ) -> User:
        """Create and persist a new user row. Returns the created User."""
        user = User(
            telegram_id=telegram_id,
            name=name,
            username=username,
            language=language,
        )
        self._session.add(user)
        await self._session.commit()
        await self._session.refresh(user)
        logger.info("Created new user telegram_id=%s", telegram_id)
        return user

    async def update_language(self, user: User, language: str) -> User:
        """Update the user's preferred language."""
        user.language = language
        await self._session.commit()
        await self._session.refresh(user)
        return user

    async def update_exam(self, user: User, exam_id: int) -> User:
        """Set the user's active exam."""
        user.current_exam_id = exam_id
        await self._session.commit()
        await self._session.refresh(user)
        return user

    async def get_or_create(
        self,
        telegram_id: int,
        name: Optional[str],
        username: Optional[str],
    ) -> tuple[User, bool]:
        """
        Fetch user if exists, otherwise create them.
        Returns (user, created) where created=True means a new row was inserted.
        """
        user = await self.get_by_telegram_id(telegram_id)
        if user:
            return user, False
        user = await self.create(telegram_id, name, username)
        return user, True


class ExamRepository:
    """Handles all database interactions for the Exam model."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_all(self) -> list[Exam]:
        """Return all exams in the database."""
        result = await self._session.execute(select(Exam).order_by(Exam.id))
        return list(result.scalars().all())

    async def get_by_id(self, exam_id: int) -> Optional[Exam]:
        """Fetch an exam by its ID. Returns None if not found."""
        result = await self._session.execute(
            select(Exam).where(Exam.id == exam_id)
        )
        return result.scalar_one_or_none()

    async def seed_defaults(self) -> None:
        """
        Seed the standard Indian government exams if the table is empty.
        Safe to call on every startup — idempotent.
        """
        existing = await self.get_all()
        if existing:
            return

        default_exams = [
            Exam(name="UPSC CSE", description="Union Public Service Commission Civil Services Exam"),
            Exam(name="SSC CGL", description="Staff Selection Commission Combined Graduate Level"),
            Exam(name="SSC CHSL", description="Staff Selection Commission Combined Higher Secondary Level"),
            Exam(name="Banking (IBPS/SBI PO)", description="Institute of Banking Personnel Selection & SBI Probationary Officer"),
            Exam(name="Banking (Clerk)", description="IBPS & SBI Clerical Exams"),
            Exam(name="RRB NTPC", description="Railway Recruitment Board Non-Technical Popular Categories"),
            Exam(name="RRB Group D", description="Railway Recruitment Board Group D"),
            Exam(name="Delhi Police", description="Delhi Police Constable & Head Constable"),
            Exam(name="UP Police", description="Uttar Pradesh Police Constable & SI"),
            Exam(name="CTET / TET", description="Central Teacher Eligibility Test / State TET"),
            Exam(name="NDA", description="National Defence Academy Exam"),
            Exam(name="CDS", description="Combined Defence Services Exam"),
            Exam(name="Other", description="Other Government Exams"),
        ]
        for exam in default_exams:
            self._session.add(exam)
        await self._session.commit()
        logger.info("Seeded %d default exams.", len(default_exams))
