"""
app/handlers/dashboard.py

Handles every dashboard button that is NOT owned by another feature handler.
All 11 dashboard buttons produce a valid response.

Buttons handled:
  📝 Mock Test         → 20-Q Mixed quiz shortcut (pre-fills quiz FSM)
  💬 Chat with PDF     → stub with helpful message
  🎯 Weak Topics       → shows topics by accuracy from DB
  📊 Progress          → quiz history summary
  📅 Daily Quiz        → stub (Phase 7)
  ⭐ Bookmarks         → stub (Phase 8)
  🧠 AI Mentor         → stub (Phase 7)
  ⚙️ Settings          → change exam / language
  ❓ Help              → command list
  /cancel              → abort any active FSM state
  /menu                → (handled in start.py)

Fallback handler at the bottom catches anything else.
"""
import logging
from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy import select, func

from app.keyboards.onboarding import DASHBOARD_LABELS, dashboard_keyboard, back_to_dashboard_keyboard
from database.session import async_session_maker
from database.repositories.user_repository import UserRepository, ExamRepository
from database.models import Quiz, Question

logger = logging.getLogger("handler.dashboard")
router = Router()


# ---------------------------------------------------------------------------
# Helper — load user from DB or reply with error
# ---------------------------------------------------------------------------

async def _get_user_or_reply(message: types.Message):
    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_telegram_id(message.from_user.id)
    if not user:
        await message.answer("⚠️ Please send /start to set up your account.")
        return None
    return user


# ---------------------------------------------------------------------------
# /cancel — escape hatch
# ---------------------------------------------------------------------------

@router.message(Command("cancel"))
async def cmd_cancel(message: types.Message, state: FSMContext) -> None:
    current = await state.get_state()
    if current:
        await state.clear()
        await message.answer(
            "❌ <b>Cancelled.</b>\n\nUse the menu buttons below to continue.",
            parse_mode="HTML",
        )
    else:
        await message.answer("Nothing active to cancel.")


# ---------------------------------------------------------------------------
# Build trigger set from DASHBOARD_LABELS for all languages
# ---------------------------------------------------------------------------

def _triggers(key: str) -> set[str]:
    return {DASHBOARD_LABELS[lang][key] for lang in DASHBOARD_LABELS}


# ---------------------------------------------------------------------------
# 📝 Mock Test
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_triggers("mock")))
async def handle_mock_test(message: types.Message, state: FSMContext) -> None:
    await state.clear()
    user = await _get_user_or_reply(message)
    if not user:
        return

    async with async_session_maker() as session:
        exam_repo = ExamRepository(session)
        exam = await exam_repo.get_by_id(user.current_exam_id) if user.current_exam_id else None
        exam_name = exam.name if exam else "General"

    await state.update_data(
        user_db_id=user.id,
        exam_id=user.current_exam_id,
        exam_name=exam_name,
        difficulty="Mixed",
        selected_topic="Entire Syllabus",
        topic_names=[],
    )

    from app.keyboards.quiz import count_keyboard
    from app.states.quiz import QuizStates

    await message.answer(
        f"📝 <b>Mock Test</b>  —  {exam_name}\n\n"
        "Difficulty: <b>Mixed</b>  |  Topic: <b>Entire Syllabus</b>\n\n"
        "Select the number of questions:",
        parse_mode="HTML",
        reply_markup=count_keyboard(),
    )
    await state.set_state(QuizStates.choosing_count)


# ---------------------------------------------------------------------------
# 💬 Chat with PDF
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_triggers("chat_pdf")))
async def handle_chat_pdf(message: types.Message) -> None:
    await message.answer(
        "💬 <b>Chat with PDF</b>\n\n"
        "Ask me anything about your uploaded study material.\n\n"
        "Upload a PDF first via <b>📂 Upload PDF</b>, then come back here and "
        "type your question.\n\n"
        "<i>Example: 'Explain Article 356' or 'What is preamble?'</i>",
        parse_mode="HTML",
        reply_markup=back_to_dashboard_keyboard(),
    )


