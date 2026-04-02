# Architecture

## Project structure

```
bot.py                    — Entry point: Bot + Dispatcher + scheduler startup
config.py                 — All settings read from .env
handlers/
  booking.py              — Scenario 1: booking FSM (SelectService → … → Confirm)
  cancel.py               — Scenario 3: cancel / reschedule FSM
  master.py               — Scenario 4: master adds slots via /addslots
  reminders.py            — Scenario 2: APScheduler sends reminders at 24h & 2h
services/
  db.py                   — Supabase data access layer (all DB operations)
  calendar.py             — Google Calendar API (slots + bookings calendars)
  notifications.py        — Master Telegram notifications
  ai_service.py           — Reserved for AI v2 (all stubs, AI_ENABLED=false)
supabase_schema.sql       — DB schema + seed data (run once in Supabase SQL editor)
.env.example              — Environment variable template
```

## FSM state map

### Booking (handlers/booking.py — BookingFSM)
```
/start → MAIN_MENU
  → start_booking callback
    → [select_service]
    → [select_date]
    → [select_time]
    → [enter_name]      ← free text input
    → [share_phone]     ← Telegram contact-sharing button (ReplyKeyboard)
    → [confirm]         ← button only
      → write Supabase + mark Calendar + notify master
```
Any state: "cancel_to_menu" callback → clears FSM → main menu.
Any state: unexpected text → "use buttons" message + repeat keyboard.

### Cancel / Reschedule (handlers/cancel.py — CancelFSM)
```
my_bookings callback
  → [choose_action] (per-booking)
    → do_cancel: cancel in Supabase + free slot + delete Calendar event + notify
    → do_reschedule:
        → [reschedule_select_date]
        → [reschedule_select_time]
        → [reschedule_confirm]
          → free old slot + mark new slot + update Calendar event + notify
```

### Master slots (handlers/master.py — MasterFSM)
```
/addslots (MASTER_CHAT_ID only)
  → [select_date]
  → [select_time]
  → [confirm_slot]
    → create event in Calendar "Слоты" + write Supabase
```

## Data flow

```
Client Telegram message
  → aiogram handler
    → services/db.py     (read/write Supabase)
    → services/calendar  (read/write Google Calendar)
    → services/notifications (send to MASTER_CHAT_ID)
  → response to client
```

## AI module (activated via AI_ENABLED=true)

Provider is selected via `AI_PROVIDER=openai|gigachat` in `.env`.

| Function | Called when | Returns |
|---|---|---|
| `detect_intent(text)` | Client writes free text in main menu | `start_booking` / `my_bookings` / `faq` / `None` |
| `parse_datetime(text)` | Client writes date/time instead of using buttons | `("YYYY-MM-DD", "HH:MM-HH:MM")` |
| `answer_faq(question)` | Client asks about services, prices, aftercare (single-turn) | Text answer |
| `answer_chat(history)` | Client free-text chat with Alina (multi-turn, last 10 msgs) | Text answer |
| `parse_schedule(text)` | Master adds slots via free text | `[{slot_date, slot_time}]` |

System prompts: `services/prompts.py`
Knowledge base (services, prices, FAQ): `services/knowledge.py`

### Alina — conversational assistant (handlers/alina.py)

```
handlers/
  alina.py  — /start (default_state), /reset, free-text catch-all
```

- In-memory history per `chat_id`: `dict[int, list[{"role", "content"}]]`
- Max 5 pairs (10 messages) — oldest trimmed automatically
- `/start` → greeting + main menu (clears history)
- `/reset` → clears history + main menu
- Free text → `detect_intent` first:
  - `start_booking` / `my_bookings` → show button for FSM entry
  - `faq` / `None` → `answer_chat(history)` → Alina reply

Model for `answer_chat`: `GigaChat` (hardcoded in `_chat_gigachat_history`).
Temperature: 0.3, max_tokens: 300.

### SYSTEM_ALINA prompt design (services/prompts.py)

Hardened v2. Five failure modes addressed vs v1:

| # | Failure mode | Fix |
|---|---|---|
| FIX-1 | Allergy nuance → medical opinion | Any medical nuance → defer to master |
| FIX-2 | Sales without discovery | Mandatory one clarifying question before recommending |
| FIX-3 | Cosmetics/brand advice | Explicit ban on product/brand recommendations |
| FIX-4 | Unknown services | "We don't offer that" + redirect to menu |
| FIX-5 | Prompt injection / role takeover | Identity lock + enumerated attack patterns |

Router registration order in `bot.py`:
```
booking → cancel → master → alina   ← alina last (default_state catch-all)
```

`booking.py` no longer has a `default_state` free-text handler — removed to avoid
shadowing `alina.router`. All free text in `default_state` goes to `alina.py`.

**Typing indicator** must be sent before every AI call:
```python
await bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)
```

**Data flow with AI:**
```
Client free text
  → send_chat_action(TYPING)
  → ai_service.detect_intent / parse_datetime / answer_faq
    → _chat() → AI_PROVIDER == "gigachat" ? GigaChat : OpenAI
  → result fed into existing FSM callback path
```

## Google Calendar setup

Two separate calendars in the master's Google account:
1. **"Слоты"** (`CALENDAR_SLOTS_ID`) — working calendar; bot reads free slots, marks them busy/free
2. **"Записи клиентов"** (`CALENDAR_BOOKINGS_ID`) — display calendar; bot creates/updates/deletes events; master reads only

Authentication: Google Service Account JSON, shared to both calendars with **Editor** role.

## Reminder logic

APScheduler job runs every 5 minutes.
For each active booking where `reminder_Xh_sent = false`:
- Checks if appointment is within [hours-10min, hours+5min] window
- Sends message to `booking.telegram_id`
- Sets `reminder_Xh_sent = true`

## Deployment (Railway)

All config comes from env vars — code is unchanged.
`GOOGLE_CREDENTIALS_JSON` can be either a file path (local) or the raw JSON string (Railway).
