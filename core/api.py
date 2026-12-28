"""Mobile API v1. Session cookies and CSRF use the same Django backend as the site."""

import json
from datetime import timedelta
from functools import wraps
from pathlib import Path
from uuid import UUID

from django.contrib.auth import authenticate, login, logout
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.dateparse import parse_datetime
from django.utils.timezone import is_aware, localdate, now
from django.views.decorators.cache import never_cache

from .catalog import (
    account_data,
    file_available,
    open_download,
    public_results,
    public_routes,
    published_maps,
    with_places,
)
from .forms import RegisterForm


def error(code, status):
    return JsonResponse({"error": code}, status=status)


def endpoint(method="GET", private=False):
    def decorate(view):
        @never_cache
        @wraps(view)
        def wrapper(request, **kwargs):
            if request.method != method:
                response = error("method_not_allowed", 405)
                response["Allow"] = method
                return response
            if private and not request.user.is_authenticated:
                return error("login_required", 401)
            if method == "POST" and request.body:
                if request.content_type != "application/json":
                    return error("expected_json", 415)
                try:
                    data = json.loads(request.body)
                except (ValueError, UnicodeError, RecursionError):
                    return error("invalid_json", 400)
                if not isinstance(data, dict):
                    return error("invalid_json", 400)
                kwargs["data"] = data
            elif method == "POST":
                kwargs["data"] = {}
            try:
                return view(request, **kwargs)
            except Http404:
                return error("not_found", 404)

        return wrapper

    return decorate


@endpoint()
def session(request):
    return JsonResponse({"csrf": get_token(request), "authenticated": request.user.is_authenticated})


@endpoint("POST")
def sign_in(request, data):
    name, password = data.get("user_name") or data.get("email"), data.get("password")
    if not all(isinstance(v, str) and v and "\0" not in v for v in (name, password)):
        return error("missing_credentials", 400)
    user = authenticate(request, username=name, password=password)
    if not user:
        return error("invalid_credentials", 401)
    login(request, user)
    return JsonResponse({"user_id": user.pk, "csrf": get_token(request)})


@endpoint("POST", private=True)
def sign_out(request, data):
    logout(request)
    return JsonResponse({"authenticated": False})


def file_info(field, view, pk):
    if not file_available(field):
        return None
    return {"url": reverse(view, args=[pk]), "format": Path(field.name).suffix[1:].lower()}


def map_data(item):
    return {
        "id": item.pk,
        "name": item.name,
        "location": item.location,
        "bounds": item.coordinates,
        "description": item.notes,
        "updated_at": item.updated_at,
        "author": item.author,
        "date": item.date_added,
        "preview": item.compr_file.url if file_available(item.compr_file) else None,
        "file": file_info(item.file, "api-map-file", item.pk),
        "courses": reverse("api-courses", args=[item.pk]),
    }


@endpoint()
def maps(request):
    items = published_maps().order_by("pk")
    q = request.GET.get("q", "").strip()
    if q:
        items = items.filter(name__icontains=q)
    return JsonResponse({"maps": [map_data(item) for item in items]})


@endpoint()
def map_file(request, pk):
    return open_download(get_object_or_404(published_maps(), pk=pk).file)


def checkpoint(position, radius, qr_id):
    return {"lat": position["lat"], "lon": position["lon"], "radius_m": radius, "qr_id": qr_id or None}


def course_data(course):
    return {
        "id": course.pk,
        "map_id": course.map_id,
        "name": course.name,
        "category": course.category,
        "date": course.date,
        "ordered": course.ordered,
        "file": file_info(course.route_file, "api-course-file", course.pk),
        "start": checkpoint(course.start, course.start_radius, course.start_qr),
        "finish": checkpoint(course.finish, course.finish_radius, course.finish_qr),
        "points": [
            {
                "id": p.pk,
                "number": p.number,
                "qr_image": p.QR.url if file_available(p.QR) else None,
                **checkpoint(p.coordinates, p.radius, p.qr_id),
            }
            for p in course.points.all()
        ],
    }


