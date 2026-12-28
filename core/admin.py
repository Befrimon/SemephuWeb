import csv
from zoneinfo import ZoneInfo

from django import forms
from django.contrib import admin
from django.http import HttpResponse
from django.utils import timezone

from .models import Course, CoursePoint, Download, Map, Punch, Result, User


class PointsFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        course = self.instance
        if any(self.errors) or not course.public or not course.route_file:
            return
        rows = [
            form.cleaned_data
            for form in self.forms
            if form.cleaned_data and not form.cleaned_data.get("DELETE")
        ]
        if not rows or not course.start or not course.finish or not course.route_image:
            raise forms.ValidationError(
                "Для публикации дистанции нужны старт, финиш, хотя бы один КП и превью для TIFF."
            )
        codes = [course.start_qr, course.finish_qr] + [r.get("qr_id") for r in rows]
        codes = [code for code in codes if code]
        if len(codes) != len(set(codes)):
            raise forms.ValidationError("QR-идентификаторы на одной дистанции должны различаться.")


class CoursePointInline(admin.TabularInline):
    formset = PointsFormSet
    model = CoursePoint
    extra = 0


class UserAdminForm(forms.ModelForm):
    new_password = forms.CharField(
        label="Пароль",
        required=False,
        widget=forms.PasswordInput,
        help_text="При редактировании оставьте пустым, чтобы не менять.",
    )

    class Meta:
        model = User
        fields = ("user_name", "email", "push_hash", "is_active", "is_staff", "is_superuser")


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    form = UserAdminForm
    fields = (
        "user_name",
        "email",
        "new_password",
        "push_hash",
        "is_active",
        "is_staff",
        "is_superuser",
    )
    list_display = ("user_name", "is_active", "is_staff")
    search_fields = ("user_name",)

    def save_model(self, request, obj, form, change):
        password = form.cleaned_data.get("new_password")
        if password:
            obj.set_password(password)  # в БД попадает только хеш
        elif not change:
            obj.set_unusable_password()
        super().save_model(request, obj, form, change)


@admin.register(Map)
class MapAdmin(admin.ModelAdmin):
    list_display = ("name", "location", "author", "date_added", "published")
    list_filter = ("published",)
    search_fields = ("name", "location", "author")


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "map", "public", "creator")
    list_filter = ("public", "category")
    inlines = [CoursePointInline]


@admin.register(Result)
class ResultAdmin(admin.ModelAdmin):
    list_display = ("user", "course", "time", "place", "public")
    list_filter = ("public",)


admin.site.register(Punch)


@admin.register(Download)
class DownloadAdmin(admin.ModelAdmin):
    list_display = ("created_at", "map_id", "course_id", "kind", "extension")
    list_filter = ("kind", "extension", "map_id")
    date_hierarchy = "created_at"
    actions = ["export_csv"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Выгрузить скачивания в CSV", permissions=["view"])
    def export_csv(self, request, queryset):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="downloads.csv"'
        response.write("\ufeff")
        writer = csv.writer(response, delimiter=";")
        writer.writerow(["id", "time_msk", "map_id", "course_id", "kind", "format"])
        for item in queryset.iterator():
            stamp = timezone.localtime(item.created_at, ZoneInfo("Europe/Moscow"))
            writer.writerow(
                [item.pk, stamp.isoformat(), item.map_id, item.course_id, item.kind, item.extension]
            )
        return response
