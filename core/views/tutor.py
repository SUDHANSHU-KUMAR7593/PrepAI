"""AI Learning Assistant (Tutor) views."""

import json
import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods, require_POST

import core.views as views_pkg
from core.forms import TutorForm
from core.models import LearningNote, TutorInteraction
from services.ai_service import AIServiceError, TUTOR_LEVELS, TUTOR_MODES
from .helpers import parse_json_body, validate_choice

logger = logging.getLogger(__name__)


@login_required
@require_http_methods(["GET", "POST"])
def tutor(request):
    prefill_topic = request.GET.get("topic", "").strip()
    result = None
    form_state = {
        "topic": prefill_topic,
        "level": "beginner",
        "mode": "explain",
        "hinglish": False,
        "follow_up": "",
    }

    if request.method == "POST":
        form = TutorForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Please enter a topic, error, or concept to learn.")
        else:
            topic = form.cleaned_data["topic"]
            level = validate_choice(form.cleaned_data.get("level"), TUTOR_LEVELS, "beginner")
            mode = validate_choice(form.cleaned_data.get("mode"), TUTOR_MODES, "explain")
            hinglish = bool(form.cleaned_data.get("hinglish"))
            follow_up = form.cleaned_data.get("follow_up", "").strip()
            previous_context = request.POST.get("previous_context", "").strip()

            form_state = {
                "topic": topic,
                "level": level,
                "mode": mode,
                "hinglish": hinglish,
                "follow_up": "",
            }

            try:
                ai = views_pkg.get_ai_service()
                result = ai.explain_concept(
                    topic=topic,
                    level=level,
                    mode=mode,
                    hinglish=hinglish,
                    follow_up=follow_up,
                    previous_context=previous_context,
                )
                TutorInteraction.objects.create(
                    user=request.user,
                    topic=topic[:255],
                    level=level,
                    mode=mode,
                    hinglish=hinglish,
                    follow_up=follow_up,
                    response_json=json.dumps(result),
                )
            except AIServiceError as exc:
                messages.error(request, str(exc))
            except Exception as exc:
                logger.exception("Unexpected error in AI Tutor: %s", exc)
                messages.error(request, f"Unexpected error generating explanation: {exc}")

    recent_interactions = TutorInteraction.objects.filter(user=request.user).order_by("-created_at")[:6]
    return render(
        request,
        "tutor.html",
        {
            "result": result,
            "form_state": form_state,
            "recent_interactions": recent_interactions,
        },
    )


@login_required
@require_POST
def api_tutor_ask(request):
    data, err = parse_json_body(request)
    if err is not None:
        return err

    topic = str(data.get("topic", "")).strip()
    if not topic:
        return JsonResponse({"error": "Topic is required."}, status=400)

    level = validate_choice(data.get("level"), TUTOR_LEVELS, "beginner")
    mode = validate_choice(data.get("mode"), TUTOR_MODES, "followup")
    hinglish = bool(data.get("hinglish", False))
    follow_up = str(data.get("followUp", "")).strip()
    previous_context = str(data.get("previousContext", "")).strip()

    try:
        ai = views_pkg.get_ai_service()
        result = ai.explain_concept(
            topic=topic,
            level=level,
            mode=mode,
            hinglish=hinglish,
            follow_up=follow_up,
            previous_context=previous_context,
        )
        TutorInteraction.objects.create(
            user=request.user,
            topic=topic[:255],
            level=level,
            mode=mode,
            hinglish=hinglish,
            follow_up=follow_up,
            response_json=json.dumps(result),
        )
    except AIServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=exc.status_code)
    except Exception as exc:
        logger.exception("Unexpected error in api_tutor_ask: %s", exc)
        return JsonResponse({"error": f"Failed to generate explanation: {exc}"}, status=500)

    return JsonResponse({"result": result})


@login_required
@require_POST
def api_tutor_save_note(request):
    data, err = parse_json_body(request)
    if err is not None:
        return err

    title = str(data.get("title", "")).strip()[:255]
    topic = str(data.get("topic", "")).strip()[:255]
    content = str(data.get("content", "")).strip()[:15000]
    hinglish = bool(data.get("hinglish", False))
    source_type = str(data.get("sourceType", "tutor")).strip()[:30] or "tutor"

    if not title or not content:
        return JsonResponse({"error": "Title and content are required."}, status=400)

    note = LearningNote.objects.create(
        user=request.user,
        title=title,
        topic=topic,
        content=content,
        source_type=source_type,
        hinglish=hinglish,
    )
    return JsonResponse({"success": True, "id": note.id})

