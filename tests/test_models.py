"""Tests for Django ORM database models."""

import json
import pytest
from django.db import IntegrityError

from core.models import Bookmark, MockInterview, PracticeAttempt, QuestionSession, User


def test_user_creation(db):
    user = User.objects.create_user(
        email="developer@example.com",
        password="securepass",
        full_name="Jane Doe",
        target_role="Full Stack Engineer",
    )

    assert user.id is not None
    assert len(user.id) == 36  # UUID format
    assert user.email == "developer@example.com"
    assert user.check_password("securepass")
    assert repr(user) == "<User developer@example.com>"


def test_user_unique_email(db):
    User.objects.create_user(email="unique@example.com", password="hash1")

    with pytest.raises(IntegrityError):
        User.objects.create_user(email="unique@example.com", password="hash2")


def test_question_session_and_relationship(db, test_user):
    qs = QuestionSession.objects.create(
        user=test_user,
        topic="Python Concurrency",
        question_type="technical",
        difficulty="hard",
        questions=json.dumps([{"question": "Explain GIL", "answer": "Global Interpreter Lock..."}]),
    )

    assert qs.id is not None
    assert qs.user.email == test_user.email
    assert test_user.question_sessions.count() == 1
    assert "GIL" in qs.questions


def test_mock_interview_and_scoring(db, test_user):
    interview = MockInterview.objects.create(
        user=test_user,
        topic="System Design",
        role="Senior Backend Architect",
        difficulty="hard",
        question_type="technical",
        seconds_per_question=180,
        items=json.dumps([
            {"question": "Design URL shortener", "answer": "Use Base62...", "score": 9.0}
        ]),
        overall_score=9.0,
        status="completed",
    )

    assert interview.id is not None
    assert interview.overall_score == 9.0
    assert interview.status == "completed"
    assert test_user.mock_interviews.count() == 1


def test_bookmark_and_practice_attempt(db, test_user):
    qs = QuestionSession.objects.create(
        user=test_user,
        topic="Algorithms",
        question_type="technical",
        difficulty="medium",
        questions=json.dumps([{"question": "Two Sum", "answer": "Hash map"}]),
    )

    Bookmark.objects.create(
        user=test_user,
        session=qs,
        question_index=0,
        note="Review before interview",
    )

    attempt = PracticeAttempt.objects.create(
        user=test_user,
        session=qs,
        topic="Algorithms",
        question_type="technical",
        difficulty="medium",
        question_text="Two Sum",
        user_answer="Use dictionary for O(n)",
        correct_answer="Hash map O(n)",
        is_correct=True,
        score=10.0,
        time_taken_seconds=45,
    )

    assert test_user.bookmarks.count() == 1
    assert test_user.practice_attempts.count() == 1
    assert attempt.is_correct is True
    assert attempt.score == 10.0


def test_cascade_delete(db, test_user):
    qs = QuestionSession.objects.create(
        user=test_user,
        topic="Databases",
        question_type="technical",
        difficulty="medium",
        questions=json.dumps([{"question": "What is ACID?"}]),
    )
    Bookmark.objects.create(user=test_user, session=qs, question_index=0)

    user_id = test_user.id
    test_user.delete()

    assert QuestionSession.objects.filter(user_id=user_id).count() == 0
    assert Bookmark.objects.filter(user_id=user_id).count() == 0
