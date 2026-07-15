# EduCrack AI - Task Tracker

Current Active Phase: **Phase 4 Complete — All dashboard buttons working**

---

## Phase Checklist

### [x] Phase 1 — Skeleton (Completed)
- [x] Folder structure, models, session, config, main.py, Docker

### [x] Phase 2 — Onboarding Flow (Completed)
- [x] /start → language → exam → save user → dashboard
- [x] FSM states, paginated keyboards, DB repositories

### [x] Phase 3 — PDF Ingestion (Completed)
- [x] `rag/pdf_parser.py` — PyMuPDF → pdfplumber → OCR fallback
- [x] `rag/chunker.py` — semantic boundary-aware chunker
- [x] `rag/embeddings.py` — BAAI/bge-small-en-v1.5 lazy singleton
- [x] `rag/vector_store.py` — ChromaDB per-user namespace
- [x] `ai/mcq_service.py` — sole LLM gateway
- [x] `database/repositories/document_repository.py`
- [x] `app/handlers/upload.py` — background ingestion pipeline

### [x] Phase 4 — MCQ Practice Quiz (Completed)
- [x] `database/repositories/quiz_repository.py`
- [x] `app/states/quiz.py` — FSM states
- [x] `app/keyboards/quiz.py` — all quiz keyboards
- [x] `app/handlers/quiz.py` — full FSM: difficulty→topic→count→quiz→results
- [x] Per-question persist before display (dedup + progress tracking)
- [x] Per-topic breakdown in results

### [x] Dashboard — All Buttons Working (Completed)
- [x] `app/handlers/dashboard.py`
  - [x] 📋 Mock Test → 20-Q Mixed quiz shortcut
  - [x] 📊 Progress → live stats from DB
  - [x] ⚙️ Settings → show current config + re-onboard button
  - [x] /cancel → escape any FSM state
  - [x] Fallback handler → always responds to unknown text
- [x] config.py — load_dotenv() fix so groq_client.py sees env vars

---

## Future Phases

### [ ] Phase 5 — Explanation / Doubt Engine
- "Explain" button on answered questions
- build_prompt("explanation", ...) via mcq_service.py

### [ ] Phase 6 — Adaptive learning & Progress
- Per-topic accuracy tracking, weak-topic biasing for next quiz
- build_prompt("adaptive_weak_topic", ...)

### [ ] Phase 7 — Daily quiz + Mentor study plan
- APScheduler daily quiz, /studyplan command
- build_prompt("mentor_study_plan", ...)

### [ ] Phase 8 — Bookmarks, leaderboard, rate-limit middleware
