"""
app/handlers/quiz.py

Phase 4 — Practice MCQ quiz handler.

Full FSM flow:
  1. User taps '📝 Practice MCQ'       → start_quiz()         → choosing_difficulty
  2. User picks difficulty              → handle_difficulty()   → choosing_topic
  3. User picks topic (paginated)       → handle_topic()        → choosing_count
  4. User picks question count          → handle_count()        → answering
       ↳ Groq generates MCQs
       ↳ Questions persisted to DB BEFORE first one is displayed
       ↳ First question sent
  5. User taps A / B / C / D            → handle_answer()       → answering (loops)
  6. User taps 'Next Question'          → handle_next()         → answering (loops)
  7. User taps 'See Results'            → handle_results()      → FSM cleared

Non-negotiable (from BUILD_PROMPT):
  • No question is shown without being persisted to `questions` table first.
  • No LLM call outside ai/mcq_service.py.
  • All DB access goes through repository classes.
"""
import asyncio
import logging
import time

from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext

from ai.mcq_service import generate_mcqs, make_question_hash
from app.keyboards.quiz import (
    answer_keyboard,
    count_keyboard,
    difficulty_keyboard,
    next_or_result_keyboard,
    topic_keyboard,
)
from app.states.quiz import QuizStates
from database.repositories.document_repository import TopicRepository
from database.repositories.quiz_repository import QuestionRepository, QuizRepository
from database.repositories.user_repository import ExamRepository, UserRepository
from database.session import async_session_maker
from rag import embeddings as emb
from rag import vector_store

logger = logging.getLogger("handler.quiz")
router = Router()

_TRIGGER_TEXTS = {"📚 Practice MCQ", "📚 अभ्यास MCQ"}


# ---------------------------------------------------------------------------
# Helper — format a question for display
# ---------------------------------------------------------------------------

def _format_question(
    q_num: int,
    total: int,
    question_text: str,
    option_a: str,
    option_b: str,
    option_c: str,
    option_d: str,
    difficulty: str,
    topic: str,
) -> str:
    """Build a rich-text question card with options."""
    diff_icons = {"Easy": "🟢", "Medium": "🟡", "Hard": "🔴"}
    diff_icon = diff_icons.get(difficulty, "⚪")

    return (
        f"<b>Question {q_num}/{total}</b>  {diff_icon} {difficulty}\n"
        f"📂 <i>{topic}</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{question_text}\n\n"
        f"<b>A)</b> {option_a}\n"
        f"<b>B)</b> {option_b}\n"
        f"<b>C)</b> {option_c}\n"
        f"<b>D)</b> {option_d}"
    )


# ---------------------------------------------------------------------------
# 1. Entry — '📝 Practice MCQ' button
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_TRIGGER_TEXTS))
async def start_quiz(message: types.Message, state: FSMContext) -> None:
    """Clear any prior FSM state, verify the user is onboarded, show difficulty picker."""
    await state.clear()

    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_telegram_id(message.from_user.id)

    if not user or not user.current_exam_id:
        await message.answer("⚠️ Please complete setup first by sending /start.")
        return

    await state.update_data(
        user_db_id=user.id,
        exam_id=user.current_exam_id,
        telegram_id=user.telegram_id,
    )

    await message.answer(
        "📝 <b>Practice MCQ</b>\n\n"
        "Select difficulty level:",
        parse_mode="HTML",
        reply_markup=difficulty_keyboard(),
    )
    await state.set_state(QuizStates.choosing_difficulty)


# ---------------------------------------------------------------------------
# 2. Difficulty selection
# ---------------------------------------------------------------------------

