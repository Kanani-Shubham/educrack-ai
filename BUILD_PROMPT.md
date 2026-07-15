# Build Prompt — EduCrack AI (Government Exam Prep Telegram Bot)

Paste everything below into Antigravity as your project instruction.

---

## Role

You are a senior Python backend engineer building a production-grade Telegram
bot. Build incrementally, phase by phase, and after each phase stop and show
me what was created before moving to the next one. Do not skip ahead.

## Project summary

An AI-powered Telegram bot (Aiogram 3.x) that helps students preparing for
Indian government exams (UPSC, SSC CGL, Banking, Railway, Police, etc.). A
student uploads a syllabus/notes/previous-year-paper PDF, the bot builds a
knowledge base from it, then generates unlimited exam-specific MCQs, mock
tests, explanations, and a weak-topic-aware study plan using the Groq LLM
API.

## Environment (already configured — do not ask me for these, just read them from `.env`)

```
BOT_TOKEN=                # Telegram bot token from BotFather
GROQ_API_KEY_1=
GROQ_API_KEY_2=
GROQ_API_KEY_3=
DATABASE_URL=             # Postgres; fall back to sqlite:///dev.db if unset locally
```

Load all config through a single `config.py` using `pydantic-settings` (or
`python-dotenv` if you prefer something lighter) — never hardcode secrets,
never read `os.environ` directly outside of `config.py`.

## Tech stack (fixed — do not substitute)

- Python 3.12+
- Aiogram 3.x (bot framework, FSM for conversation states)
- Groq API for all LLM calls (no OpenAI/Anthropic fallback needed)
- PyMuPDF + pdfplumber for PDF text extraction; pytesseract as OCR fallback
  for scanned PDFs
- ChromaDB (local, persistent) for the vector store — do not reach for
  Qdrant/Pinecone unless I explicitly ask to scale later
- SQLAlchemy 2.0 (async) + PostgreSQL for relational data (SQLite is fine
  for local dev, but write models so switching is a one-line change)
- APScheduler for the daily quiz job, not Celery — keep infra simple for v1
- Docker + docker-compose for local run (bot + postgres + redis optional)

## Files that already exist — reuse them as-is, do not regenerate

- `ai/groq_client.py` — `GroqRotator` class: pools 3 Groq keys, auto-rotates
  on 429/5xx, returns parsed JSON. All LLM calls in this project MUST go
  through `GroqRotator.chat()`, never call `requests` to Groq directly
  anywhere else in the codebase.
- `ai/prompt_manager.py` — `build_prompt(phase, **kwargs)` returning
  `(system_prompt, user_prompt)` for 5 fixed phases: `syllabus_analysis`,
  `mcq_generation`, `explanation`, `adaptive_weak_topic`,
  `mentor_study_plan`. Every LLM call in the bot must use one of these 5
  phases — do not write new ad-hoc system prompts inline in handlers.

Drop both files into the project unchanged at `ai/groq_client.py` and
`ai/prompt_manager.py` and import from there.

## Project structure to create

```
gov-exam-ai-bot/
├── app/
│   ├── handlers/          # one file per feature: start, upload, quiz, mocktest, progress, settings
│   ├── keyboards/          # inline/reply keyboards, kept separate from handlers
│   ├── middlewares/        # e.g. throttling, user-registration-check
│   ├── states/             # FSM state groups
│   └── utils/
├── ai/
│   ├── groq_client.py       # already provided, reuse
│   ├── prompt_manager.py    # already provided, reuse
│   └── mcq_service.py       # wraps prompt_manager + groq_client into feature-level functions
├── rag/
│   ├── pdf_parser.py        # extract text (+ OCR fallback)
│   ├── chunker.py
│   ├── embeddings.py        # BAAI/bge-small-en-v1.5 via sentence-transformers
│   └── vector_store.py      # Chroma wrapper: add_document(), query(user_id, exam_id, query)
├── database/
│   ├── models.py            # SQLAlchemy models (see schema below)
│   ├── session.py
│   └── repositories/        # one repo per model, no raw queries in handlers
├── services/
│   ├── scheduler.py         # daily quiz job
│   └── quiz_engine.py       # scoring, adaptive selection, mock test timer logic
├── config.py
├── main.py
├── requirements.txt
├── .env.example
├── Dockerfile
└── docker-compose.yml
```

## Database schema (implement exactly these tables first, extend later if needed)

