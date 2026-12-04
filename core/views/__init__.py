"""Public exports for PrepAI core views."""

from .auth import auth_view, index, logout_view, profile
from .dashboard import api_dashboard_stats, dashboard, progress
from .evaluator import api_evaluate_answer, evaluator
from .helpers import custom_404, custom_500, get_ai_service
from .interviews import (
    api_start_mock_interview,
    api_submit_answer,
    mock_interview,
    voice_interview,
)
from .learning import (
    api_save_bookmark_note,
    api_toggle_bookmark,
    bookmarks,
    learning,
    note_delete,
)
from .questions import (
    api_practice_submit,
    library,
    practice,
    questions,
    session_detail,
)
from .tutor import api_tutor_ask, api_tutor_save_note, tutor

__all__ = [
    "api_dashboard_stats",
    "api_evaluate_answer",
    "api_practice_submit",
    "api_save_bookmark_note",
    "api_start_mock_interview",
    "api_submit_answer",
    "api_toggle_bookmark",
    "api_tutor_ask",
    "api_tutor_save_note",
    "auth_view",
    "bookmarks",
    "custom_404",
    "custom_500",
    "dashboard",
    "evaluator",
    "get_ai_service",
    "index",
    "learning",
    "library",
    "logout_view",
    "mock_interview",
    "note_delete",
    "practice",
    "profile",
    "progress",
    "questions",
    "session_detail",
    "tutor",
    "voice_interview",
]