# ---------------------------------------------------------------------------
# 🎯 Weak Topics
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_triggers("weak")))
async def handle_weak_topics(message: types.Message) -> None:
    user = await _get_user_or_reply(message)
    if not user:
        return

    async with async_session_maker() as session:
        # Get all questions answered by this user
        result = await session.execute(
            select(Question.topic, Question.is_correct)
            .join(Quiz, Question.quiz_id == Quiz.id)
            .where(
                Quiz.user_id == user.id,
                Question.answered_option.isnot(None),
            )
        )
        rows = result.fetchall()

    if not rows:
        await message.answer(
            "🎯 <b>Weak Topics</b>\n\n"
            "No quiz data found yet.\n\n"
            "Complete a few quizzes and I'll identify your weak areas!",
            parse_mode="HTML",
            reply_markup=back_to_dashboard_keyboard(),
        )
        return

    # Compute per-topic accuracy
    topic_stats: dict[str, dict] = {}
    for topic, is_correct in rows:
        t = topic or "General"
        if t not in topic_stats:
            topic_stats[t] = {"correct": 0, "total": 0}
        topic_stats[t]["total"] += 1
        if is_correct:
            topic_stats[t]["correct"] += 1

    # Sort by accuracy ascending (weakest first), minimum 3 attempts
    sorted_topics = sorted(
        [(t, s) for t, s in topic_stats.items() if s["total"] >= 3],
        key=lambda x: x[1]["correct"] / x[1]["total"],
    )

    if not sorted_topics:
        await message.answer(
            "🎯 <b>Weak Topics</b>\n\n"
            "Attempt at least 3 questions per topic to see your weak areas.",
            parse_mode="HTML",
            reply_markup=back_to_dashboard_keyboard(),
        )
        return

    lines = []
    for t, s in sorted_topics[:10]:
        acc = round((s["correct"] / s["total"]) * 100)
        icon = "🔴" if acc < 40 else ("🟡" if acc < 70 else "🟢")
        lines.append(f"{icon} <b>{t}</b>: {s['correct']}/{s['total']} ({acc}%)")

    await message.answer(
        "🎯 <b>Weak Topics</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        + "\n".join(lines) +
        "\n\n<i>Focus on 🔴 topics first!</i>",
        parse_mode="HTML",
        reply_markup=back_to_dashboard_keyboard(),
    )


# ---------------------------------------------------------------------------
# 📊 Progress
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_triggers("progress")))
async def handle_progress(message: types.Message) -> None:
    user = await _get_user_or_reply(message)
    if not user:
        return

    async with async_session_maker() as session:
        result = await session.execute(
            select(
                func.count(Quiz.id).label("total_quizzes"),
                func.sum(Quiz.correct_count).label("total_correct"),
                func.sum(Quiz.wrong_count).label("total_wrong"),
                func.sum(Quiz.total_questions).label("total_questions"),
            ).where(Quiz.user_id == user.id)
        )
        row = result.one_or_none()

    total_quizzes = (row.total_quizzes or 0) if row else 0
    total_correct = (row.total_correct or 0) if row else 0
    total_wrong = (row.total_wrong or 0) if row else 0
    total_questions = (row.total_questions or 0) if row else 0

    if total_quizzes == 0:
        await message.answer(
            "📊 <b>Your Progress</b>\n\n"
            "No quizzes completed yet.\n\n"
            "Tap <b>📚 Practice MCQ</b> to start your first quiz!",
            parse_mode="HTML",
            reply_markup=back_to_dashboard_keyboard(),
        )
        return

    accuracy = round((total_correct / total_questions) * 100) if total_questions > 0 else 0
    grade = (
        "🌟 Excellent!" if accuracy >= 80
        else "👍 Good job!" if accuracy >= 60
        else "💪 Keep going!" if accuracy >= 40
        else "📖 Focus on weak areas!"
    )

    await message.answer(
        f"📊 <b>Your Progress</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{grade}\n\n"
        f"🎯 Quizzes taken: <b>{total_quizzes}</b>\n"
        f"✅ Correct: <b>{total_correct}</b>\n"
        f"❌ Wrong: <b>{total_wrong}</b>\n"
        f"📈 Accuracy: <b>{accuracy}%</b>\n"
        f"📋 Total attempted: <b>{total_questions}</b>",
        parse_mode="HTML",
        reply_markup=back_to_dashboard_keyboard(),
    )


