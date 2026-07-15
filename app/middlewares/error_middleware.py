"""
app/middlewares/error_middleware.py

Global error handler middleware.
No exception ever silently swallows — every crash:
  1. Logs the full traceback
  2. Sends a friendly message to the user
  3. Continues bot execution
"""
import logging
import traceback
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery

logger = logging.getLogger("middleware.error")

_FRIENDLY_MSG = (
    "❌ <b>Something went wrong.</b>\n\n"
    "An internal error occurred. Please try again.\n"
    "If this keeps happening, send /start to reset."
)


class ErrorMiddleware(BaseMiddleware):
    """Catches unhandled exceptions, logs them, and notifies the user."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except Exception as exc:
            tb = traceback.format_exc()
            logger.critical("UNHANDLED EXCEPTION:\n%s", tb)

            # Try to send a friendly message
            try:
                if isinstance(event, Message):
                    await event.answer(_FRIENDLY_MSG, parse_mode="HTML")
                elif isinstance(event, CallbackQuery):
                    await event.answer("Something went wrong. Please try again.", show_alert=True)
                    if event.message:
                        await event.message.answer(_FRIENDLY_MSG, parse_mode="HTML")
            except Exception as notify_err:
                logger.error("Failed to send error notification: %s", notify_err)

            # Do NOT re-raise — keeps the polling loop alive