- `users`: id, telegram_id (unique), name, username, language, current_exam_id, joined_at, premium(bool), streak, total_score
- `exams`: id, name, description
- `syllabus_documents`: id, user_id, exam_id, file_name, storage_path, document_type (syllabus/notes/pyq/textbook), embedding_status (pending/processing/done/failed), uploaded_at
- `topics`: id, exam_id, source_document_id, topic, subtopic, weightage, difficulty_hint
- `quizzes`: id, user_id, exam_id, mode (practice/mock/daily), difficulty, total_questions, correct_count, wrong_count, duration_seconds, created_at
- `questions`: id, quiz_id, question_text, option_a, option_b, option_c, option_d, correct_option, explanation, topic, subtopic, difficulty, question_hash, answered_option (nullable), is_correct (nullable), time_taken_seconds (nullable)
- `bookmarks`: id, user_id, question_id, created_at

## Build order — implement in this exact sequence, one phase per turn

**Phase 1 — Skeleton**
`config.py`, `main.py`, Dockerfile, docker-compose.yml, `requirements.txt`,
DB models + Alembic (or SQLAlchemy `create_all` for v1) migrations. Bot
should start, connect to Telegram, and respond to `/start` with a plain
"Bot is alive" message. Nothing else yet.

**Phase 2 — Onboarding flow**
`/start` → language select → exam select (inline keyboard, exams seeded in
DB) → save user row → show dashboard reply keyboard (Practice MCQ, Mock
Test, Upload PDF, Progress, Settings). Use Aiogram FSM for this flow.

**Phase 3 — PDF ingestion**
Upload handler accepts PDF documents only, saves to disk, runs
`rag/pdf_parser.py` → `chunker.py` → call `ai/prompt_manager.build_prompt("syllabus_analysis", ...)` through `GroqRotator` → store the returned
topic map in `topics` table → embed chunks via `rag/embeddings.py` → store
in Chroma via `rag/vector_store.py`, namespaced by `user_id` + `exam_id`.
Update `embedding_status` at each stage so the bot can tell the student
"still processing" vs "ready."

**Phase 4 — MCQ generation & practice quiz**
`ai/mcq_service.py`: given exam/topic/difficulty/count, retrieve relevant
chunks from Chroma, call `build_prompt("mcq_generation", ...)`, store
returned questions in the `questions` table under a new `quizzes` row.
Handler flow: student picks difficulty → question type → topic (or
"entire syllabus") → count → bot sends questions one at a time with inline
A/B/C/D buttons → on answer, reveal correct/incorrect + explanation
immediately → after last question show score summary.

**Phase 5 — Mock test mode**
Same generation pipeline as Phase 4 but: fixed large question count, timer
(APScheduler job or in-memory deadline check), no immediate per-question
feedback, full report only at the end or on timeout.

**Phase 6 — Explanation / doubt engine**
"Explain" button on any past question, and a free-text doubt handler, both
routed through `build_prompt("explanation", ...)`.

**Phase 7 — Adaptive learning & progress**
After each quiz, call `build_prompt("adaptive_weak_topic", ...)` with the
student's recent question history, store the topic breakdown, and use it to
bias topic selection on the next practice quiz. `/progress` command renders
accuracy, weak topics, and study time from stored data (no LLM call needed
for this command, just aggregation queries).

**Phase 8 — Daily quiz + mentor study plan**
APScheduler job posts a 10-question daily quiz to opted-in users each
morning. A `/studyplan` command asks "days left until your exam?" and calls
`build_prompt("mentor_study_plan", ...)` with weak-topic data + syllabus
weightage.

**Phase 9 — Bookmarks, leaderboard, polish**
Bookmark a question, `/leaderboard` (weekly/monthly/global ranking by
score), rate-limit middleware, error handling/logging, `/help`.

## Non-negotiable engineering rules

1. No LLM call anywhere outside `ai/mcq_service.py` (or equivalent thin
   service wrappers) — handlers never call `GroqRotator` or
   `prompt_manager` directly.
2. Every Groq call must request JSON mode and be parsed with the existing
   `_safe_json` handling already inside `GroqRotator` — do not re-implement
   JSON extraction elsewhere.
3. No question is shown to a student without being persisted to the
   `questions` table first — this is what makes dedup (`question_hash`) and
   progress tracking possible.
4. Every handler function has a docstring stating which FSM state it
   expects to run in.
5. Wrap every Groq call site in try/except and show the student a friendly
   "still generating, hang tight" / "please retry" message on failure —
   never let a raw exception reach the user.
6. Keep secrets only in `.env`; commit `.env.example` with empty values.

## What to give me after each phase

A short summary of files created/changed, and how to manually test that
phase (exact commands + what to click in Telegram) before you move on.
