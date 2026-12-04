"""URL routing for PrepAI core app."""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("auth", views.auth_view, name="auth"),
    path("logout", views.logout_view, name="logout"),
    path("dashboard", views.dashboard, name="dashboard"),
    path("tutor", views.tutor, name="tutor"),
    path("questions", views.questions, name="questions"),
    path("library", views.library, name="library"),
    path("session/<str:session_id>", views.session_detail, name="session_detail"),
    path("practice/<str:session_id>", views.practice, name="practice"),
    path("mock-interview", views.mock_interview, name="mock_interview"),
    path("voice-interview", views.voice_interview, name="voice_interview"),
    path("evaluator", views.evaluator, name="evaluator"),
    path("learning", views.learning, name="learning"),
    path("learning/notes/<str:note_id>/delete", views.note_delete, name="note_delete"),
    path("bookmarks", views.bookmarks, name="bookmarks"),
    path("progress", views.progress, name="progress"),
    path("profile", views.profile, name="profile"),
    # JSON APIs
    path("api/tutor/ask", views.api_tutor_ask, name="api_tutor_ask"),
    path("api/tutor/save-note", views.api_tutor_save_note, name="api_tutor_save_note"),
    path("api/practice/submit", views.api_practice_submit, name="api_practice_submit"),
    path("api/bookmark/toggle", views.api_toggle_bookmark, name="api_toggle_bookmark"),
    path("api/bookmark/note", views.api_save_bookmark_note, name="api_save_bookmark_note"),
    path("api/mock-interview/start", views.api_start_mock_interview, name="api_start_mock_interview"),
    path("api/mock-interview/submit", views.api_submit_answer, name="api_submit_answer"),
    path("api/evaluator/evaluate", views.api_evaluate_answer, name="api_evaluate_answer"),
    path("api/dashboard/stats", views.api_dashboard_stats, name="api_dashboard_stats"),
]
