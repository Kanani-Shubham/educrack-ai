"""
app/keyboards/quiz.py

Keyboard builders for the practice quiz flow.
All keyboard construction is centralised here — handlers never build
InlineKeyboardMarkup objects inline.
"""
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def difficulty_keyboard() -> InlineKeyboardMarkup:
    """Four-button difficulty selector."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🟢 Easy", callback_data="diff:Easy"),
                InlineKeyboardButton(text="🟡 Medium", callback_data="diff:Medium"),
            ],
            [
                InlineKeyboardButton(text="🔴 Hard", callback_data="diff:Hard"),
                InlineKeyboardButton(text="🎲 Mixed", callback_data="diff:Mixed"),
            ],
        ]
    )


def topic_keyboard(
    topics: list[str],
    page: int = 0,
    page_size: int = 5,
) -> InlineKeyboardMarkup:
    """
    Paginated topic selector.
    Topics are referenced by index (stored in FSM) to avoid callback_data limits.
    "Entire Syllabus" always appears at the top.
    """
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="📚 Entire Syllabus", callback_data="qtopic:all")]
    ]

    start = page * page_size
    end = start + page_size
    page_topics = topics[start:end]
    total_pages = max(1, (len(topics) + page_size - 1) // page_size)

    for global_idx, topic in enumerate(page_topics, start=start):
        display = topic if len(topic) <= 38 else topic[:35] + "…"
        rows.append([
            InlineKeyboardButton(
                text=display,
                callback_data=f"qtopic:{global_idx}",
            )
        ])

    nav_row: list[InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️", callback_data=f"qtopic_page:{page - 1}"))
    if end < len(topics):
        nav_row.append(InlineKeyboardButton(text="➡️", callback_data=f"qtopic_page:{page + 1}"))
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


def count_keyboard() -> InlineKeyboardMarkup:
    """Question count selector: 5 / 10 / 15 / 20."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="5 Questions", callback_data="qcount:5"),
                InlineKeyboardButton(text="10 Questions", callback_data="qcount:10"),
            ],
            [
                InlineKeyboardButton(text="15 Questions", callback_data="qcount:15"),
                InlineKeyboardButton(text="20 Questions", callback_data="qcount:20"),
            ],
        ]
    )


def answer_keyboard(question_db_id: int) -> InlineKeyboardMarkup:
    """A / B / C / D answer buttons for a question identified by its DB ID."""
    qid = question_db_id
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🅐  A", callback_data=f"ans:{qid}:A"),
                InlineKeyboardButton(text="🅑  B", callback_data=f"ans:{qid}:B"),
            ],
            [
                InlineKeyboardButton(text="🅒  C", callback_data=f"ans:{qid}:C"),
                InlineKeyboardButton(text="🅓  D", callback_data=f"ans:{qid}:D"),
            ],
        ]
    )


def next_or_result_keyboard(is_last: bool) -> InlineKeyboardMarkup:
    """Shows 'Next Question' or 'See Results' depending on quiz position."""
    if is_last:
        return InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="📊 See Results", callback_data="quiz_result"),
            ]]
        )
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="▶️ Next Question", callback_data="quiz_next"),
        ]]
    )
