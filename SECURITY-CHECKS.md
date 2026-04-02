# Security checks log

## Check after initial implementation — 2026-03-30

| # | Check | Result |
|---|---|---|
| 1 | `.env` in `.gitignore`? | ✅ `.gitignore` created with `.env` entry |
| 2 | `.env.example` contains no real secrets | ✅ Only placeholder values |
| 3 | Master-only commands gated by `_is_master()` | ✅ handlers/master.py lines ~35,44,96 |
| 4 | DB writes only after user confirmation (Confirm button / /addslots) | ✅ booking.py step_confirm, master.py master_confirm_slot |
| 5 | Bot token not logged | ✅ Only `config.TELEGRAM_BOT_TOKEN` used in Bot() constructor |
| 6 | Client phone/name not logged | ✅ No PII in logging calls |
| 7 | Google credentials JSON handled via helper, not raw env | ✅ config.get_google_credentials_dict() |
| 8 | Supabase key type | ⚠️ Using anon key — consider RLS policies in production |

## Check after qa_log module — 2026-04-02

| # | Check | Result |
|---|---|---|
| 1 | QA-LASH.md содержит только текст вопросов, не PII (нет имён, телефонов, chat_id) | ✅ qa_log.py логирует только user_text и bot_reply, не идентификаторы |
| 2 | QA-LASH.md добавлен в .gitignore (может содержать сообщения клиентов) | ✅ Добавлено в .gitignore |
| 3 | Запись в файл синхронная, не блокирует event loop критично | ✅ Файловый I/O минимален (append строки), не критичная задержка |

## Check after Alina AI assistant — 2026-04-02

| # | Check | Result |
|---|---|---|
| 1 | SYSTEM_ALINA prompt contains no real tokens, keys or passwords | ✅ Only placeholder `{context}` injected at runtime |
| 2 | services/knowledge.py contains no PII or secrets | ✅ Only public-facing service/price/FAQ content |
| 3 | Conversation history stored in-memory, never persisted | ✅ `_history` dict in handlers/alina.py, no DB write |
| 4 | GIGACHAT_CREDENTIALS read from env, not hardcoded | ✅ config.GIGACHAT_CREDENTIALS |
| 5 | Prompt injection defence in SYSTEM_ALINA | ✅ FIX-5 identity lock + enumerated attack patterns |
| 6 | No medical/legal guarantees in prompt | ✅ Rule 7 explicit + FIX-1 defers medical nuance to master |
| 7 | answer_chat disabled when AI_ENABLED=false | ✅ `is_enabled()` guard at top of answer_chat() |

## Check .gitignore audit — 2026-03-31

| # | Check | Result |
|---|---|---|
| 1 | `.env` и все варианты `.env.*` в `.gitignore` | ✅ `.env`, `.env.local`, `.env.production`, `.env.staging` |
| 2 | Google Service Account JSON (`lash-*.json`) в `.gitignore` | ✅ явная запись + паттерны `credentials*.json`, `service_account*.json` |
| 3 | Лог-файлы (`*.log`) в `.gitignore` | ✅ добавлено |
| 4 | Playwright артефакты в `.gitignore` | ✅ `playwright-report/`, `test-results/`, `screenshots/` добавлено |
| 5 | Локальные БД (`*.sqlite`, `*.db`) в `.gitignore` | ✅ добавлено |
| 6 | `.env.example` содержит только плейсхолдеры | ✅ реальных значений нет |
| 7 | Реальные токены/ключи не попадают ни в один `.md` файл | ✅ проверено — в SECURITY-CHECKS.md, ANSWERS.md, QA.md реальных секретов нет |
