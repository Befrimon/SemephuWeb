from django import template

register = template.Library()


@register.filter
def duration(value):
    """timedelta -> 42:15 или 1:05:09"""
    if not value:
        return "—"
    total = int(value.total_seconds())
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"