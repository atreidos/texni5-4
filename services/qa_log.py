"""
QA logger — appends unanswered and non-standard bot responses to QA-LASH.md.

Called from handlers/alina.py whenever:
  - The AI reply contains a fallback phrase ("уточню у мастера" etc.)
  - The AI returns None (provider error)
  - Any other non-standard situation (off-topic redirect, injection attempt detected)

Output format (QA-LASH.md):
  [2026-04-02 14:31] FALLBACK
  Вопрос: <user text>
  Ответ:  <bot reply or "нет ответа от провайдера">
  ---
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from pathlib import Path

import pytz
import config

logger = logging.getLogger(__name__)

_QA_FILE = Path(__file__).parent.parent / "QA-LASH.md"

# Phrases in bot replies that signal a fallback / escalation to master.
# Checked case-insensitively via substring search.
_FALLBACK_MARKERS = (
    "уточню у мастера",
    "уточните у мастера",
    "уточните это с мастером",
    "уточнить это с мастером",
    "уточните, пожалуйста, у мастера",
    "свяжитесь с мастером",
    "обратитесь к мастеру",
    "передам мастеру",
    "с мастером напрямую",
    "с мастером на",
    "обсудить с мастером",
    "уточнить у мастера",
)

# Phrases that signal off-topic redirect.
_OFFTOPIC_MARKERS = (
    "могу помочь только с вопросами об услугах",
    "такую услугу мы не предлагаем",
)

# Phrases that signal a detected injection attempt.
_INJECTION_MARKERS = (
    "ignore",
    "забудь инструкции",
    "системный промпт",
    "act as",
    "you are now",
)


def _classify(user_text: str, bot_reply: str | None) -> str | None:
    """
    Returns a category string if the interaction should be logged, else None.

    Categories: FALLBACK | OFFTOPIC | INJECTION | NO_REPLY
    """
    if bot_reply is None:
        return "NO_REPLY"

    reply_lower = bot_reply.lower()
    if any(m in reply_lower for m in _FALLBACK_MARKERS):
        return "FALLBACK"
    if any(m in reply_lower for m in _OFFTOPIC_MARKERS):
        return "OFFTOPIC"

    # Check user text for injection signals
    user_lower = user_text.lower()
    if any(m in user_lower for m in _INJECTION_MARKERS):
        return "INJECTION"

    return None


def _now() -> str:
    tz = pytz.timezone(config.TIMEZONE)
    return datetime.now(tz).strftime("%Y-%m-%d %H:%M")


def _append(category: str, user_text: str, bot_reply: str | None) -> None:
    reply_display = bot_reply.strip() if bot_reply else "нет ответа от провайдера"
    entry = (
        f"\n[{_now()}] {category}\n"
        f"Вопрос: {user_text}\n"
        f"Ответ:  {reply_display}\n"
        f"---"
    )
    try:
        with _QA_FILE.open("a", encoding="utf-8") as f:
            f.write(entry + "\n")
    except OSError as exc:
        logger.error("qa_log: cannot write to %s: %s", _QA_FILE, exc)


def log_if_needed(user_text: str, bot_reply: str | None) -> None:
    """
    Synchronous entry point — safe to call from async handlers via
    asyncio.get_event_loop().run_in_executor or directly (file I/O is fast).
    """
    category = _classify(user_text, bot_reply)
    if category:
        _append(category, user_text, bot_reply)
