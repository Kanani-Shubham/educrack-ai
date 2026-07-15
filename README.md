<div align="center">

# 🚀 EduCrack AI

### AI-Powered Government Exam Preparation Platform

<img src="https://img.shields.io/badge/Python-3.12+-blue.svg">
<img src="https://img.shields.io/badge/Telegram-Aiogram%203.x-26A5E4">
<img src="https://img.shields.io/badge/AI-Groq-orange">
<img src="https://img.shields.io/badge/Database-PostgreSQL-blue">
<img src="https://img.shields.io/badge/RAG-ChromaDB-green">
<img src="https://img.shields.io/badge/License-MIT-green">

**Transform PDFs into Unlimited AI-Powered Government Exam Practice Questions**

</div>

---

# 📖 Overview

EduCrack AI is a next-generation AI-powered Telegram learning platform designed specifically for students preparing for Indian Government examinations.

Unlike traditional quiz applications with fixed question banks, EduCrack AI builds a personalized knowledge base from the student's own syllabus, notes, books, previous year papers, and PDFs.

Using Retrieval-Augmented Generation (RAG) and Groq-powered Large Language Models, EduCrack AI generates unlimited exam-specific MCQs, mock tests, explanations, adaptive learning plans, and personalized study recommendations.

---

# ✨ Features

## 📄 AI PDF Intelligence

- Upload syllabus PDFs
- Upload handwritten notes
- Upload textbooks
- Upload previous year papers
- OCR support for scanned PDFs
- Automatic topic extraction
- Automatic syllabus analysis
- Vector embeddings
- Semantic search

---

## 🤖 AI Question Generator

Generate unlimited

- MCQs
- PYQ-style questions
- Assertion & Reason
- Match the Following
- True / False
- Subjective Questions

Difficulty Modes

- 🟢 Easy
- 🟡 Medium
- 🔴 Hard
- 🎯 Mixed

---

## 📝 Mock Tests

- Timed Exams
- Topic-wise Tests
- Chapter-wise Tests
- Full-Length Tests
- Daily Practice
- Random Practice

---

## 📊 Analytics

Track

- Accuracy
- Weak Topics
- Strong Topics
- Study Time
- Streak
- Progress
- Leaderboard
- Daily Performance

---

## 🧠 AI Mentor

Get

- Personalized Study Plans
- Revision Strategy
- Weak Topic Analysis
- Motivation
- Exam Readiness
- Daily Targets

---

## 📚 PDF Chat

Chat with uploaded documents.

Example

> Explain Article 21 from my syllabus.

> Generate 20 questions from Chapter 5.

> Summarize this document.

---

## 🔥 Smart Features

- Adaptive Learning
- AI Explanations
- Smart Revision
- Bookmark Questions
- Daily Quiz
- Progress Tracking
- Performance Analytics
- Leaderboards

---

# 🏗️ Architecture

```text
                    Telegram

                        │

                 Telegram Bot API

                        │

                  Aiogram 3.x

                        │

      ┌─────────────────────────────────────┐
      │             FastAPI                 │
      └─────────────────────────────────────┘

         │           │             │

      Groq AI     RAG Engine    PostgreSQL

         │           │             │

      Prompt      ChromaDB      User Data

      Manager     Embeddings
```

---

# 🛠 Tech Stack

| Category | Technology |
|----------|------------|
| Language | Python 3.12+ |
| Telegram | Aiogram 3.x |
| AI | Groq API |
| Backend | FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2.0 |
| PDF Parser | PyMuPDF |
| OCR | Tesseract |
| Vector Database | ChromaDB |
| Embeddings | BAAI BGE |
| Scheduler | APScheduler |
| Docker | Docker |
| Testing | Pytest |

---

# 📂 Project Structure

```text
EduCrack-AI/

├── app/
│   ├── handlers/
│   ├── keyboards/
│   ├── middlewares/
│   ├── states/
│   └── utils/
│
├── ai/
│   ├── groq_client.py
│   ├── prompt_manager.py
│   └── mcq_service.py
│
├── rag/
│   ├── pdf_parser.py
│   ├── chunker.py
│   ├── embeddings.py
│   └── vector_store.py
│
├── database/
│
├── services/
│
├── uploads/
│
├── chroma_db/
│
├── tests/
│
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── main.py
```

---

# 🚀 Getting Started

## Clone Repository

```bash
git clone https://github.com/Kanani-Shubham/educrack-ai.git

cd educrack-ai
```

---

## Install Dependencies

```bash
pip install -r requirements.txt
```

---

## Configure Environment

Create

```
.env
```

Example

```env
BOT_TOKEN=

GROQ_API_KEY_1=

GROQ_API_KEY_2=

GROQ_API_KEY_3=

DATABASE_URL=
```

---

## Start Bot

```bash
python main.py
```

---

# 📱 Bot Flow

```text
/start

↓

Select Language

↓

Select Exam

↓

Upload PDF

↓

AI Analysis

↓

Knowledge Base

↓

Generate Questions

↓

Practice

↓

Results

↓

Weak Topics

↓

Study Plan
```

---

# 📈 Roadmap

## Phase 1

- [x] Telegram Bot
- [x] Onboarding
- [x] Dashboard
- [x] Quiz Engine

## Phase 2

- [ ] PDF Upload
- [ ] ChromaDB Integration
- [ ] AI Question Generator

## Phase 3

- [ ] Adaptive Learning
- [ ] Daily Quiz
- [ ] Study Planner

## Phase 4

- [ ] Leaderboards
- [ ] Admin Dashboard
- [ ] Mobile App

---

# 🤝 Contributing

Contributions are welcome!

1. Fork the repository

2. Create a new branch

```bash
git checkout -b feature/new-feature
```

3. Commit changes

```bash
git commit -m "Add new feature"
```

4. Push

```bash
git push origin feature/new-feature
```

5. Open a Pull Request

---

# 📜 License

This project is licensed under the MIT License.

---

# 👨‍💻 Author

### Shubham Kanani

🎓 B.Tech Information Technology

💡 AI | Full Stack | RAG | LLM | Python

GitHub

https://github.com/Kanani-Shubham

LinkedIn

https://www.linkedin.com/in/shubham-kanani-5694802b3

---

<div align="center">

### ⭐ Star this repository if you found it useful!

**Made with ❤️ for Government Exam Aspirants**

</div>
