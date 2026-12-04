"""Template context processors for PrepAI."""

from datetime import datetime


def globals_context(request):
    """Inject global template variables used across PrepAI pages."""
    return {
        "year": datetime.now().year,
    }

