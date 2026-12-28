from datetime import timedelta
from io import StringIO
from tempfile import TemporaryDirectory
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase
from openpyxl import Workbook

from .models import Course, Map, Result, User


class ProtocolTests(TestCase):
    def setUp(self):
        Map.objects.create(name="Парк", file="park.tif", compr_file="park.jpg")
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "protocol.xlsx"
        workbook = Workbook()
        participants = workbook.active
        participants.title = "Участники"
        participants.append(["Иванов", "Иван", "M12"])
        participants.append(["Петров", "Пётр", "М12"])
        results = workbook.create_sheet("Результаты")
        results.append(["Группа", "Фамилия", "Имя", "Статус", "Место",
                        "Результат (мс)", "Отставание (мс)"])
        results.append(["М12", "Иванов", "Иван", 1, 2, 67000, 5000])
        results.append(["М12", "Петров", "Пётр", 4, None, None, None])
        workbook.save(self.path)

    def run_import(self, *flags):
        call_command("import_protocol", str(self.path), "--map", "Парк",
                     "--name", "Старт", "--date", "2026-10-01", *flags, stdout=StringIO())

    def test_dry_run(self):
        self.run_import("--dry-run")
        self.assertFalse(User.objects.exists())
        self.assertFalse(Course.objects.exists())
        self.assertFalse(Result.objects.exists())

    def test_repeat_import_and_profile(self):
        self.run_import()
        self.run_import()
        self.assertEqual(User.objects.count(), 2)
        self.assertEqual(Course.objects.get().leader_time, timedelta(seconds=62))
        result = Result.objects.get()
        self.assertEqual(result.time, timedelta(seconds=67))
        self.client.force_login(result.user)
        self.assertContains(self.client.get("/profile/"), "01:02")
        self.assertFalse(self.client.get("/records/").context["results"])


class SiteTests(TestCase):
    def test_invalid_filters(self):
        for path in ("/maps/?year=99999", "/maps/?year=0", "/records/?map=²"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_registration(self):
        password = "example-test-pw-458"
        response = self.client.post("/accounts/register/", {
            "user_name": "Спортсмен", "email": "athlete@example.org", "password1": password, "password2": password,
        })
        self.assertRedirects(response, "/profile/")
