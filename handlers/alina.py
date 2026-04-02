"""
Alina — conversational AI assistant handler.

Activates when AI_ENABLED=true and AI_PROVIDER=gigachat (or openai).

Commands:
  /start  — greeting from Alina + main menu buttons
  /reset  — clear conversation history and start fresh

Free text in default state (outside FSM):
  → detect_intent → route to booking/my_bookings FSM
  → or answer via Alina chat with conversation history

History: MAX_HISTORY_PAIRS * 2 messages per chat_id, stored in memory.
"""
from __future__ import annotations

import logging
from collections import defaultdict

from aiogram import Router, F, Bot
from aiogram.enums import ChatAction
from aiogram.filters import Command, StateFilter
from aiogram.fsm.state import default_state
from aiogram.types import (
    Message,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

from services import ai_service, qa_log

router = Router()
logger = logging.getLogger(__name__)

# In-memory conversation history: {chat_id: [{"role": ..., "content": ...}, ...]}
_history: dict[int, list[dict]] = defaultdict(list)

_FALLBACK = "Что-то пошло не так, попробуйте чуть позже 🙏"

_GREETING = (
    "Привет! Я Алина, помогу с вопросами об услугах и записи 💅\n\n"
    "Могу рассказать о процедурах, ценах и уходе — или сразу помочь записаться."
)


def _main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💅 Записаться", callback_data="start_booking")],
        [InlineKeyboardButton(text="📋 Мои записи", callback_data="my_bookings")],
    ])


def _trim_history(chat_id: int) -> None:
    """Keep at most MAX_HISTORY_PAIRS * 2 messages (oldest dropped first)."""
    max_msgs = ai_service.MAX_HISTORY_PAIRS * 2
    hist = _history[chat_id]
    if len(hist) > max_msgs:
        _history[chat_id] = hist[-max_msgs:]


# ---------------------------------------------------------------------------
# /start — works from default state (booking.py handles it inside FSM states)
# ---------------------------------------------------------------------------

@router.message(Command("start"), StateFilter(default_state))
async def cmd_start(message: Message) -> None:
    _history[message.chat.id].clear()
    await message.answer(_GREETING, reply_markup=_main_menu_kb())


# ---------------------------------------------------------------------------
# /reset — clear history and acknowledge
# ---------------------------------------------------------------------------

@router.message(Command("reset"))
async def cmd_reset(message: Message) -> None:
    _history[message.chat.id].clear()
    await message.answer("История очищена. Начинаем заново 🌸", reply_markup=_main_menu_kb())


# ---------------------------------------------------------------------------
# Free text in default state — intent detection → FSM or Alina chat
# ---------------------------------------------------------------------------

@router.message(StateFilter(default_state), F.text)
async def handle_free_text(message: Message, bot: Bot) -> None:
    if not ai_service.is_enabled():
        await message.answer(_GREETING, reply_markup=_main_menu_kb())
        return

    chat_id = message.chat.id
    user_text = message.text.strip()

    # Guard: reject messages that are too long to process safely.
    # Long messages overflow the model context and cause role confusion / hallucinations.
    if len(user_text) > 1000:
        await message.answer(
            "Сообщение слишком длинное — постараюсь ответить на каждый вопрос по очереди 😊\n"
            "Напишите, пожалуйста, один вопрос — начнём с него."
        )
        return

    await bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)

    # 1. Try to route to a known FSM entry point
    intent = await ai_service.detect_intent(user_text)

    if intent == "start_booking":
        # Simulate clicking the "Записаться" button — let booking handler take over
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        await message.answer(
            "Отлично, давайте запишем вас! 💅",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💅 Записаться", callback_data="start_booking")],
            ]),
        )
        return

    if intent == "my_bookings":
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        await message.answer(
            "Сейчас покажу ваши записи 📋",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📋 Мои записи", callback_data="my_bookings")],
            ]),
        )
        return

    # 2. FAQ / general chat → Alina with history
    _history[chat_id].append({"role": "user", "content": user_text})
    _trim_history(chat_id)

    reply = await ai_service.answer_chat(_history[chat_id])

    if not reply:
        logger.warning("answer_chat returned None for chat_id=%s", chat_id)
        qa_log.log_if_needed(user_text, None)
        await message.answer(_FALLBACK)
        return

    _history[chat_id].append({"role": "assistant", "content": reply})
    _trim_history(chat_id)

    # Log fallback / off-topic / injection attempts to QA-LASH.md
    qa_log.log_if_needed(user_text, reply)

    await message.answer(reply)
