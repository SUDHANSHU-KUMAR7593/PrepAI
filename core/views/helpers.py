"""Shared helpers and error handlers for PrepAI views."""

import json
import logging

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone

from services.ai_service import AIService

logger = logging.getLogger(__name__)


def now_utc():
    return timezone.now()


def validate_choice(value, allowed, fallback):
    return value if value in allowed else fallback


def clamp_int(value, minimum, maximum, fallback):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return max(minimum, min(maximum, number))


def get_ai_service():
    """Create an AIService from Django settings."""
    return AIService(
        api_key=settings.AI_API_KEY,
        model=settings.AI_MODEL,
    )


def parse_json_body(request):
    """Parse JSON request body safely."""
    if not request.body:
        return {}, None
    try:
        data = json.loads(request.body.decode("utf-8"))
        if not isinstance(data, dict):
            return None, JsonResponse({"error": "Invalid JSON payload"}, status=400)
        return data, None
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, JsonResponse({"error": "Invalid JSON payload"}, status=400)


def custom_404(request, exception=None):
    if "application/json" in request.headers.get("Accept", "") or request.path.startswith("/api/"):
        return JsonResponse({"error": "Not found"}, status=404)
    return render(request, "errors/404.html", status=404)


def custom_500(request):
    logger.exception("Internal server error")
    if "application/json" in request.headers.get("Accept", "") or request.path.startswith("/api/"):
        return JsonResponse({"error": "Internal server error"}, status=500)
    return render(request, "errors/500.html", status=500)

