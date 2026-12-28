from django import template

from core.catalog import file_available

register = template.Library()
register.filter("file_available", file_available)


@register.filter
def duration(value):
    """timedelta -> 42:15 или 1:05:09"""
    if value is None:
        return "—"
    total = int(value.total_seconds())
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"

@register.simple_tag
def download_id():
    from uuid import uuid4
    return uuid4()
