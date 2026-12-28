from pathlib import Path
from uuid import UUID, uuid4

from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, F, Q
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, FormView, ListView, TemplateView
from wagtail.models import Site

from news.views import published_news

from .catalog import (
    account_data,
    open_download,
    public_results,
    public_routes,
    published_maps,
    with_places,
)
from .forms import RegisterForm
from .models import Course, Download


class HomeView(TemplateView):
    template_name = "core/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if self.request.user.has_perm("wagtailadmin.access_admin"):
            site = Site.find_for_request(self.request)
            if site:
                ctx["news_root"] = site.root_page_id
        ctx["articles"] = published_news(self.request)[:3]
        ctx["maps"] = published_maps().order_by("-date_added", "-pk")[:3]
        ctx["events"] = (
            with_places(public_results())
            .values("result_date", name=F("course__name"), map_id=F("course__map_id"),
                    location=F("course__map__name"))
            .annotate(participants=Count("user_id", distinct=True))
            .order_by("-result_date", "name", "map_id")[:3]
        )
        return ctx


# ---------- Банк карт ----------


class MapList(ListView):
    template_name = "core/maps.html"
    context_object_name = "maps"
    paginate_by = 12

    def get_queryset(self):
        qs = published_maps()
        q = self.request.GET.get("q", "").strip()
        year = self.request.GET.get("year", "").strip()
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(location__icontains=q) | Q(author__icontains=q))
        if len(year) <= 4 and year.isdecimal() and int(year) > 0:
            qs = qs.filter(date_added__year=int(year))
        return qs.order_by("-date_added", "-pk")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["year"] = self.request.GET.get("year", "").strip()
        ctx["years"] = published_maps().dates("date_added", "year", order="DESC")
        return ctx


def yandex_link(coordinates):
    """Ссылка на Яндекс.Карты с центром по границам карты. Границы — список {"lat":..,"lon":..}."""
    try:
        lats = [float(p["lat"]) for p in coordinates]
        lons = [float(p["lon"]) for p in coordinates]
    except (TypeError, KeyError, ValueError):
        return ""
    if not lats:
        return ""
    lat = (min(lats) + max(lats)) / 2
    lon = (min(lons) + max(lons)) / 2
    return f"https://yandex.ru/maps/?ll={lon:.6f}%2C{lat:.6f}&z=14&pt={lon:.6f},{lat:.6f}"


class MapDetail(DetailView):
    queryset = published_maps()
    template_name = "core/map_detail.html"
    context_object_name = "map_item"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["routes"] = public_routes().filter(map=self.object).prefetch_related("points")
        ctx["yandex_url"] = yandex_link(self.object.coordinates)
        try:
            ctx["file_size"] = self.object.file.size if self.object.file else None
        except OSError:
            ctx["file_size"] = None
        return ctx


# ---------- Рекорды ----------

SORTS = {
    "course": "course__name",
    "name": "user__user_name",
    "time": "time",
    "category": "course__category",
    "date": "result_date",
    "map": "course__map__name",
}
LABELS = {
    "course": "Соревнование",
    "name": "Имя",
    "time": "Результат",
    "category": "Группа",
    "date": "Дата",
    "map": "Карта",
}


def _date(value):
    try:
        return parse_date(value)
    except ValueError:
        return None