@router.callback_query(QuizStates.choosing_difficulty, F.data.startswith("diff:"))
async def handle_difficulty(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Save difficulty, load topics from DB, show topic picker."""
    difficulty = callback.data.split(":")[1]
    await state.update_data(difficulty=difficulty)

    data = await state.get_data()
    user_db_id = data["user_db_id"]
    exam_id = data["exam_id"]

    # Fetch topics from DB for this user + exam
    async with async_session_maker() as session:
        topic_repo = TopicRepository(session)
        exam_repo = ExamRepository(session)
        db_topics = await topic_repo.get_by_user_and_exam(user_db_id, exam_id)
        exam = await exam_repo.get_by_id(exam_id)
        exam_name = exam.name if exam else "General"

    await state.update_data(exam_name=exam_name)

    # Unique topic names
    topic_names = list(dict.fromkeys(t.topic for t in db_topics))

    if not topic_names:
        # No uploaded documents → still allow 'Entire Syllabus' (general knowledge)
        await callback.message.edit_text(
            f"✅ Difficulty: <b>{difficulty}</b>\n\n"
            "📤 You haven't uploaded any study material yet.\n"
            "I'll generate questions from <b>general knowledge</b> for your exam.\n\n"
            "How many questions?",
            parse_mode="HTML",
            reply_markup=count_keyboard(),
        )
        await state.update_data(topic_names=[], selected_topic="Entire Syllabus")
        await state.set_state(QuizStates.choosing_count)
        await callback.answer()
        return

    await state.update_data(topic_names=topic_names)

    await callback.message.edit_text(
        f"✅ Difficulty: <b>{difficulty}</b>\n\n"
        "📂 Choose a topic:",
        parse_mode="HTML",
        reply_markup=topic_keyboard(topic_names, page=0),
    )
    await state.set_state(QuizStates.choosing_topic)
    await callback.answer()


# ---------------------------------------------------------------------------
# 3. Topic selection + pagination
# ---------------------------------------------------------------------------

@router.callback_query(QuizStates.choosing_topic, F.data.startswith("qtopic_page:"))
async def handle_topic_page(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Paginate the topic list without changing state."""
    page = int(callback.data.split(":")[1])
    data = await state.get_data()
    topic_names = data.get("topic_names", [])
    await callback.message.edit_reply_markup(
        reply_markup=topic_keyboard(topic_names, page=page),
    )
    await callback.answer()


@router.callback_query(QuizStates.choosing_topic, F.data.startswith("qtopic:"))
async def handle_topic(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Save selected topic, show question count picker."""
    value = callback.data.split(":")[1]
    data = await state.get_data()
    topic_names = data.get("topic_names", [])

    if value == "all":
        selected_topic = "Entire Syllabus"
    else:
        idx = int(value)
        selected_topic = topic_names[idx] if idx < len(topic_names) else "Entire Syllabus"

    await state.update_data(selected_topic=selected_topic)

    await callback.message.edit_text(
        f"✅ Topic: <b>{selected_topic}</b>\n\n"
        "🔢 How many questions?",
        parse_mode="HTML",
        reply_markup=count_keyboard(),
    )
    await state.set_state(QuizStates.choosing_count)
    await callback.answer()


# ---------------------------------------------------------------------------
# 4. Question count → Generate MCQs → Persist → Show first question
# ---------------------------------------------------------------------------

@router.callback_query(QuizStates.choosing_count, F.data.startswith("qcount:"))
async def handle_count(callback: types.CallbackQuery, state: FSMContext) -> None:
    """
    The heavy-lifting step:
      1. Retrieve context chunks from ChromaDB (if available)
      2. Fetch previously-seen question hashes for dedup
      3. Call Groq to generate MCQs
      4. Persist all questions to DB BEFORE showing the first one
      5. Send question #1 with A/B/C/D inline buttons
    """
    count = int(callback.data.split(":")[1])
    data = await state.get_data()
    difficulty = data["difficulty"]
    selected_topic = data["selected_topic"]
    user_db_id = data["user_db_id"]
    exam_id = data["exam_id"]
    exam_name = data.get("exam_name", "General")

    await callback.message.edit_text(
        f"⏳ <b>Generating {count} questions…</b>\n\n"
        f"📂 Topic: {selected_topic}\n"
        f"🎯 Difficulty: {difficulty}\n\n"
        "<i>This may take 10-30 seconds depending on the AI model.</i>",
        parse_mode="HTML",
    )
    await callback.answer()

    # --- Step 1: Retrieve context from ChromaDB ---
    loop = asyncio.get_event_loop()
    context_chunks: list[str] = []

    if vector_store.collection_exists(user_db_id, exam_id):
        query_text = (
            selected_topic if selected_topic != "Entire Syllabus"
            else f"{exam_name} syllabus overview"
        )
        query_emb = await loop.run_in_executor(None, emb.embed_single, query_text)
        context_chunks = vector_store.query(user_db_id, exam_id, query_emb, n_results=6)

    # --- Step 2: Get dedup hashes ---
    async with async_session_maker() as session:
        q_repo = QuestionRepository(session)
        avoid_hashes = await q_repo.get_all_hashes_for_user(user_db_id)

    # --- Step 3: Call Groq ---
    try:
        raw_questions = await generate_mcqs(
            exam=exam_name,
            topic=selected_topic,
            difficulty=difficulty,
            count=count,
            context_chunks=context_chunks,
            avoid_question_hashes=avoid_hashes,
        )
    except Exception as e:
        logger.error("MCQ generation failed: %s", e)
        await callback.message.edit_text(
            "❌ <b>Generation failed.</b>\n\n"
            f"<i>{str(e)[:150]}</i>\n\n"
            "Please try again with '📝 Practice MCQ'.",
            parse_mode="HTML",
        )
        await state.clear()
        return

    if not raw_questions:
        await callback.message.edit_text(
            "❌ <b>No questions generated.</b>\n\n"
            "The AI returned an empty response. Please try again.",
            parse_mode="HTML",
        )
        await state.clear()
        return

    # --- Step 4: Hash + persist ALL questions BEFORE showing any ---
    for q in raw_questions:
        if not q.get("question_hash"):
            q["question_hash"] = make_question_hash(q.get("question", ""))

    async with async_session_maker() as session:
        quiz_repo = QuizRepository(session)
        q_repo = QuestionRepository(session)

        quiz = await quiz_repo.create(
            user_id=user_db_id,
            exam_id=exam_id,
            mode="practice",
            difficulty=difficulty,
            total_questions=len(raw_questions),
        )
        db_questions = await q_repo.create_many(quiz.id, raw_questions)

    # Save quiz state for answering phase
    question_ids = [q.id for q in db_questions]
    await state.update_data(
        quiz_id=quiz.id,
        question_ids=question_ids,
        current_index=0,
        correct=0,
        wrong=0,
        start_time=int(time.time()),
        question_start_time=int(time.time()),
    )
    await state.set_state(QuizStates.answering)

    # --- Step 5: Show question #1 ---
    first = db_questions[0]
    text = _format_question(
        q_num=1,
        total=len(db_questions),
        question_text=first.question_text,
        option_a=first.option_a,
        option_b=first.option_b,
        option_c=first.option_c,
        option_d=first.option_d,
        difficulty=first.difficulty,
        topic=first.topic,
    )
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=answer_keyboard(first.id),
    )
    logger.info(
        "Quiz id=%d started — %d questions for user=%d",
        quiz.id, len(db_questions), user_db_id,
    )


# ---------------------------------------------------------------------------
# 5. Answer handler — A / B / C / D
# ---------------------------------------------------------------------------

@router.callback_query(QuizStates.answering, F.data.startswith("ans:"))
async def handle_answer(callback: types.CallbackQuery, state: FSMContext) -> None:
    """
    Record the student's answer, show instant feedback with explanation,
    then present 'Next Question' or 'See Results'.
    """
    parts = callback.data.split(":")
    question_db_id = int(parts[1])
    answered = parts[2]  # A / B / C / D

    data = await state.get_data()
    current_index = data["current_index"]
    question_ids = data["question_ids"]
    correct_count = data["correct"]
    wrong_count = data["wrong"]
    q_start = data.get("question_start_time", int(time.time()))
    time_taken = int(time.time()) - q_start

    # Validate that the answered question matches the current one
    expected_id = question_ids[current_index]
    if question_db_id != expected_id:
        await callback.answer("⚠️ This question has already been answered.", show_alert=True)
        return

    # Fetch the question from DB to get the correct answer
    async with async_session_maker() as session:
        q_repo = QuestionRepository(session)
        question = await q_repo.get_by_id(question_db_id)

        if not question:
            await callback.answer("⚠️ Question not found.", show_alert=True)
            return

        is_correct = answered == question.correct_option

        # Record the answer in DB
        await q_repo.update_answer(
            question_id=question_db_id,
            answered_option=answered,
            is_correct=is_correct,
            time_taken_seconds=time_taken,
        )

    # Update FSM counters
    if is_correct:
        correct_count += 1
    else:
        wrong_count += 1

    await state.update_data(correct=correct_count, wrong=wrong_count)

    # Build feedback message
    if is_correct:
        feedback = f"✅ <b>Correct!</b>  You chose <b>{answered}</b>."
    else:
        feedback = (
            f"❌ <b>Wrong.</b>  You chose <b>{answered}</b>, "
            f"correct answer is <b>{question.correct_option}</b>."
        )

    explanation_text = ""
    if question.explanation:
        explanation_text = f"\n\n💡 <b>Explanation:</b>\n{question.explanation}"

    is_last = (current_index + 1) >= len(question_ids)

    score_line = f"\n\n📊 Score so far: {correct_count}/{current_index + 1}"

    await callback.message.edit_text(
        feedback + explanation_text + score_line,
        parse_mode="HTML",
        reply_markup=next_or_result_keyboard(is_last),
    )
    await callback.answer()


# ---------------------------------------------------------------------------
# 6. Next question handler
# ---------------------------------------------------------------------------

@router.callback_query(QuizStates.answering, F.data == "quiz_next")
async def handle_next(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Advance to the next question and display it."""
    data = await state.get_data()
    current_index = data["current_index"] + 1
    question_ids = data["question_ids"]

    if current_index >= len(question_ids):
        # Safety — shouldn't happen, but handle gracefully
        await _show_results(callback, state)
        return

    await state.update_data(
        current_index=current_index,
        question_start_time=int(time.time()),
    )

    q_id = question_ids[current_index]

    async with async_session_maker() as session:
        q_repo = QuestionRepository(session)
        question = await q_repo.get_by_id(q_id)

    if not question:
        await callback.message.edit_text("⚠️ Question data missing. Quiz aborted.")
        await state.clear()
        return

    text = _format_question(
        q_num=current_index + 1,
        total=len(question_ids),
        question_text=question.question_text,
        option_a=question.option_a,
        option_b=question.option_b,
        option_c=question.option_c,
        option_d=question.option_d,
        difficulty=question.difficulty,
        topic=question.topic,
    )
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=answer_keyboard(question.id),
    )
    await callback.answer()


# ---------------------------------------------------------------------------
# 7. Results handler
# ---------------------------------------------------------------------------

@router.callback_query(QuizStates.answering, F.data == "quiz_result")
async def handle_results(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Show the final quiz results and persist them."""
    await _show_results(callback, state)


async def _show_results(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Shared results logic used by both quiz_result callback and overflow guard."""
    data = await state.get_data()
    quiz_id = data["quiz_id"]
    correct = data["correct"]
    wrong = data["wrong"]
    total = len(data["question_ids"])
    start_time = data.get("start_time", int(time.time()))
    duration = int(time.time()) - start_time
    unanswered = total - correct - wrong

    # Persist quiz results
    async with async_session_maker() as session:
        quiz_repo = QuizRepository(session)
        await quiz_repo.update_results(
            quiz_id=quiz_id,
            correct_count=correct,
            wrong_count=wrong,
            duration_seconds=duration,
        )

    # Calculate stats
    pct = round((correct / total) * 100) if total > 0 else 0
    mins = duration // 60
    secs = duration % 60

    # Grade emoji
    if pct >= 80:
        grade = "🌟 Excellent!"
    elif pct >= 60:
        grade = "👍 Good job!"
    elif pct >= 40:
        grade = "💪 Keep practicing!"
    else:
        grade = "📖 Review this topic!"

    # Build per-topic breakdown from DB
    topic_stats: dict[str, dict] = {}
    async with async_session_maker() as session:
        q_repo = QuestionRepository(session)
        questions = await q_repo.get_by_quiz(quiz_id)

    for q in questions:
        t = q.topic or "General"
        if t not in topic_stats:
            topic_stats[t] = {"correct": 0, "total": 0}
        topic_stats[t]["total"] += 1
        if q.is_correct:
            topic_stats[t]["correct"] += 1

    topic_lines = ""
    for t, s in topic_stats.items():
        t_pct = round((s["correct"] / s["total"]) * 100) if s["total"] > 0 else 0
        icon = "✅" if t_pct >= 70 else ("⚠️" if t_pct >= 40 else "❌")
        topic_lines += f"\n  {icon} {t}: {s['correct']}/{s['total']} ({t_pct}%)"

    result_text = (
        f"📊 <b>Quiz Complete!</b>\n\n"
        f"{grade}\n\n"
        f"✅ Correct: <b>{correct}</b>\n"
        f"❌ Wrong: <b>{wrong}</b>\n"
    )
    if unanswered > 0:
        result_text += f"⏭ Unanswered: <b>{unanswered}</b>\n"
    result_text += (
        f"📈 Score: <b>{pct}%</b>\n"
        f"⏱ Time: <b>{mins}m {secs}s</b>\n"
        f"\n<b>Topic Breakdown:</b>{topic_lines}\n\n"
        "Use <b>📝 Practice MCQ</b> to start another round!"
    )

    await callback.message.edit_text(result_text, parse_mode="HTML")
    await state.clear()
    await callback.answer()
    logger.info(
        "Quiz id=%d completed — %d/%d correct (%d%%) in %dm%ds",
        quiz_id, correct, total, pct, mins, secs,
    )


# ---------------------------------------------------------------------------
# Guard — catch stray text messages while a quiz is active
# ---------------------------------------------------------------------------

@router.message(QuizStates.answering)
async def quiz_active_guard(message: types.Message) -> None:
    """
    FSM State: QuizStates.answering.
    Tells the user to use the inline buttons instead of typing.
    """
    await message.reply(
        "⚠️ <b>Quiz in progress!</b>\n\n"
        "Please answer using the <b>A / B / C / D</b> buttons above.\n\n"
        "Send /cancel to exit the quiz.",
        parse_mode="HTML",
    )


@router.message(QuizStates.choosing_difficulty)
@router.message(QuizStates.choosing_topic)
@router.message(QuizStates.choosing_count)
async def quiz_setup_guard(message: types.Message) -> None:
    """
    FSM States: choosing_difficulty | choosing_topic | choosing_count.
    User tried typing instead of tapping an inline button.
    """
    await message.reply(
        "⚠️ Please use the <b>buttons</b> shown above to make your selection.\n\n"
        "Send /cancel to abort.",
        parse_mode="HTML",
    )
