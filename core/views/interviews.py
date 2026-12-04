"""Timed mock interview and voice interview views."""

import json
import logging

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

import core.views as views_pkg
from core.models import MockInterview
from services.ai_service import (
    AIServiceError,
    DIFFICULTIES,
    EXPERIENCE_LEVELS,
    QUESTION_TYPES,
    clamp_score,
)
from .helpers import clamp_int, now_utc, parse_json_body, validate_choice

logger = logging.getLogger(__name__)


@login_required
@require_GET
def mock_interview(request):
    return render(
        request,
        "mock_interview.html",
        {"voice": False, "prefill_topic": request.GET.get("topic", "").strip()},
    )


@login_required
@require_GET
def voice_interview(request):
    return render(
        request,
        "mock_interview.html",
        {"voice": True, "prefill_topic": request.GET.get("topic", "").strip()},
    )


@login_required
@require_POST
def api_start_mock_interview(request):
    data, err = parse_json_body(request)
    if err is not None:
        return err

    topic = str(data.get("topic", "")).strip()
    if not topic:
        return JsonResponse({"error": "Topic is required"}, status=400)
    role = str(data.get("role") or "").strip() or None
    experience_level = validate_choice(data.get("experienceLevel"), EXPERIENCE_LEVELS, "fresher")
    question_type = validate_choice(data.get("questionType"), QUESTION_TYPES, "technical")
    difficulty = validate_choice(data.get("difficulty"), DIFFICULTIES, "medium")
    count = clamp_int(data.get("count"), 3, 10, 5)
    seconds = clamp_int(data.get("secondsPerQuestion"), 30, 600, 120)

    try:
        ai = views_pkg.get_ai_service()
        generated = ai.generate_interview_questions(
            topic,
            role,
            question_type,
            difficulty,
            count,
            experience_level=experience_level,
        )
    except AIServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=exc.status_code)
    except Exception as exc:
        logger.exception("Unexpected error generating interview questions: %s", exc)
        return JsonResponse({"error": f"Failed to generate questions: {exc}"}, status=500)

    items = [{"question": q, "answer": "", "feedback": None, "score": None} for q in generated]
    try:
        interview = MockInterview.objects.create(
            user=request.user,
            topic=topic,
            role=role,
            experience_level=experience_level,
            difficulty=difficulty,
            question_type=question_type,
            seconds_per_question=seconds,
            items=json.dumps(items),
            status="in_progress",
        )
    except Exception as db_exc:
        logger.error("Failed to save mock interview to database: %s", db_exc)
        return JsonResponse({"error": "Failed to save mock interview session to database."}, status=500)

    return JsonResponse({"id": interview.id, "questions": generated, "mode": "ai"})


@login_required
@require_POST
def api_submit_answer(request):
    data, err = parse_json_body(request)
    if err is not None:
        return err

    interview_id = str(data.get("interviewId", ""))
    index = clamp_int(data.get("index"), 0, 20, 0)
    answer = str(data.get("answer", ""))[:5000]
    time_taken = clamp_int(data.get("timeTakenSeconds"), 0, 3600, 0)

    interview = MockInterview.objects.filter(id=interview_id, user=request.user).first()
    if not interview:
        return JsonResponse({"error": "Interview not found"}, status=404)

    items = json.loads(interview.items)
    if index >= len(items):
        return JsonResponse({"error": "Invalid question index"}, status=400)
    item = items[index]

    try:
        ai = views_pkg.get_ai_service()
        fb = ai.evaluate_answer(
            topic=interview.topic,
            difficulty=interview.difficulty,
            question_type=interview.question_type,
            seconds_per_question=interview.seconds_per_question,
            question=item["question"],
            answer=answer,
            time_taken=time_taken,
            experience_level=interview.experience_level,
        )
    except AIServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=exc.status_code)
    except Exception as exc:
        logger.exception("Unexpected error evaluating answer: %s", exc)
        return JsonResponse({"error": f"Failed to evaluate answer: {exc}"}, status=500)

    rubric = {
        "clarity": clamp_score(fb.get("clarity")),
        "relevance": clamp_score(fb.get("relevance")),
        "conciseness": clamp_score(fb.get("conciseness")),
        "clarity_note": str(fb.get("clarity_note", "")),
        "relevance_note": str(fb.get("relevance_note", "")),
        "conciseness_note": str(fb.get("conciseness_note", "")),
    }
    score = clamp_score(fb.get("score"))
    items[index] = {
        **item,
        "answer": answer,
        "timeTakenSeconds": time_taken,
        "score": score,
        "feedback": {
            "strengths": fb.get("strengths", ""),
            "improvements": fb.get("improvements", ""),
            "ideal_answer": fb.get("ideal_answer", ""),
            "rubric": rubric,
        },
    }
    scored = [i for i in items if isinstance(i.get("score"), (int, float))]
    overall = round(sum(i["score"] for i in scored) / len(scored), 1) if scored else None
    completed = len(scored) == len(items)

    interview.items = json.dumps(items)
    interview.overall_score = overall
    interview.status = "completed" if completed else "in_progress"
    interview.completed_at = now_utc() if completed else None

    try:
        interview.save()
    except Exception as db_exc:
        logger.error("Failed to update mock interview in database: %s", db_exc)
        return JsonResponse({"error": "Answer evaluated, but failed to save result to database."}, status=500)

    return JsonResponse({
        "score": score,
        "rubric": rubric,
        "strengths": fb.get("strengths", ""),
        "improvements": fb.get("improvements", ""),
        "idealAnswer": fb.get("ideal_answer", ""),
        "overall": overall,
        "completed": completed,
        "mode": "ai",
    })

