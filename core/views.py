from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.dateparse import parse_date
from django.views.generic import DetailView, FormView, ListView

from .forms import RegisterForm
from .models import Course, Map, Result


# ---------- Банк карт ----------

class MapList(ListView):
    model = Map
    template_name = "core/maps.html"
    context_object_name = "maps"
    paginate_by = 12

    def get_queryset(self):
        qs = Map.objects.all()
        q = self.request.GET.get("q", "").strip()
        year = self.request.GET.get("year", "").strip()
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(location__icontains=q) | Q(author__icontains=q))
        if len(year) <= 4 and year.isdecimal() and int(year) > 0:
            qs = qs.filter(date_added__year=int(year))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["year"] = self.request.GET.get("year", "").strip()
        ctx["years"] = Map.objects.dates("date_added", "year", order="DESC")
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
    model = Map
    template_name = "core/map_detail.html"
    context_object_name = "map_item"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["yandex_url"] = yandex_link(self.object.coordinates)
        return ctx


# ---------- Рекорды ----------

SORTS = {
    "course": "course__name",
    "name": "user__user_name",
    "time": "time",
    "category": "course__category",
    "date": "course__date",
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
        qs = (Result.objects.filter(public=True, course__public=True)
              .select_related("user", "course", "course__map"))
        if p["course"]:
            qs = qs.filter(course__name=p["course"])
        if p["category"]:
            qs = qs.filter(course__category=p["category"])
        if p["map"]:
            qs = qs.filter(course__map_id=int(p["map"]))
        if p["q"]:
            qs = qs.filter(user__user_name__icontains=p["q"])
        if p["date_from"]:
            qs = qs.filter(course__date__gte=p["date_from"])
        if p["date_to"]:
            qs = qs.filter(course__date__lte=p["date_to"])

        if p["sort"]:
            prefix = "-" if p["dir"] == "desc" else ""
            field = prefix + SORTS[p["sort"]]
            ordering = [field] if p["sort"] == "time" else [field, "time"]
        else:
            ordering = ["-course__date", "course__name", "course__category", "time"]
        return qs.order_by(*ordering)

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
                "filtered": filtered[key],
            }

        public_courses = Course.objects.filter(public=True)
        ctx.update({
            "cols": cols,
            "has_filters": any(filtered.values()),
            "sort": p["sort"],
            "sort_dir": p["dir"] if p["sort"] else "",
            "f_course": p["course"],
            "f_category": p["category"],
            "f_q": p["q"],
            "f_map": p["map"],
            "f_map_name": (Map.objects.filter(pk=p["map"]).values_list("name", flat=True).first()
                           if p["map"] else ""),
            "f_date_from": p["date_from"].isoformat() if p["date_from"] else "",
            "f_date_to": p["date_to"].isoformat() if p["date_to"] else "",
            "course_names": public_courses.order_by("name").values_list("name", flat=True).distinct(),
            "categories": public_courses.order_by("category").values_list("category", flat=True).distinct(),
            "map_choices": Map.objects.filter(courses__public=True).distinct().order_by("name"),
        })
        return ctx


# ---------- Профиль и регистрация ----------

class ProfileView(LoginRequiredMixin, ListView):
    template_name = "core/profile.html"
    context_object_name = "results"
    paginate_by = 25

    def get_queryset(self):
        # все результаты пользователя, в том числе скрытые от общего доступа
        return (Result.objects.filter(user=self.request.user)
                .select_related("course", "course__map")
                .order_by("-course__date", "course__name"))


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
        login(self.request, user)   # сразу входим после регистрации
        return super().form_valid(form)