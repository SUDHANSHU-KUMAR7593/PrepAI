"""Custom Django template filters for PrepAI."""

from django import template

register = template.Library()


@register.filter
def get_item(mapping, key):
    """Look up a key in a dict-like object safely."""
    if isinstance(mapping, dict):
        return mapping.get(key, "")
    return ""


@register.filter
def replace_dash(value):
    """Replace hyphens or underscores with spaces."""
    if value is None:
        return ""
    return str(value).replace("-", " ").replace("_", " ")


@register.filter
def first_name(value):
    """Return the first whitespace-separated token of a full name."""
    if not value:
        return ""
    return str(value).strip().split(" ")[0]


@register.filter
def first_char(value):
    """Return the first character of a string safely."""
    if not value:
        return "?"
    return str(value)[0]


@register.filter
def is_dict(value):
    """Return True if value is a dictionary."""
    return isinstance(value, dict)


@register.filter
def q_text(value):
    """Extract the question text from either a dict item or a plain string."""
    if isinstance(value, dict):
        return str(value.get("question", ""))
    return str(value or "")