# ---------------------------------------------------------------------------
# 📅 Daily Quiz
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_triggers("daily")))
async def handle_daily_quiz(message: types.Message, state: FSMContext) -> None:
    user = await _get_user_or_reply(message)
    if not user:
        return

    async with async_session_maker() as session:
        exam_repo = ExamRepository(session)
        exam = await exam_repo.get_by_id(user.current_exam_id) if user.current_exam_id else None
        exam_name = exam.name if exam else "General"

    # Pre-fill quiz state for a 10-question daily quiz
    await state.update_data(
        user_db_id=user.id,
        exam_id=user.current_exam_id,
        exam_name=exam_name,
        difficulty="Mixed",
        selected_topic="Entire Syllabus",
        topic_names=[],
    )

    from app.keyboards.quiz import count_keyboard
    from app.states.quiz import QuizStates

    await message.answer(
        f"📅 <b>Daily Quiz</b>  —  {exam_name}\n\n"
        "Stay consistent! A daily quiz keeps your preparation sharp.\n\n"
        "Select number of questions for today's quiz:",
        parse_mode="HTML",
        reply_markup=count_keyboard(),
    )
    await state.set_state(QuizStates.choosing_count)


# ---------------------------------------------------------------------------
# ⭐ Bookmarks
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_triggers("bookmarks")))
async def handle_bookmarks(message: types.Message) -> None:
    user = await _get_user_or_reply(message)
    if not user:
        return

    async with async_session_maker() as session:
        from database.models import Bookmark
        result = await session.execute(
            select(Question)
            .join(Bookmark, Bookmark.question_id == Question.id)
            .where(Bookmark.user_id == user.id)
            .order_by(Bookmark.created_at.desc())
            .limit(10)
        )
        questions = list(result.scalars().all())

    if not questions:
        await message.answer(
            "⭐ <b>Bookmarks</b>\n\n"
            "No bookmarks yet.\n\n"
            "After answering a question, tap ⭐ to bookmark it for later review.",
            parse_mode="HTML",
            reply_markup=back_to_dashboard_keyboard(),
        )
        return

    lines = []
    for i, q in enumerate(questions, 1):
        preview = q.question_text[:60] + "…" if len(q.question_text) > 60 else q.question_text
        lines.append(f"<b>{i}.</b> {preview}\n   ✅ <i>{q.correct_option}</i>")

    await message.answer(
        "⭐ <b>Your Bookmarks</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        + "\n\n".join(lines),
        parse_mode="HTML",
        reply_markup=back_to_dashboard_keyboard(),
    )


# ---------------------------------------------------------------------------
# 🧠 AI Mentor
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_triggers("mentor")))
async def handle_mentor(message: types.Message) -> None:
    user = await _get_user_or_reply(message)
    if not user:
        return

    async with async_session_maker() as session:
        exam_repo = ExamRepository(session)
        exam = await exam_repo.get_by_id(user.current_exam_id) if user.current_exam_id else None
        exam_name = exam.name if exam else "your exam"

    await message.answer(
        f"🧠 <b>AI Mentor</b>  —  {exam_name}\n\n"
        "Your personal AI study coach!\n\n"
        "I can help you with:\n"
        "  • 📖 Concept explanations\n"
        "  • 📅 Study plans\n"
        "  • 🎯 Weak-topic focus\n"
        "  • 💡 Memory tricks & mnemonics\n\n"
        "<b>Just type your question below!</b>\n\n"
        "<i>Coming soon: Full AI mentor mode with study plan generation</i>",
        parse_mode="HTML",
        reply_markup=back_to_dashboard_keyboard(),
    )


