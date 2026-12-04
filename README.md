# PrepAI — AI-Powered Learning & Interview Preparation Platform

PrepAI is a lightweight, full-stack **Django** platform powered by **Google Gemini AI** and **MySQL** (with automatic local SQLite fallback) that helps students and job seekers learn technical concepts, practice interview questions, take timed mock/voice interviews, evaluate written answers, and track measurable learning progress.

---

## Core Modules

- **AI Learning Assistant (`/tutor`)**: Explains technical concepts at **Beginner**, **Intermediate**, or **Advanced** depth with practical examples, use cases, revision notes, error debugging support, interactive follow-up Q&A, and optional **Hinglish** explanations.
- **AI Question Generator & Practice Mode (`/questions`, `/library`, `/practice/<id>`)**: Generates **Technical**, **Behavioral**, **HR**, **System Design**, **MCQ**, **Coding**, **Conceptual**, and **Scenario-Based** questions with explanations, interactive flashcards, and attempt tracking.
- **AI Mock & Voice Interviews (`/mock-interview`, `/voice-interview`)**: Supports interview domain, target role, experience level (`Fresher`, `Mid`, `Senior`), difficulty, countdown timers, Web Speech API voice input/output, and rubric feedback across technical correctness, clarity, and completeness.
- **AI Answer Evaluator (`/evaluator`)**: Evaluates any question/answer pair with correctness assessment, missing concepts, technical improvements, a sample answer, and suggested study topics.
- **My Learning — Notes & Bookmarks (`/learning`, `/bookmarks`)**: Save AI Tutor explanations, create/edit/delete personal revision notes, and attach notes to bookmarked questions.
- **Dashboard & Progress Analytics (`/dashboard`, `/progress`)**: Real-time statistics computed from actual database records alongside deterministic, data-backed learning recommendations for weak and strong topics.

---

## Tech Stack

- **Backend**: Python 3.13, Django 5.2
- **Database**: MySQL 8+ via PyMySQL (with automatic SQLite fallback if MySQL is unreachable)
- **AI Integration**: Google Gemini REST API (`services/ai_service.py`) with structured JSON schemas and retry/error handling
- **Frontend**: Django Templates, HTML5, CSS3, Vanilla JavaScript, Web Speech API
- **Static & Production**: WhiteNoise, Gunicorn (`prepai.wsgi:application`)
- **Testing**: `pytest` + `pytest-django`

---

## Project Structure

```text
PrepAI/
├── manage.py
├── prepai/
│   ├── __init__.py               # PyMySQL MySQLdb registration
│   ├── settings.py               # Environment config, MySQL/SQLite DB, security
│   ├── urls.py                   # Root URLs + 404/500 handlers
│   ├── wsgi.py / asgi.py
├── core/
│   ├── models.py                 # User, QuestionSession, MockInterview, Bookmark, PracticeAttempt, LearningNote, AnswerEvaluation, TutorInteraction
│   ├── forms.py                  # Django validation forms
│   ├── admin.py                  # Django Admin registrations
│   ├── urls.py                   # App URL routing
│   ├── context_processors.py
│   ├── migrations/               # Django migrations
│   ├── services/
│   │   └── analytics.py          # DB metrics & rule-based learning recommendations
│   ├── templatetags/
│   │   └── prepai_extras.py
│   └── views/                    # Modular views (auth, dashboard, tutor, questions, interviews, evaluator, learning)
├── services/
│   └── ai_service.py             # Centralized Gemini API client & prompt schemas
├── templates/                    # Django templates + error pages
├── static/                       # CSS & XSS-safe JS (interview.js, practice.js, tutor.js)
├── tests/                        # Automated pytest suite
├── inspect_db.py                 # Database schema & row-count inspection script
├── migrate_sqlite_to_mysql.py    # Legacy SQLite-to-Django import utility
├── requirements.txt
├── pytest.ini
├── Procfile
├── render.yaml
└── .env.example
```

---

## Running Locally

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
2. **Configure environment variables**:
   Copy `.env.example` to `.env` and set `DJANGO_SECRET_KEY`, `DATABASE_URL` (optional; falls back to `db.sqlite3` if MySQL is unreachable), `AI_API_KEY`, and `AI_MODEL`.
3. **Apply database migrations**:
   ```bash
   python manage.py migrate
   ```
4. **Run tests**:
   ```bash
   python -m pytest tests/ -v
   ```
5. **Start the development server**:
   ```bash
   python manage.py runserver
   ```
   Open `http://127.0.0.1:8000` in your browser.
