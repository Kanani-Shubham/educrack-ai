"""
database/repositories/quiz_repository.py

Repository for Quiz and Question database operations.

Non-negotiable rule (from BUILD_PROMPT):
  No question is shown to a student without being persisted to the
  `questions` table first — this is what makes dedup (question_hash)
  and progress tracking possible.
"""
import logging
from typing import Optional

from sqlalchemy import select, distinct
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import Quiz, Question

logger = logging.getLogger("quiz_repository")


class QuizRepository:
    """CRUD operations for the Quiz model."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        user_id: int,
        exam_id: int,
        mode: str,
        difficulty: str,
        total_questions: int,
    ) -> Quiz:
        """Create a new quiz session row."""
        quiz = Quiz(
            user_id=user_id,
            exam_id=exam_id,
            mode=mode,
            difficulty=difficulty,
            total_questions=total_questions,
        )
        self._session.add(quiz)
        await self._session.commit()
        await self._session.refresh(quiz)
        logger.info("Created Quiz id=%d for user_id=%d", quiz.id, user_id)
        return quiz

    async def update_results(
        self,
        quiz_id: int,
        correct_count: int,
        wrong_count: int,
        duration_seconds: int,
    ) -> Optional[Quiz]:
        """Persist final quiz results after completion."""
        result = await self._session.execute(
            select(Quiz).where(Quiz.id == quiz_id)
        )
        quiz = result.scalar_one_or_none()
        if quiz:
            quiz.correct_count = correct_count
            quiz.wrong_count = wrong_count
            quiz.duration_seconds = duration_seconds
            await self._session.commit()
            await self._session.refresh(quiz)
        return quiz

    async def get_by_id(self, quiz_id: int) -> Optional[Quiz]:
        result = await self._session.execute(
            select(Quiz).where(Quiz.id == quiz_id)
        )
        return result.scalar_one_or_none()


class QuestionRepository:
    """CRUD operations for the Question model."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_many(
        self,
        quiz_id: int,
        questions_data: list[dict],
    ) -> list[Question]:
        """
        Persist all questions for a quiz before any are displayed.
        Returns created Question objects with their assigned DB IDs.
        """
        created: list[Question] = []
        for q in questions_data:
            options = q.get("options", {})
            question = Question(
                quiz_id=quiz_id,
                question_text=q.get("question", "")[:2000],
                option_a=options.get("A", "")[:500],
                option_b=options.get("B", "")[:500],
                option_c=options.get("C", "")[:500],
                option_d=options.get("D", "")[:500],
                correct_option=q.get("correct_option", "A"),
                explanation=(q.get("explanation") or "")[:1000],
                topic=(q.get("topic") or "General")[:255],
                subtopic=(q.get("subtopic") or "")[:255],
                difficulty=q.get("difficulty", "Medium"),
                question_hash=q.get("question_hash", ""),
            )
            self._session.add(question)
            created.append(question)

        await self._session.commit()
        for q in created:
            await self._session.refresh(q)

        logger.info("Persisted %d questions for quiz_id=%d", len(created), quiz_id)
        return created

    async def update_answer(
        self,
        question_id: int,
        answered_option: str,
        is_correct: bool,
        time_taken_seconds: int,
    ) -> Optional[Question]:
        """Record the student's answer for a question."""
        result = await self._session.execute(
            select(Question).where(Question.id == question_id)
        )
        question = result.scalar_one_or_none()
        if question:
            question.answered_option = answered_option
            question.is_correct = is_correct
            question.time_taken_seconds = time_taken_seconds
            await self._session.commit()
            await self._session.refresh(question)
        return question

    async def get_by_quiz(self, quiz_id: int) -> list[Question]:
        """Return all questions for a quiz, ordered by insertion."""
        result = await self._session.execute(
            select(Question).where(Question.quiz_id == quiz_id).order_by(Question.id)
        )
        return list(result.scalars().all())

    async def get_by_id(self, question_id: int) -> Optional[Question]:
        result = await self._session.execute(
            select(Question).where(Question.id == question_id)
        )
        return result.scalar_one_or_none()

    async def get_all_hashes_for_user(self, user_id: int) -> list[str]:
        """
        Return all distinct question hashes seen by a user.
        Used to pass to the MCQ generation prompt to avoid repetition.
        """
        result = await self._session.execute(
            select(Question.question_hash)
            .join(Quiz, Question.quiz_id == Quiz.id)
            .where(
                Quiz.user_id == user_id,
                Question.question_hash != "",
            )
            .distinct()
        )
        return [row[0] for row in result.fetchall()]
