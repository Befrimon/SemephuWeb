"""A synthetic site plan. One pixel coordinate system drives GPS data and both drawings."""

from datetime import date, timedelta
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from PIL import Image, ImageDraw, ImageFont
from wagtail.models import Site

from core.models import Course, CoursePoint, Map, Result, User
from news.models import Article

START, FINISH = (135, 470), (690, 480)
ROUTES = [[(160, 135), (505, 180), (645, 320)], [(110, 245), (370, 120), (670, 155), (470, 400)]]


def gps(position):
    x, y = position
    return {"lat": round(59 - y / 100000, 6), "lon": round(30 + x / 100000, 6)}


def diagram(fmt, points=None):
    image = Image.new("RGB", (800, 600), "#f7f3db")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=21)
    draw.rectangle((45, 70, 760, 550), fill="#cbe5ae", outline="#699355", width=3)
    draw.rounded_rectangle((175, 140, 610, 455), radius=95, fill="#e9cf76", outline="white", width=18)
    draw.rectangle((258, 205, 450, 370), fill="#b6b5b3", outline="black", width=3)
    draw.text((290, 270), "SCHOOL", fill="black", font=font)
    draw.text(
        (45, 24), "DEMO 385   /   SYNTHETIC DATA   /   NOT FOR NAVIGATION", fill="#1b2a22", font=font
    )
    if points:
        color = "#a3105f"
        draw.line([START, *points, FINISH], fill=color, width=3)
        draw.polygon([(135, 440), (109, 485), (161, 485)], outline=color, width=4)
        for i, pt in enumerate(points, 1):
            draw.circle(pt, 22, outline=color, width=4)
            draw.text((pt[0] + 25, pt[1] - 33), str(i), font=font, fill=color)
        for r in (18, 25):
            draw.circle(FINISH, r, outline=color, width=3)
    out = BytesIO()
    image.save(out, format=fmt)
    return ContentFile(out.getvalue(), name=f"demo385.{fmt.lower()}")


class Command(BaseCommand):
    help = "Создать учебный набор в отдельной локальной базе"

    @transaction.atomic
    def handle(self, **options):
        if not settings.DEBUG or settings.DATABASES["default"]["NAME"] != "semephu_demo_385":
            raise CommandError("Только для config.demo и отдельной демонстрационной БД.")
        if Map.objects.exists():
            raise CommandError("Демонстрационная база уже заполнена.")
        item = Map.objects.create(
            name="Школа № 385 · ДЕМО",
            location="Учебная схема",
            author="Демонстрационный набор",
            notes="Вымышленные координаты. Не используйте эту схему на местности.",
            file=diagram("TIFF"),
            compr_file=diagram("JPEG"),
            published=True,
            coordinates=[gps(pt) for pt in [(0, 0), (800, 0), (800, 600), (0, 600)]],
        )
        for n, points in enumerate(ROUTES, 1):
            course = Course.objects.create(
                map=item,
                name=f"Учебная дистанция {n}",
                date=date(2026, 10, 1),
                category="Открытая",
                public=True,
                start=gps(START),
                finish=gps(FINISH),
                start_qr=f"demo-{n}-start",
                finish_qr=f"demo-{n}-finish",
                route_file=diagram("PNG", points),
            )
            for i, pt in enumerate(points, 1):
                CoursePoint.objects.create(
                    course=course, number=i, coordinates=gps(pt), qr_id=f"demo-{n}-{i}"
                )
            for i in range(1, 4):
                user, _ = User.objects.get_or_create(
                    user_name=f"Участник {i} · ДЕМО", defaults={"password": "!"}
                )
                Result.objects.create(
                    course=course, user=user, time=timedelta(seconds=600 * n + i * 43), public=True
                )
        article = Article(
            title="Две учебные дистанции · ДЕМО",
            slug="demo-385",
            live=False,
            summary="Как проверить загрузку карты школы № 385 и сравнить варианты маршрута.",
            body="<p>Откройте банк карт, найдите школу № 385 и выберите вариант с тремя или четырьмя КП. "
            "Схема создана для проверки приложения. Не используйте её для навигации.</p>",
        )
        Site.objects.get(is_default_site=True).root_page.add_child(instance=article)
        article.save_revision().publish()
        self.stdout.write("Демонстрационный набор готов.")
