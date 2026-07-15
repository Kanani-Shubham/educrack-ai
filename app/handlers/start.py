"""
app/handlers/start.py

Handles the full user onboarding wizard:
  /start → language select → exam select → save user → show dashboard
  /menu  → re-display the dashboard keyboard at any time

FSM states:
  OnboardingStates.choosing_language
  OnboardingStates.choosing_exam
"""
import logging
from aiogram import Router, F, types
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext

from app.keyboards.onboarding import (
    language_keyboard,
    exam_keyboard,
    dashboard_keyboard,
    DASHBOARD_LABELS,
)
from app.states.onboarding import OnboardingStates
from database.repositories.user_repository import UserRepository, ExamRepository
from database.session import async_session_maker

logger = logging.getLogger("handler.start")
router = Router()


# ---------------------------------------------------------------------------
# /start
# ---------------------------------------------------------------------------

@router.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext) -> None:
    """FSM State: * — clear state and begin language selection."""
    await state.clear()
    first_name = message.from_user.first_name or "there"
    await message.answer(
        f"👋 Welcome to <b>EduCrack AI</b>, {first_name}!\n\n"
        "Your AI-powered companion for Indian Government Exam prep.\n\n"
        "Please select your preferred language:",
        parse_mode="HTML",
        reply_markup=language_keyboard(),
    )
    await state.set_state(OnboardingStates.choosing_language)
    logger.info("User %s started onboarding.", message.from_user.id)


# ---------------------------------------------------------------------------
# /menu — re-display the dashboard at any time
# ---------------------------------------------------------------------------

@router.message(Command("menu"))
async def cmd_menu(message: types.Message, state: FSMContext) -> None:
    """Re-sends the dashboard keyboard. Works from any state."""
    await state.clear()
    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_telegram_id(message.from_user.id)

    if not user:
        await message.answer("Please send /start first to set up your account.")
        return

    lang = user.language or "en"
    kb = dashboard_keyboard(lang)
    logger.info("cmd_menu reply_markup type=%s", type(kb).__name__)
    logger.info("cmd_menu reply_markup=%s", kb.model_dump())
    await message.answer(
        "📋 <b>Main Menu</b>\n\nChoose what you'd like to do:",
        parse_mode="HTML",
        reply_markup=kb,
    )


# ---------------------------------------------------------------------------
# Language selection callback
# ---------------------------------------------------------------------------

@router.callback_query(OnboardingStates.choosing_language, F.data.startswith("lang:"))
async def handle_language_selection(callback: types.CallbackQuery, state: FSMContext) -> None:
    """FSM State: choosing_language."""
    language = callback.data.split(":")[1]
    await state.update_data(language=language)

    async with async_session_maker() as session:
        exam_repo = ExamRepository(session)
        exams = await exam_repo.get_all()

    lang_label = "English" if language == "en" else "हिंदी"
    prompt = (
        f"✅ Language set to <b>{lang_label}</b>.\n\nNow, which exam are you preparing for?"
        if language == "en"
        else f"✅ भाषा <b>{lang_label}</b> सेट हो गई।\n\nआप किस परीक्षा की तैयारी कर रहे हैं?"
    )

    await callback.message.edit_text(
        prompt,
        parse_mode="HTML",
        reply_markup=exam_keyboard(exams, page=0),
    )
    await state.update_data(exams=[{"id": e.id, "name": e.name} for e in exams])
    await state.set_state(OnboardingStates.choosing_exam)
    await callback.answer()
    logger.info("User %s selected language: %s", callback.from_user.id, language)


# ---------------------------------------------------------------------------
# Exam pagination
# ---------------------------------------------------------------------------

@router.callback_query(OnboardingStates.choosing_exam, F.data.startswith("exam_page:"))
async def handle_exam_page(callback: types.CallbackQuery, state: FSMContext) -> None:
    """FSM State: choosing_exam — paginate exam list."""
    page = int(callback.data.split(":")[1])
    data = await state.get_data()
    raw_exams = data.get("exams", [])

    class _ExamStub:
        def __init__(self, exam_id: int, name: str) -> None:
            self.id = exam_id
            self.name = name

    exams = [_ExamStub(e["id"], e["name"]) for e in raw_exams]
    await callback.message.edit_reply_markup(reply_markup=exam_keyboard(exams, page=page))
    await callback.answer()


# ---------------------------------------------------------------------------
# noop (page indicator buttons)
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "noop")
async def handle_noop(callback: types.CallbackQuery) -> None:
    await callback.answer()


# ---------------------------------------------------------------------------
# Dashboard navigation callback (Back to Dashboard)
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "nav:dashboard")
async def handle_nav_dashboard(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handles the 'Back to Dashboard' inline button on any sub-screen."""
    await state.clear()
    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_telegram_id(callback.from_user.id)

    lang = user.language if user else "en"
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    kb = dashboard_keyboard(lang)
    logger.info("handle_nav_dashboard reply_markup type=%s", type(kb).__name__)
    logger.info("handle_nav_dashboard reply_markup=%s", kb.model_dump())
    await callback.message.answer(
        "📋 <b>Main Menu</b>\n\nChoose what you'd like to do:",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await callback.answer()


# ---------------------------------------------------------------------------
# Exam selection — final onboarding step
# ---------------------------------------------------------------------------

@router.callback_query(OnboardingStates.choosing_exam, F.data.startswith("exam:"))
async def handle_exam_selection(callback: types.CallbackQuery, state: FSMContext) -> None:
    """FSM State: choosing_exam — saves user row, clears FSM, shows dashboard."""
    exam_id = int(callback.data.split(":")[1])
    fsm_data = await state.get_data()
    language = fsm_data.get("language", "en")
    tg_user = callback.from_user

    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        exam_repo = ExamRepository(session)

        user, created = await user_repo.get_or_create(
            telegram_id=tg_user.id,
            name=tg_user.full_name,
            username=tg_user.username,
        )
        await user_repo.update_language(user, language)
        await user_repo.update_exam(user, exam_id)

        exam = await exam_repo.get_by_id(exam_id)
        exam_name = exam.name if exam else "your exam"

    # CRITICAL: clear FSM state so no state traps the user post-onboarding
    await state.clear()

    greeting = (
        f"🎯 <b>You're all set!</b>\n\n"
        f"Exam: <b>{exam_name}</b>\n"
        f"Language: <b>{'English' if language == 'en' else 'Hindi'}</b>\n\n"
        "Use the menu below to start studying! 🚀"
    )

    await callback.message.edit_text(greeting, parse_mode="HTML")
    kb = dashboard_keyboard(language)
    logger.info("handle_exam_selection reply_markup type=%s", type(kb).__name__)
    logger.info("handle_exam_selection reply_markup=%s", kb.model_dump())
    await callback.message.answer(
        "📋 <b>Main Menu</b>\n\nChoose what you'd like to do:",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await callback.answer()
    logger.info(
        "User %s %s — exam_id=%s language=%s",
        tg_user.id, "created" if created else "updated", exam_id, language,
    )
