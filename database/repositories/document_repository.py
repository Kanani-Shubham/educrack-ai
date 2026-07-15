"""
database/repositories/document_repository.py

Repository for SyllabusDocument and Topic database operations.
All handlers must go through this layer — no raw SQL in handlers.
"""
import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SyllabusDocument, Topic

logger = logging.getLogger("document_repository")


class DocumentRepository:
    """CRUD operations for SyllabusDocument."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        user_id: int,
        exam_id: int,
        file_name: str,
        storage_path: str,
        document_type: str = "syllabus",
    ) -> SyllabusDocument:
        """Create a new SyllabusDocument row with status='pending'."""
        doc = SyllabusDocument(
            user_id=user_id,
            exam_id=exam_id,
            file_name=file_name,
            storage_path=storage_path,
            document_type=document_type,
            embedding_status="pending",
        )
        self._session.add(doc)
        await self._session.commit()
        await self._session.refresh(doc)
        logger.info("Created SyllabusDocument id=%d for user_id=%d", doc.id, user_id)
        return doc

    async def update_status(self, doc_id: int, status: str) -> Optional[SyllabusDocument]:
        """Update embedding_status: pending | processing | done | failed."""
        result = await self._session.execute(
            select(SyllabusDocument).where(SyllabusDocument.id == doc_id)
        )
        doc = result.scalar_one_or_none()
        if doc:
            doc.embedding_status = status
            await self._session.commit()
            await self._session.refresh(doc)
            logger.info("Document id=%d status → %s", doc_id, status)
        return doc

    async def get_done_for_user(self, user_id: int) -> list[SyllabusDocument]:
        """Return all successfully embedded documents for a user."""
        result = await self._session.execute(
            select(SyllabusDocument).where(
                SyllabusDocument.user_id == user_id,
                SyllabusDocument.embedding_status == "done",
            )
        )
        return list(result.scalars().all())

    async def get_by_id(self, doc_id: int) -> Optional[SyllabusDocument]:
        result = await self._session.execute(
            select(SyllabusDocument).where(SyllabusDocument.id == doc_id)
        )
        return result.scalar_one_or_none()


class TopicRepository:
    """CRUD operations for Topic."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_many(
        self,
        topics_data: list[dict],
        exam_id: int,
        source_document_id: int,
    ) -> None:
        """Bulk-insert topics extracted from a syllabus analysis response."""
        inserted = 0
        for t in topics_data:
            subtopics = t.get("subtopics", [])
            subtopic_str = ", ".join(subtopics) if isinstance(subtopics, list) else str(subtopics)
            topic = Topic(
                exam_id=exam_id,
                source_document_id=source_document_id,
                topic=t.get("topic", "Unknown")[:255],
                subtopic=subtopic_str[:255],
                weightage=t.get("weightage", "Medium"),
                difficulty_hint=t.get("difficulty_hint", "Medium"),
            )
            self._session.add(topic)
            inserted += 1
        await self._session.commit()
        logger.info(
            "Inserted %d topics — exam_id=%d doc_id=%d",
            inserted, exam_id, source_document_id,
        )

    async def get_by_user_and_exam(self, user_id: int, exam_id: int) -> list[Topic]:
        """
        Fetch distinct topics from documents uploaded by a specific user
        for a specific exam.
        """
        result = await self._session.execute(
            select(Topic)
            .join(SyllabusDocument, Topic.source_document_id == SyllabusDocument.id)
            .where(
                SyllabusDocument.user_id == user_id,
                Topic.exam_id == exam_id,
            )
            .order_by(Topic.id)
        )
        return list(result.scalars().all())
