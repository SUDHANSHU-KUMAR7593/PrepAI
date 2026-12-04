"""Dashboard, progress analytics, and stats API views."""

import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from core.services.analytics import get_chart_stats, get_dashboard_summary


@login_required
@require_GET
def dashboard(request):
    summary = get_dashboard_summary(request.user)
    return render(request, "dashboard.html", summary)


@login_required
@require_GET
def progress(request):
    summary = get_dashboard_summary(request.user)
    charts = get_chart_stats(request.user)
    return render(
        request,
        "progress.html",
        {
            **summary,
            "charts_json": json.dumps(charts),
        },
    )


@login_required
@require_GET
def api_dashboard_stats(request):
    """Return JSON stats for dashboard and progress charts."""
    return JsonResponse(get_chart_stats(request.user))

