"""Tests for AI Tutor, Scenario Questions, Answer Evaluator, My Learning, Progress, and Security."""

import json
from unittest.mock import MagicMock, patch

import pytest

from core.models import (
    AnswerEvaluation,
    Bookmark,
    LearningNote,
    MockInterview,
    PracticeAttempt,
    QuestionSession,
    TutorInteraction,
)
from core.services.analytics import build_recommendations, get_dashboard_summary
from services.ai_service import AIService, AIServiceError


def test_new_protected_routes_require_login(client):
    for url in ["/tutor", "/evaluator", "/learning", "/progress"]:
        res = client.get(url)
        assert res.status_code == 302
        assert "/auth" in res["Location"]

    for api_url in ["/api/tutor/ask", "/api/tutor/save-note", "/api/evaluator/evaluate", "/api/bookmark/note"]:
        res = client.post(api_url, data=json.dumps({}), content_type="application/json")
        assert res.status_code == 302
        assert "/auth" in res["Location"]


@patch("core.views.get_ai_service")
def test_tutor_explain_hinglish_and_save_note(mock_get_ai, auth_client, test_user):
    mock_ai = mock_get_ai.return_value
    mock_ai.explain_concept.return_value = {
        "title": "Database Indexing",
        "summary": "Indexes speed up SELECT queries using B-Tree structures.",
        "explanation": "Index ek book ke table of contents jaisa hota hai...",
        "examples": ["CREATE INDEX idx_email ON users(email);"],
        "use_cases": ["Fast lookups on primary/foreign keys"],
        "revision_notes": ["Reads get faster; writes have slight overhead."],
        "debugging_tips": [],
        "follow_up_suggestions": ["How does a composite index work?"],
    }

    res = auth_client.post(
        "/tutor",
        data={
            "topic": "Database Indexing",
            "level": "beginner",
            "mode": "explain",
            "hinglish": "on",
        },
    )
    assert res.status_code == 200
    assert b"Database Indexing" in res.content
    assert b"table of contents" in res.content

    interaction = TutorInteraction.objects.filter(user=test_user).first()
    assert interaction is not None
    assert interaction.hinglish is True

    # Follow-up JSON API
    res_followup = auth_client.post(
        "/api/tutor/ask",
        data=json.dumps({
            "topic": "Database Indexing",
            "level": "intermediate",
            "mode": "followup",
            "hinglish": True,
            "followUp": "How does a composite index work?",
            "previousContext": "Index...",
        }),
        content_type="application/json",
    )
    assert res_followup.status_code == 200
    assert res_followup.json()["result"]["title"] == "Database Indexing"

    # Save to My Learning API
    res_save = auth_client.post(
        "/api/tutor/save-note",
        data=json.dumps({
            "title": "Database Indexing Notes",
            "topic": "SQL",
            "content": "B-Tree speeds up lookups.",
            "hinglish": True,
        }),
        content_type="application/json",
    )
    assert res_save.status_code == 200
    assert LearningNote.objects.filter(user=test_user, title="Database Indexing Notes").count() == 1


@patch("core.views.get_ai_service")
def test_generate_scenario_questions(mock_get_ai, auth_client, test_user):
    mock_ai = mock_get_ai.return_value
    mock_ai.generate_scenario_questions.return_value = [
        {
            "question": "Your API latency spikes 10x during peak traffic. How do you diagnose it?",
            "answer": "Check DB slow query logs, connection pool saturation, and cache hit ratio.",
            "explanation": "Isolating DB vs network vs compute bottlenecks systematically.",
        }
    ]

    res = auth_client.post(
        "/questions",
        data={
            "topic": "Backend Performance",
            "question_type": "scenario",
            "difficulty": "hard",
            "count": "3",
        },
        follow=True,
    )
    assert res.status_code == 200
    assert b"API latency spikes" in res.content
    session = QuestionSession.objects.filter(user=test_user, question_type="scenario").first()
    assert session is not None


@patch("core.views.get_ai_service")
def test_mock_interview_stores_experience_level(mock_get_ai, auth_client):
    mock_ai = mock_get_ai.return_value
    mock_ai.generate_interview_questions.return_value = ["Q1", "Q2", "Q3"]

    res = auth_client.post(
        "/api/mock-interview/start",
        data=json.dumps({
            "topic": "Django ORM",
            "role": "Backend Developer",
            "experienceLevel": "mid",
            "questionType": "technical",
            "difficulty": "medium",
            "count": 3,
            "secondsPerQuestion": 90,
        }),
        content_type="application/json",
    )
    assert res.status_code == 200
    iv = MockInterview.objects.get(id=res.json()["id"])
    assert iv.experience_level == "mid"


@patch("core.views.get_ai_service")
def test_answer_evaluator_page_and_api(mock_get_ai, auth_client, test_user):
    mock_ai = mock_get_ai.return_value
    mock_ai.evaluate_standalone_answer.return_value = {
        "score": 7.5,
        "correctness_assessment": "Good core understanding of transactions, needs isolation levels.",
        "missing_concepts": ["Isolation levels (Read Committed, Serializable)"],
        "technical_improvements": ["Give a concrete deadlock prevention example."],
        "sample_answer": "ACID guarantees Atomicity, Consistency, Isolation, and Durability...",
        "suggested_topics": ["Database Isolation Levels", "MVCC"],
    }

    res = auth_client.post(
        "/evaluator",
        data={
            "topic": "DBMS",
            "difficulty": "medium",
            "question_text": "What are ACID properties?",
            "user_answer": "Atomicity, Consistency, Isolation, Durability.",
        },
    )
    assert res.status_code == 200
    assert b"7.5 / 10" in res.content
    assert b"Database Isolation Levels" in res.content
    assert AnswerEvaluation.objects.filter(user=test_user, topic="DBMS").count() == 1

    res_api = auth_client.post(
        "/api/evaluator/evaluate",
        data=json.dumps({
            "topic": "DBMS",
            "difficulty": "medium",
            "question": "Explain MVCC",
            "answer": "Multi-version concurrency control avoids read locks.",
        }),
        content_type="application/json",
    )
    assert res_api.status_code == 200
    assert res_api.json()["evaluation"]["score"] == 7.5


