"""
app/middlewares/logging_middleware.py

Logs every incoming update: message text / callback data / current FSM state.
Attached as an outer middleware so it wraps ALL handlers.
"""
import logging
import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.fsm.context import FSMContext
from aiogram.types import TelegramObject, Message, CallbackQuery

logger = logging.getLogger("middleware.logging")


class LoggingMiddleware(BaseMiddleware):
    """Logs every update before and after handler execution."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        start = time.perf_counter()

        # Describe the event
        if isinstance(event, Message):
            user_id = event.from_user.id if event.from_user else "?"
            text = event.text or f"[{event.content_type}]"
            event_desc = f"MSG user={user_id} text={text!r}"
        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id if event.from_user else "?"
            event_desc = f"CBQ user={user_id} data={event.data!r}"
        else:
            event_desc = f"UPDATE type={type(event).__name__}"

        # Log FSM state
        state: FSMContext | None = data.get("state")
        fsm_state = "none"
        if state:
            try:
                fsm_state = str(await state.get_state())
            except Exception:
                pass

        logger.info("▶ %s  fsm=%s", event_desc, fsm_state)

        try:
            result = await handler(event, data)
            elapsed = (time.perf_counter() - start) * 1000
            logger.info("✓ %s  done in %.1fms", event_desc, elapsed)
            return result
        except Exception as exc:
            elapsed = (time.perf_counter() - start) * 1000
            logger.error("✗ %s  FAILED in %.1fms: %s", event_desc, elapsed, exc, exc_info=True)
            raise
