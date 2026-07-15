"""
ai/mcq_service.py

The ONLY module that makes LLM calls in this project.
Handlers MUST NOT import GroqRotator or prompt_manager directly.

All Groq calls are wrapped in asyncio.run_in_executor() because GroqRotator
uses the synchronous `requests` library. This keeps the event loop unblocked.
"""
import asyncio
import hashlib
import logging
from functools import partial

from ai.groq_client import GroqRotator
from ai.prompt_manager import build_prompt

logger = logging.getLogger("mcq_service")

# Singleton Groq client reused across all service calls
_groq = GroqRotator()


async def _call_groq(system_prompt: str, user_prompt: str, json_mode: bool = True) -> dict:
    """
    Run a synchronous GroqRotator.chat() call in the thread pool.
    Keeps the async event loop unblocked during network I/O.
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None,
        partial(_groq.chat, system_prompt, user_prompt, json_mode=json_mode),
    )


async def analyze_syllabus(document_text: str, exam: str) -> dict:
    """
    Analyze an uploaded PDF and extract a structured topic map.

    Args:
        document_text: Raw text extracted from the PDF (first 8 000 chars used).
        exam: Target exam name (e.g. "UPSC CSE").

    Returns:
        Parsed dict with keys: exam_detected, document_type, topics, pyq_pattern.

    Raises:
        RuntimeError: Propagated from GroqRotator if all keys/retries exhausted.
    """
    system_prompt, user_prompt = build_prompt(
        "syllabus_analysis",
        document_text=document_text[:8000],
        exam=exam,
    )
    logger.info("Calling Groq for syllabus_analysis — exam=%s", exam)
    try:
        result = await _call_groq(system_prompt, user_prompt)
        logger.info("syllabus_analysis returned %d topics.", len(result.get("topics", [])))
        return result
    except Exception as e:
        logger.error("syllabus_analysis failed: %s", e)
        raise


async def generate_mcqs(
    exam: str,
    topic: str,
    difficulty: str,
    count: int,
    context_chunks: list[str],
    avoid_question_hashes: list[str],
) -> list[dict]:
    """
    Generate MCQ questions using Groq.

    Args:
        exam: Exam name (e.g. "SSC CGL").
        topic: Topic / subtopic string, or "Entire Syllabus".
        difficulty: "Easy" | "Medium" | "Hard" | "Mixed".
        count: Requested number of questions.
        context_chunks: Relevant text from ChromaDB (may be empty).
        avoid_question_hashes: List of question hashes to avoid repeating.

    Returns:
        List of question dicts matching the prompt schema.

    Raises:
        RuntimeError: Propagated from GroqRotator on total failure.
    """
    syllabus_context = (
        "\n\n---\n\n".join(context_chunks)
        if context_chunks
        else f"General knowledge about {topic} for {exam}."
    )

    system_prompt, user_prompt = build_prompt(
        "mcq_generation",
        exam=exam,
        topic=topic,
        difficulty=difficulty,
        num_questions=count,
        syllabus_context=syllabus_context,
        avoid_question_hashes=avoid_question_hashes[:50],
    )
    logger.info(
        "Calling Groq for mcq_generation — exam=%s topic=%s difficulty=%s count=%d",
        exam, topic, difficulty, count,
    )
    try:
        result = await _call_groq(system_prompt, user_prompt)
        questions = result.get("questions", [])
        logger.info("Groq returned %d questions.", len(questions))
        return questions
    except Exception as e:
        logger.error("mcq_generation failed: %s", e)
        raise


def make_question_hash(question_text: str) -> str:
    """
    Create a stable 32-char SHA256 fingerprint of a question for deduplication.
    Normalises whitespace and lowercases before hashing.
    """
    normalized = " ".join(question_text.lower().split())
    return hashlib.sha256(normalized.encode()).hexdigest()[:32]