class RecordsView(ListView):
    template_name = "core/records.html"
    context_object_name = "results"
    paginate_by = 25

    def get_queryset(self):
        g = self.request.GET
        map_id = g.get("map", "").strip()
        sort = g.get("sort", "")
        self.params = {
            "course": g.get("course", "").strip(),
            "category": g.get("category", "").strip(),
            "q": g.get("q", "").strip(),
            "map": map_id if len(map_id) <= 19 and map_id.isdecimal() else "",
            "date_from": _date(g.get("date_from", "")),
            "date_to": _date(g.get("date_to", "")),
            "sort": sort if sort in SORTS else "",
            "dir": "desc" if g.get("dir") == "desc" else "asc",
        }
        p = self.params

        # в общей таблице — только то, что открыто для всех
        qs = with_places(public_results()).select_related("user", "course", "course__map")
        if p["course"]:
            qs = qs.filter(course__name=p["course"])
        if p["category"]:
            qs = qs.filter(course__category=p["category"])
        if p["map"]:
            qs = qs.filter(course__map_id=int(p["map"]))
        if p["q"]:
            qs = qs.filter(user__user_name__icontains=p["q"])
        if p["date_from"]:
            qs = qs.filter(result_date__gte=p["date_from"])
        if p["date_to"]:
            qs = qs.filter(result_date__lte=p["date_to"])

        if p["sort"]:
            prefix = "-" if p["dir"] == "desc" else ""
            field = prefix + SORTS[p["sort"]]
            ordering = [field] if p["sort"] == "time" else [field, "time"]
        else:
            ordering = ["-result_date", "course__name", "course__category", "time"]
        return qs.order_by(*ordering, "pk")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        p = self.params
        filtered = {
            "course": bool(p["course"]),
            "name": bool(p["q"]),
            "time": False,
            "category": bool(p["category"]),
            "date": bool(p["date_from"] or p["date_to"]),
            "map": bool(p["map"]),
        }
        cols = {}
        for key, label in LABELS.items():
            active = p["sort"] == key
            state = p["dir"] if active else ""
            cols[key] = {
                "label": label,
                "state": state,
                "next_dir": "desc" if state == "asc" else "asc",
                "aria": {"asc": "ascending", "desc": "descending"}.get(state, "none"),
            }

        public_courses = Course.objects.filter(map__published=True, public=True)
        ctx.update(
            {
                "cols": cols,
                "has_filters": any(filtered.values()),
                "sort": p["sort"],
                "sort_dir": p["dir"] if p["sort"] else "",
                "f_course": p["course"],
                "f_category": p["category"],
                "f_q": p["q"],
                "f_map": p["map"],
                "f_map_name": (
                    published_maps().filter(pk=p["map"]).values_list("name", flat=True).first()
                    if p["map"]
                    else ""
                ),
                "f_date_from": p["date_from"].isoformat() if p["date_from"] else "",
                "f_date_to": p["date_to"].isoformat() if p["date_to"] else "",
                "course_names": public_courses.order_by("name")
                .values_list("name", flat=True)
                .distinct(),
                "categories": public_courses.order_by("category")
                .values_list("category", flat=True)
                .distinct(),
                "map_choices": published_maps()
                .filter(courses__public=True)
                .distinct()
                .order_by("name"),
            }
        )
        return ctx


# ---------- Профиль и регистрация ----------


class ProfileView(LoginRequiredMixin, ListView):
    template_name = "core/profile.html"
    context_object_name = "results"
    paginate_by = 25

    def get_queryset(self):
        self.summary = account_data(self.request.user)
        return self.summary.pop("results")

    def get_context_data(self, **kwargs):
        return super().get_context_data(summary=self.summary, **kwargs)


class RegisterView(FormView):
    template_name = "registration/register.html"
    form_class = RegisterForm
    success_url = reverse_lazy("profile")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("profile")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        login(self.request, user)  # сразу входим после регистрации
        return super().form_valid(form)


@require_POST
def download(request, pk, course_id=None):
    item = get_object_or_404(published_maps(), pk=pk)
    field = item.file
    if course_id is not None:
        field = get_object_or_404(public_routes(), pk=course_id, map=item).route_file
    try:
        key = UUID(request.POST["request_id"])
    except (KeyError, ValueError):
        return HttpResponseBadRequest()
    response = open_download(field)
    event, created = Download.objects.get_or_create(
        request_id=key,
        defaults={
            "map_id": pk,
            "course_id": course_id,
            "extension": Path(field.name).suffix[1:].lower(),
            "kind": "route" if course_id else "clean",
        },
    )
    if (event.map_id, event.course_id) != (pk, course_id):
        field.close()
        return HttpResponse(status=409)
    response["X-File-Format"] = event.extension
    response["X-Download-New"] = "1" if created else "0"
    response["X-Download-Next"] = str(uuid4())
    return response
