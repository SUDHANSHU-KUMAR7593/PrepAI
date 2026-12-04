"""AI Question Generator, library, session detail, and practice mode views."""

import json
import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

import core.views as views_pkg
from core.models import Bookmark, PracticeAttempt, QuestionSession
from services.ai_service import AIServiceError, DIFFICULTIES, QUESTION_TYPES
from .helpers import clamp_int, parse_json_body, validate_choice

logger = logging.getLogger(__name__)

QUESTION_TYPE_CHOICES = [
    ("technical", "Technical"),
    ("behavioral", "Behavioral"),
    ("hr", "HR"),
    ("system-design", "System Design"),
    ("mcq", "MCQ (Multiple Choice)"),
    ("coding", "Coding"),
    ("conceptual", "Conceptual"),
    ("scenario", "Scenario-Based"),
]
DIFFICULTY_CHOICES = ["easy", "medium", "hard"]


@login_required
@require_http_methods(["GET", "POST"])
def questions(request):
    results = None
    mode = None
    qtype = None
    created_session_id = None
    prefill_topic = request.GET.get("topic", "").strip()

    if request.method == "POST":
        topic = request.POST.get("topic", "").strip()
        qtype = validate_choice(request.POST.get("question_type"), QUESTION_TYPES, "technical")
        difficulty = validate_choice(request.POST.get("difficulty"), DIFFICULTIES, "medium")
        count = clamp_int(request.POST.get("count"), 3, 10, 5)
        if not topic:
            messages.error(request, "Topic is required.")
            return redirect("questions")

        try:
            ai = views_pkg.get_ai_service()
            if qtype == "mcq":
                results = ai.generate_mcq_questions(topic, difficulty, count)
            elif qtype == "coding":
                results = ai.generate_coding_questions(topic, difficulty, count)
            elif qtype == "scenario":
                results = ai.generate_scenario_questions(topic, difficulty, count)
            else:
                results = ai.generate_questions_with_answers(topic, qtype, difficulty, count)
        except AIServiceError as exc:
            messages.error(request, str(exc))
            return redirect("questions")
        except Exception as exc:
            logger.exception("Unexpected error generating questions: %s", exc)
            messages.error(request, f"Unexpected error generating questions: {exc}")
            return redirect("questions")

        try:
            qs = QuestionSession.objects.create(
                user=request.user,
                topic=topic,
                question_type=qtype,
                difficulty=difficulty,
                questions=json.dumps(results),
            )
            created_session_id = qs.id
        except Exception as db_exc:
            logger.error("Failed to save question session to database: %s", db_exc)
            messages.warning(
                request,
                "Questions were generated, but could not be saved to your library due to a database issue.",
            )

        mode = "ai"
        messages.success(request, f"Generated {len(results)} questions with AI.")

    return render(
        request,
        "questions.html",
        {
            "results": results,
            "mode": mode,
            "qtype": qtype,
            "created_session_id": created_session_id,
            "prefill_topic": prefill_topic,
            "question_type_choices": QUESTION_TYPE_CHOICES,
        },
    )


@login_required
@require_GET
def library(request):
    page = clamp_int(request.GET.get("page"), 1, 1000, 1)
    per_page = 12
    search = request.GET.get("search", "").strip()
    filter_type = request.GET.get("type", "")
    filter_diff = request.GET.get("difficulty", "")

    qs = QuestionSession.objects.filter(user=request.user)
    if search:
        qs = qs.filter(topic__icontains=search)
    if filter_type and filter_type in QUESTION_TYPES:
        qs = qs.filter(question_type=filter_type)
    if filter_diff and filter_diff in DIFFICULTIES:
        qs = qs.filter(difficulty=filter_diff)

    qs = qs.order_by("-created_at")
    paginator = Paginator(qs, per_page)
    page_obj = paginator.get_page(page)

    sessions = []
    for s in page_obj.object_list:
        try:
            parsed_qs = json.loads(s.questions)
        except (json.JSONDecodeError, TypeError):
            parsed_qs = []
        sessions.append({
            "id": s.id,
            "topic": s.topic,
            "question_type": s.question_type,
            "difficulty": s.difficulty,
            "questions": parsed_qs,
            "created_at": s.created_at.isoformat() if s.created_at else "",
        })

    bookmarked = set(
        Bookmark.objects.filter(user=request.user).values_list("session_id", "question_index")
    )

    return render(
        request,
        "library.html",
        {
            "sessions": sessions,
            "page_obj": page_obj,
            "search": search,
            "filter_type": filter_type,
            "filter_diff": filter_diff,
            "bookmarked": bookmarked,
            "question_type_choices": [slug for slug, _ in QUESTION_TYPE_CHOICES],
            "difficulty_choices": DIFFICULTY_CHOICES,
        },
    )