# ---------------------------------------------------------------------------
# ⚙️ Settings
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_triggers("settings")))
async def handle_settings(message: types.Message, state: FSMContext) -> None:
    user = await _get_user_or_reply(message)
    if not user:
        return

    async with async_session_maker() as session:
        exam_name = "Not set"
        if user.current_exam_id:
            exam_repo = ExamRepository(session)
            exam = await exam_repo.get_by_id(user.current_exam_id)
            exam_name = exam.name if exam else "Unknown"

    lang_label = "English 🇬🇧" if user.language == "en" else "हिंदी 🇮🇳"

    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Change Exam / Language", callback_data="settings:restart")],
            [InlineKeyboardButton(text="🏠 Back to Dashboard", callback_data="nav:dashboard")],
        ]
    )

    await message.answer(
        f"⚙️ <b>Settings</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        f"👤 Name: <b>{user.name or 'Unknown'}</b>\n"
        f"📋 Exam: <b>{exam_name}</b>\n"
        f"🌐 Language: <b>{lang_label}</b>\n\n"
        "To change your exam or language, tap the button below.\n"
        "<i>(This will restart the setup wizard)</i>",
        parse_mode="HTML",
        reply_markup=kb,
    )


@router.callback_query(F.data == "settings:restart")
async def handle_settings_restart(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Restart the onboarding wizard from Settings."""
    # NOTE: Do NOT delete message before answering — the callback must be answered first
    await state.clear()

    from app.states.onboarding import OnboardingStates
    from app.keyboards.onboarding import language_keyboard

    first_name = callback.from_user.first_name or "there"
    # Edit the message instead of deleting+sending to avoid crashes
    await callback.message.edit_text(
        f"🔄 <b>Restarting setup, {first_name}!</b>\n\nSelect your preferred language:",
        parse_mode="HTML",
        reply_markup=language_keyboard(),
    )
    await state.set_state(OnboardingStates.choosing_language)
    await callback.answer()


# ---------------------------------------------------------------------------
# ❓ Help
# ---------------------------------------------------------------------------

@router.message(F.text.in_(_triggers("help")))
async def handle_help(message: types.Message) -> None:
    await message.answer(
        "❓ <b>Help & Commands</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "<b>Menu Buttons:</b>\n"
        "📚 <b>Practice MCQ</b> — Start a quiz on any topic\n"
        "📝 <b>Mock Test</b> — Full-length mixed quiz\n"
        "📂 <b>Upload PDF</b> — Add study material\n"
        "💬 <b>Chat with PDF</b> — Ask questions about your PDFs\n"
        "🎯 <b>Weak Topics</b> — See your weakest areas\n"
        "📊 <b>Progress</b> — View your quiz history\n"
        "📅 <b>Daily Quiz</b> — Today's practice set\n"
        "⭐ <b>Bookmarks</b> — Saved questions\n"
        "🧠 <b>AI Mentor</b> — Your personal study coach\n"
        "⚙️ <b>Settings</b> — Change exam or language\n\n"
        "<b>Commands:</b>\n"
        "/start — Restart onboarding\n"
        "/menu — Show the main menu\n"
        "/cancel — Cancel current action\n"
        "/help — Show this message",
        parse_mode="HTML",
        reply_markup=back_to_dashboard_keyboard(),
    )


@router.message(Command("help"))
async def cmd_help(message: types.Message) -> None:
    """Alias — /help command."""
    await handle_help(message)


# ---------------------------------------------------------------------------
# Fallback — MUST be the very last handler registered
# ---------------------------------------------------------------------------

@router.message(F.text)
async def fallback_handler(message: types.Message, state: FSMContext) -> None:
    current_state = await state.get_state()
    logger.warning(
        "Unhandled message from user %s — text='%s' state=%s",
        message.from_user.id, message.text, current_state,
    )
    if current_state:
        await message.reply(
            "⚠️ Please use the <b>buttons</b> shown above.\n\nSend /cancel to abort.",
            parse_mode="HTML",
        )
    else:
        await message.reply(
            "Use the <b>menu buttons</b> below to navigate.\n\n"
            "Send /menu to show the dashboard or /start to set up your account.",
            parse_mode="HTML",
        )
