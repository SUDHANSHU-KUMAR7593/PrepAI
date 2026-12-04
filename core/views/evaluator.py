"""Standalone AI Answer Evaluator views."""

import json
import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods, require_POST

import core.views as views_pkg
from core.forms import EvaluatorForm
from core.models import AnswerEvaluation
from core.services.analytics import parse_json_list
from services.ai_service import AIServiceError, DIFFICULTIES
from .helpers import parse_json_body, validate_choice

logger = logging.getLogger(__name__)


@login_required
@require_http_methods(["GET", "POST"])
def evaluator(request):
    evaluation = None
    form_state = {
        "topic": request.GET.get("topic", "").strip(),
        "difficulty": "medium",
        "question_text": request.GET.get("question", "").strip(),
        "user_answer": "",
    }

    if request.method == "POST":
        form = EvaluatorForm(request.POST)
        form_state = {
            "topic": request.POST.get("topic", "").strip(),
            "difficulty": request.POST.get("difficulty", "medium"),
            "question_text": request.POST.get("question_text", "").strip(),
            "user_answer": request.POST.get("user_answer", "").strip(),
        }
        if not form.is_valid():
            messages.error(request, "Please enter both a question and your answer.")
        else:
            topic = form.cleaned_data["topic"]
            difficulty = validate_choice(form.cleaned_data.get("difficulty"), DIFFICULTIES, "medium")
            question_text = form.cleaned_data["question_text"]
            user_answer = form.cleaned_data["user_answer"]

            try:
                ai = views_pkg.get_ai_service()
                evaluation = ai.evaluate_standalone_answer(
                    topic=topic,
                    question=question_text,
                    answer=user_answer,
                    difficulty=difficulty,
                )
                AnswerEvaluation.objects.create(
                    user=request.user,
                    topic=topic,
                    difficulty=difficulty,
                    question_text=question_text,
                    user_answer=user_answer,
                    score=evaluation["score"],
                    correctness_assessment=evaluation["correctness_assessment"],
                    missing_concepts=json.dumps(evaluation["missing_concepts"]),
                    technical_improvements=json.dumps(evaluation["technical_improvements"]),
                    sample_answer=evaluation["sample_answer"],
                    suggested_topics=json.dumps(evaluation["suggested_topics"]),
                )
                messages.success(request, "Answer evaluated and saved.")
            except AIServiceError as exc:
                messages.error(request, str(exc))
            except Exception as exc:
                logger.exception("Unexpected error evaluating standalone answer: %s", exc)
                messages.error(request, f"Unexpected error evaluating answer: {exc}")

    recent_evals = []
    for ev in AnswerEvaluation.objects.filter(user=request.user).order_by("-created_at")[:6]:
        recent_evals.append({
            "id": ev.id,
            "topic": ev.topic,
            "difficulty": ev.difficulty,
            "question_text": ev.question_text,
            "score": ev.score,
            "correctness_assessment": ev.correctness_assessment,
            "missing_concepts": parse_json_list(ev.missing_concepts),
            "technical_improvements": parse_json_list(ev.technical_improvements),
            "sample_answer": ev.sample_answer,
            "suggested_topics": parse_json_list(ev.suggested_topics),
            "created_at": ev.created_at,
        })

    return render(
        request,
        "evaluator.html",
        {
            "evaluation": evaluation,
            "form_state": form_state,
            "recent_evals": recent_evals,
        },
    )


@login_required
@require_POST
def api_evaluate_answer(request):
    data, err = parse_json_body(request)
    if err is not None:
        return err

    topic = str(data.get("topic", "")).strip() or "General Technical"
    difficulty = validate_choice(data.get("difficulty"), DIFFICULTIES, "medium")
    question_text = str(data.get("question", "")).strip()
    user_answer = str(data.get("answer", "")).strip()
    if not question_text or not user_answer:
        return JsonResponse({"error": "Both question and answer are required."}, status=400)

    try:
        ai = views_pkg.get_ai_service()
        evaluation = ai.evaluate_standalone_answer(
            topic=topic,
            question=question_text,
            answer=user_answer,
            difficulty=difficulty,
        )
        record = AnswerEvaluation.objects.create(
            user=request.user,
            topic=topic[:255],
            difficulty=difficulty,
            question_text=question_text[:1000],
            user_answer=user_answer[:5000],
            score=evaluation["score"],
            correctness_assessment=evaluation["correctness_assessment"],
            missing_concepts=json.dumps(evaluation["missing_concepts"]),
            technical_improvements=json.dumps(evaluation["technical_improvements"]),
            sample_answer=evaluation["sample_answer"],
            suggested_topics=json.dumps(evaluation["suggested_topics"]),
        )
    except AIServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=exc.status_code)
    except Exception as exc:
        logger.exception("Unexpected error in api_evaluate_answer: %s", exc)
        return JsonResponse({"error": f"Evaluation failed: {exc}"}, status=500)

    return JsonResponse({"id": record.id, "evaluation": evaluation})