@login_required
@require_GET
def session_detail(request, session_id):
    qs = get_object_or_404(QuestionSession, id=session_id, user=request.user)
    try:
        questions_data = json.loads(qs.questions)
    except (json.JSONDecodeError, TypeError):
        questions_data = []

    bookmarked_indices = set(
        Bookmark.objects.filter(user=request.user, session=qs).values_list("question_index", flat=True)
    )

    return render(
        request,
        "session_detail.html",
        {
            "session": qs,
            "questions": questions_data,
            "bookmarked_indices": bookmarked_indices,
        },
    )


@login_required
@require_GET
def practice(request, session_id):
    qs = get_object_or_404(QuestionSession, id=session_id, user=request.user)
    try:
        questions_data = json.loads(qs.questions)
    except (json.JSONDecodeError, TypeError):
        questions_data = []

    return render(
        request,
        "practice.html",
        {
            "session": qs,
            "questions": questions_data,
            "questions_json": json.dumps(questions_data),
        },
    )


@login_required
@require_POST
def api_practice_submit(request):
    data, err = parse_json_body(request)
    if err is not None:
        return err

    session_id = str(data.get("sessionId", ""))
    question_index = clamp_int(data.get("questionIndex"), 0, 100, 0)
    user_answer = str(data.get("answer", ""))[:5000]
    time_taken = clamp_int(data.get("timeTaken"), 0, 3600, 0)

    qs = QuestionSession.objects.filter(id=session_id, user=request.user).first()
    if not qs:
        return JsonResponse({"error": "Session not found"}, status=404)

    try:
        questions_data = json.loads(qs.questions)
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({"error": "Invalid session data"}, status=400)

    if question_index >= len(questions_data):
        return JsonResponse({"error": "Invalid question index"}, status=400)

    q = questions_data[question_index]
    question_text = q.get("question", "") if isinstance(q, dict) else str(q)
    correct_answer = (
        q.get("answer") or q.get("solution") or ""
        if isinstance(q, dict)
        else ""
    )
    is_mcq = qs.question_type == "mcq"

    is_correct = None
    score = None
    if is_mcq and isinstance(q, dict):
        correct_key = q.get("correct_answer", "")
        is_correct = user_answer.strip().upper() == correct_key.strip().upper()
        score = 10.0 if is_correct else 0.0
        feedback = {
            "is_correct": is_correct,
            "correct_answer": correct_key,
            "explanation": q.get("explanation", ""),
        }
    else:
        feedback = {
            "model_answer": correct_answer,
            "explanation": q.get("explanation", "") if isinstance(q, dict) else "",
        }

    PracticeAttempt.objects.create(
        user=request.user,
        session=qs,
        topic=qs.topic,
        question_type=qs.question_type,
        difficulty=qs.difficulty,
        question_text=question_text,
        user_answer=user_answer,
        correct_answer=correct_answer,
        is_correct=is_correct,
        score=score,
        time_taken_seconds=time_taken,
    )

    return JsonResponse({
        "success": True,
        "is_correct": is_correct,
        "score": score,
        "feedback": feedback,
    })

