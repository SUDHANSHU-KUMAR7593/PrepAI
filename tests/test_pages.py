"""Integration tests for rendered Django views and templates."""

import json


from core.models import Bookmark, PracticeAttempt, QuestionSession


def test_index_anonymous_and_authenticated(client, auth_client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"PrepAI" in res.content

    res_auth = auth_client.get("/")
    assert res_auth.status_code == 302
    assert res_auth["Location"] == "/dashboard"


def test_dashboard_renders_metrics(auth_client, test_user):
    qs = QuestionSession.objects.create(
        user=test_user,
        topic="System Design",
        question_type="system-design",
        difficulty="hard",
        questions=json.dumps([{"question": "Design Cache", "answer": "LRU"}]),
    )
    Bookmark.objects.create(user=test_user, session=qs, question_index=0)
    PracticeAttempt.objects.create(
        user=test_user,
        session=qs,
        topic="System Design",
        question_type="system-design",
        difficulty="hard",
        question_text="Design Cache",
        user_answer="LRU",
        correct_answer="LRU",
        is_correct=True,
        score=9.0,
    )

    res = auth_client.get("/dashboard")
    assert res.status_code == 200
    assert b"System Design" in res.content
    assert b"100.0%" in res.content


def test_practice_bookmarks_and_profile_pages(auth_client, test_user):
    qs = QuestionSession.objects.create(
        user=test_user,
        topic="Python",
        question_type="mcq",
        difficulty="easy",
        questions=json.dumps([
            {
                "question": "Which keyword defines a function?",
                "options": {"A": "func", "B": "def", "C": "fn", "D": "lambda"},
                "correct_answer": "B",
                "explanation": "def defines functions in Python.",
            }
        ]),
    )
    Bookmark.objects.create(user=test_user, session=qs, question_index=0)

    res_practice = auth_client.get(f"/practice/{qs.id}")
    assert res_practice.status_code == 200
    assert b"Practice: Python" in res_practice.content

    res_bookmarks = auth_client.get("/bookmarks")
    assert res_bookmarks.status_code == 200
    assert b"Which keyword defines a function?" in res_bookmarks.content

    res_profile_get = auth_client.get("/profile")
    assert res_profile_get.status_code == 200
    assert test_user.email.encode() in res_profile_get.content

    res_profile_post = auth_client.post(
        "/profile",
        data={"full_name": "Updated Name", "target_role": "Staff Engineer"},
        follow=True,
    )
    assert res_profile_post.status_code == 200
    assert b"Profile updated." in res_profile_post.content
    test_user.refresh_from_db()
    assert test_user.full_name == "Updated Name"
    assert test_user.target_role == "Staff Engineer"


def test_404_page_and_api_json(auth_client):
    res_html = auth_client.get("/nonexistent-page")
    assert res_html.status_code == 404
    assert b"Page not found" in res_html.content

    res_api = auth_client.get("/api/nonexistent", HTTP_ACCEPT="application/json")
    assert res_api.status_code == 404
    assert res_api.json()["error"] == "Not found"

