from pathlib import Path

from django.db.models import Case, Count, IntegerField, Min, OuterRef, Sum, Value, When
from django.db.models.functions import Coalesce, TruncDate
from django.http import FileResponse, Http404

from .models import Course, Map, Result


def published_maps():
    return Map.objects.filter(published=True)


def public_routes():
    return (
        Course.objects.filter(
            map__published=True,
            public=True,
            start__isnull=False,
            finish__isnull=False,
            points__isnull=False,
        )
        .exclude(route_file="")
        .distinct()
        .order_by("-date", "pk")
    )


def public_results():
    return Result.objects.filter(public=True, course__public=True, course__map__published=True)


def with_places(queryset):
    faster = (
        public_results()
        .filter(course_id=OuterRef("course_id"), time__lt=OuterRef("time"))
        .order_by()
        .values("course_id")
        .annotate(n=Count("pk"))
        .values("n")
    )
    return queryset.annotate(
        result_date=Coalesce(TruncDate("finished_at"), "course__date"),
        ranking=Coalesce(
            "place",
            Case(
                When(
                    public=True,
                    course__public=True,
                    course__map__published=True,
                    then=Coalesce(faster, Value(0)) + 1,
                ),
                output_field=IntegerField(),
            ),
            output_field=IntegerField(),
        ),
    )


def account_data(user):
    results = (
        with_places(Result.objects.filter(user=user))
        .select_related("course__map")
        .order_by("-result_date", "-finished_at", "-pk")
    )
    totals = results.aggregate(total=Sum("time"), best=Min("time"))
    return {
        "results": results,
        "count": results.count(),
        "total": totals["total"],
        "best": totals["best"],
        "podiums": results.filter(ranking__range=(1, 3)).count(),
    }


def file_available(field):
    """Legacy dumps may reference media that has not been restored yet."""
    try:
        return bool(field and field.storage.exists(field.name))
    except OSError:
        return False


def open_download(field):
    if not field:
        raise Http404
    try:
        return FileResponse(
            field.open("rb"),
            as_attachment=True,
            filename=Path(field.name).name,
            content_type="application/octet-stream",
        )
    except OSError as exc:
        raise Http404 from exc