@endpoint()
def courses(request, pk):
    get_object_or_404(published_maps(), pk=pk)
    routes = public_routes().filter(map_id=pk).prefetch_related("points")
    return JsonResponse({"courses": [course_data(c) for c in routes]})


@endpoint()
def course_detail(request, pk):
    return JsonResponse(course_data(get_object_or_404(public_routes(), pk=pk)))


@endpoint()
def course_file(request, pk):
    return open_download(get_object_or_404(public_routes(), pk=pk).route_file)


def ms(value):
    return value // timedelta(milliseconds=1) if value is not None else None


def result_data(r):
    return {
        "id": r.pk,
        "submission_id": r.submission_id,
        "course_id": r.course_id,
        "course": r.course.name,
        "category": r.course.category,
        "map_id": r.course.map_id,
        "map": r.course.map.name,
        "date": localdate(r.finished_at) if r.finished_at else r.course.date,
        "finished_at": r.finished_at,
        "time_ms": ms(r.time),
        "place": getattr(r, "ranking", r.place),
        "leader_ms": ms(r.course.leader_time),
        "public": r.public and r.course.public and r.course.map.published,
    }


@endpoint("POST", private=True)
def submit(request, data):
    try:
        attempt = UUID(str(data["submission_id"]))
        finished = parse_datetime(str(data["finished_at"]))
        duration, course_id = data["time_ms"], data["course_id"]
        if finished and is_aware(finished):
            localdate(finished)
    except (ValueError, KeyError, OverflowError):
        return error("invalid_result", 400)
    if (
        type(duration) is not int
        or not 0 < duration <= 2**63 - 1
        or type(course_id) is not int
        or not 0 < course_id < 2**63
        or not finished
        or not is_aware(finished)
        or finished > now() + timedelta(minutes=5)
        or set(data) != {"submission_id", "course_id", "time_ms", "finished_at"}
    ):
        return error("invalid_result", 400)
    elapsed = timedelta(milliseconds=duration)
    attempts = request.user.results
    result = attempts.filter(submission_id=attempt).first()
    created = False
    if result is None:
        course = get_object_or_404(public_routes(), pk=course_id)
        result, created = attempts.get_or_create(
            submission_id=attempt, defaults={"course": course, "time": elapsed, "finished_at": finished}
        )
    if (result.course_id, result.time, result.finished_at) != (course_id, elapsed, finished):
        return error("submission_conflict", 409)
    result = with_places(request.user.results.all()).select_related("course__map").get(pk=result.pk)
    return JsonResponse(result_data(result), status=201 if created else 200)


@endpoint(private=True)
def profile(request):
    data = account_data(request.user)
    return JsonResponse(
        {
            "user_id": request.user.pk,
            "user_name": request.user.user_name,
            "stats": {
                "count": data["count"],
                "total_ms": ms(data["total"]),
                "best_ms": ms(data["best"]),
            },
            "achievements": {"podiums": data["podiums"]},
            "results": [result_data(r) for r in data["results"]],
        }
    )


@endpoint("POST")
def register(request, data):
    if request.user.is_authenticated:
        return error("already_authenticated", 409)
    fields = {"email", "user_name", "password1", "password2"}
    if set(data) != fields or not all(isinstance(v, str) for v in data.values()):
        return error("invalid_registration", 400)
    form = RegisterForm(data)
    if not form.is_valid():
        return JsonResponse({"errors": form.errors.get_json_data()}, status=400)
    user = form.save()
    login(request, user)
    return JsonResponse({"user_id": user.pk, "csrf": get_token(request)}, status=201)


@endpoint()
def records(request):
    qs = with_places(public_results()).select_related("user", "course__map")
    for param, field in [("map_id", "course__map_id"), ("course_id", "course_id")]:
        if param in request.GET:
            value = request.GET[param]
            if not value.isdecimal() or len(value) > 19 or int(value) >= 2**63:
                return error("invalid_filter", 400)
            qs = qs.filter(**{field: value})
    order = "-result_date" if request.GET.get("sort") == "date" else "time"
    rows = []
    for result in qs.order_by(order, "pk"):
        row = result_data(result)
        del row["submission_id"]
        row["user_name"] = result.user.user_name
        rows.append(row)
    return JsonResponse({"records": rows})