def test_learning_notes_crud_and_bookmark_note(auth_client, test_user):
    # Create note
    res = auth_client.post(
        "/learning",
        data={
            "title": "Python Decorators",
            "topic": "Python",
            "content": "Functions wrapping other functions with @functools.wraps.",
        },
        follow=True,
    )
    assert res.status_code == 200
    assert b"Python Decorators" in res.content
    note = LearningNote.objects.get(user=test_user, title="Python Decorators")

    # Update note
    res_upd = auth_client.post(
        "/learning",
        data={
            "note_id": note.id,
            "title": "Python Decorators v2",
            "topic": "Python",
            "content": "Updated revision content.",
        },
        follow=True,
    )
    assert res_upd.status_code == 200
    note.refresh_from_db()
    assert note.title == "Python Decorators v2"

    # Bookmark note API
    qs = QuestionSession.objects.create(
        user=test_user,
        topic="Python",
        question_type="technical",
        difficulty="easy",
        questions=json.dumps([{"question": "What is a generator?", "answer": "Yields items lazily."}]),
    )
    bm = Bookmark.objects.create(user=test_user, session=qs, question_index=0)
    res_bm = auth_client.post(
        "/api/bookmark/note",
        data=json.dumps({"bookmarkId": bm.id, "note": "Remember yield vs return"}),
        content_type="application/json",
    )
    assert res_bm.status_code == 200
    bm.refresh_from_db()
    assert bm.note == "Remember yield vs return"

    # Delete note
    res_del = auth_client.post(f"/learning/notes/{note.id}/delete", follow=True)
    assert res_del.status_code == 200
    assert not LearningNote.objects.filter(id=note.id).exists()


def test_real_data_recommendations_and_progress_page(auth_client, test_user):
    # Create a weak topic (0/2 correct) and a strong topic (2/2 correct on medium)
    for _ in range(2):
        PracticeAttempt.objects.create(
            user=test_user,
            topic="SQL Joins",
            question_type="mcq",
            difficulty="medium",
            question_text="Q",
            user_answer="A",
            correct_answer="B",
            is_correct=False,
            score=0.0,
        )
        PracticeAttempt.objects.create(
            user=test_user,
            topic="Python Basics",
            question_type="mcq",
            difficulty="medium",
            question_text="Q",
            user_answer="A",
            correct_answer="A",
            is_correct=True,
            score=10.0,
        )

    summary = get_dashboard_summary(test_user)
    assert summary["total_attempts"] == 4
    assert summary["accuracy"] == 50.0
    assert summary["weak_topics"][0]["topic"] == "sql joins"
    assert summary["strong_topics"][0]["topic"] == "python basics"

    recs = build_recommendations(test_user, summary["topic_performance"])
    titles = [r["title"] for r in recs]
    assert any("Strengthen Sql Joins" in t for t in titles)
    assert any("Level up Python Basics to Hard" in t for t in titles)

    res = auth_client.get("/progress")
    assert res.status_code == 200
    assert b"Sql Joins" in res.content
    assert b"Python Basics" in res.content


@patch("requests.post")
def test_ai_service_retries_on_429_then_succeeds(mock_post):
    rate_limit_resp = MagicMock()
    rate_limit_resp.ok = False
    rate_limit_resp.status_code = 429
    rate_limit_resp.json.return_value = {"error": {"message": "Rate limit"}}
    rate_limit_resp.text = "{}"

    ok_resp = MagicMock()
    ok_resp.ok = True
    ok_resp.status_code = 200
    ok_resp.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps({
                                "title": "REST",
                                "summary": "Stateless web APIs",
                                "explanation": "REST uses HTTP verbs.",
                                "examples": [],
                                "use_cases": [],
                                "revision_notes": [],
                                "follow_up_suggestions": [],
                            })
                        }
                    ]
                }
            }
        ]
    }
    mock_post.side_effect = [rate_limit_resp, ok_resp]

    service = AIService(api_key="AIzaSyTestKey", model="gemini-3.1-flash-lite")
    with patch("services.ai_service.time.sleep"):
        result = service.explain_concept("REST APIs")
    assert result["title"] == "REST"
    assert mock_post.call_count == 2


@patch("requests.post")
def test_ai_service_rejects_malformed_tutor_and_evaluator_responses(mock_post):
    bad_resp = MagicMock()
    bad_resp.ok = True
    bad_resp.status_code = 200
    bad_resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": "not-json"}]}}]}
    mock_post.return_value = bad_resp

    service = AIService(api_key="AIzaSyTestKey", model="gemini-3.1-flash-lite")
    with pytest.raises(AIServiceError):
        service.explain_concept("Recursion")
    with pytest.raises(AIServiceError):
        service.evaluate_standalone_answer("Recursion", "What is base case?", "Stops recursion.")
