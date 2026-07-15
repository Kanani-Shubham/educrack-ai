"""
app/keyboards/onboarding.py

Keyboard builders for onboarding and the main dashboard.
"""
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
)
from database.models import Exam


def language_keyboard() -> InlineKeyboardMarkup:
    """Inline keyboard for language selection."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en"),
                InlineKeyboardButton(text="🇮🇳 हिंदी", callback_data="lang:hi"),
            ],
        ]
    )


def exam_keyboard(exams: list, page: int = 0, page_size: int = 5) -> InlineKeyboardMarkup:
    """Paginated inline keyboard listing available exams."""
    start = page * page_size
    end = start + page_size
    current_page_exams = exams[start:end]
    total_pages = (len(exams) + page_size - 1) // page_size

    rows: list[list[InlineKeyboardButton]] = []

    for exam in current_page_exams:
        rows.append([
            InlineKeyboardButton(
                text=exam.name,
                callback_data=f"exam:{exam.id}",
            )
        ])

    nav_row: list[InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️ Prev", callback_data=f"exam_page:{page - 1}"))
    if end < len(exams):
        nav_row.append(InlineKeyboardButton(text="Next ➡️", callback_data=f"exam_page:{page + 1}"))
    if nav_row:
        rows.append(nav_row)

    if total_pages > 1:
        rows.append([
            InlineKeyboardButton(
                text=f"Page {page + 1}/{total_pages}",
                callback_data="noop",
            )
        ])

    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------------------------------------------------------------------------
# Dashboard — 11-button main menu
# ---------------------------------------------------------------------------

# Button labels — the SINGLE source of truth.
# Handlers compare against these exact strings.
DASHBOARD_LABELS = {
    "en": {
        "practice":  "📚 Practice MCQ",
        "mock":      "📝 Mock Test",
        "upload":    "📂 Upload PDF",
        "chat_pdf":  "💬 Chat with PDF",
        "weak":      "🎯 Weak Topics",
        "progress":  "📊 Progress",
        "daily":     "📅 Daily Quiz",
        "bookmarks": "⭐ Bookmarks",
        "mentor":    "🧠 AI Mentor",
        "settings":  "⚙️ Settings",
        "help":      "❓ Help",
    },
    "hi": {
        "practice":  "📚 अभ्यास MCQ",
        "mock":      "📝 मॉक टेस्ट",
        "upload":    "📂 PDF अपलोड",
        "chat_pdf":  "💬 PDF से चैट",
        "weak":      "🎯 कमजोर विषय",
        "progress":  "📊 प्रगति",
        "daily":     "📅 दैनिक क्विज़",
        "bookmarks": "⭐ बुकमार्क",
        "mentor":    "🧠 AI मेंटर",
        "settings":  "⚙️ सेटिंग्स",
        "help":      "❓ सहायता",
    },
}


def dashboard_keyboard(language: str = "en") -> ReplyKeyboardMarkup:
    """
    Persistent reply keyboard with 11 dashboard buttons.
    Layout: 2 | 2 | 2 | 2 | 2 | 1
    """
    lang = language if language in DASHBOARD_LABELS else "en"
    l = DASHBOARD_LABELS[lang]

    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=l["practice"]),  KeyboardButton(text=l["mock"])],
            [KeyboardButton(text=l["upload"]),     KeyboardButton(text=l["chat_pdf"])],
            [KeyboardButton(text=l["weak"]),       KeyboardButton(text=l["progress"])],
            [KeyboardButton(text=l["daily"]),      KeyboardButton(text=l["bookmarks"])],
            [KeyboardButton(text=l["mentor"]),     KeyboardButton(text=l["settings"])],
            [KeyboardButton(text=l["help"])],
        ],
        resize_keyboard=True,
        is_persistent=True,          # Correct field name (not `persistent`)
        input_field_placeholder="Choose an option or type a command…",
    )


def back_to_dashboard_keyboard() -> InlineKeyboardMarkup:
    """Single 'Back to Dashboard' inline button shown at the bottom of sub-screens."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="🏠 Back to Dashboard", callback_data="nav:dashboard"),
        ]]
    )
