from datetime import timedelta
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.test import Client, TestCase, override_settings
from django.utils.timezone import now

from .management.commands.demo385 import diagram
from .models import Course, CoursePoint, Download, Map, Result, User


class IntegrationTests(TestCase):
    def setUp(self):
        media = TemporaryDirectory()
        self.addCleanup(media.cleanup)
        settings = override_settings(MEDIA_ROOT=media.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.item = Map.objects.create(
            name="Школа № 385", file=diagram("TIFF"), compr_file=diagram("JPEG")
        )
        self.pt = {"lat": 59, "lon": 30}
        for n in range(2):
            self.course = Course.objects.create(
                map=self.item,
                name=f"Вариант {n}",
                start=self.pt,
                finish=self.pt,
                route_file=diagram("PNG"),
                public=True,
                category="М14",
            )
            for k in (2, 1):
                CoursePoint.objects.create(
                    course=self.course, coordinates=self.pt, number=k, qr_id=f"{n}-{k}"
                )
        self.path = f"/maps/{self.item.pk}/"
        self.base = "/api/v1/"
        self.user = User.objects.create_user("Тест", "Example970%$", email="test@example.org")

    def test_public_catalog_and_files(self):
        self.assertContains(self.client.get("/maps/?q=385"), self.item.name)
        self.assertContains(self.client.get(self.path), "Вариант", count=4)
        item = self.client.get(self.base + "maps/?q=385").json()["maps"][0]
        routes = self.client.get(item["courses"]).json()["courses"]
        self.assertEqual(len(routes), 2)
        self.assertEqual([p["number"] for p in routes[0]["points"]], [1, 2])
        for obj in [item, *routes]:
            response = self.client.get(obj["file"]["url"])
            self.assertTrue(b"".join(response.streaming_content))
        self.assertFalse(Download.objects.exists())
        self.course.public = False
        self.course.save()
        self.assertEqual(self.client.get(routes[-1]["file"]["url"]).status_code, 404)
        self.item.published = False
        self.item.save()
        for path in (self.path, item["file"]["url"], item["courses"], routes[0]["file"]["url"]):
            self.assertEqual(self.client.get(path).status_code, 404)

    def test_count_once(self):
        self.client.get(self.path)
        self.assertFalse(Download.objects.exists())
        for tail in ("", f"{self.course.pk}/"):
            key = str(uuid4())
            for flag in ["1", "0"]:
                r = self.client.post(self.path + "download/" + tail, {"request_id": key})
                self.assertTrue(b"".join(r.streaming_content))
                self.assertEqual(r["X-Download-New"], flag)
        self.assertCountEqual(Download.objects.values_list("kind", flat=True), ["clean", "route"])
        self.assertEqual(self.client.get(self.path + "download/").status_code, 405)

    def test_offline_retry_account_isolation_and_logout(self):
        c = Client(enforce_csrf_checks=True)

        def post(url, data):
            return c.post(
                self.base + url + "/", data, content_type="application/json", HTTP_X_CSRFTOKEN=token
            )

        token = c.get(self.base + "session/").json()["csrf"]
        token = post("login", {"email": self.user.email, "password": "Example970%$"}).json()["csrf"]
        payload = {
            "course_id": self.course.pk,
            "finished_at": (now() - timedelta(days=3)).isoformat(),
            "time_ms": 123456,
            "submission_id": str(uuid4()),
        }
        self.assertEqual(post("results", payload).status_code, 201)
        self.assertEqual(post("results", payload).status_code, 200)
        self.assertEqual(post("results", dict(payload, time_ms=123)).status_code, 409)
        self.assertEqual(post("results", dict(payload, user_id=1)).status_code, 400)
        self.assertEqual(c.get(self.base + "profile/").json()["stats"]["count"], 1)
        self.assertContains(c.get("/profile/"), "02:03")
        self.assertFalse(c.get(self.base + "records/").json()["records"])
        self.assertEqual(post("logout", {}).status_code, 200)
        self.assertEqual(c.get(self.base + "profile/").status_code, 401)
        c.force_login(User.objects.create_user("Другой"))
        self.assertEqual(c.get(self.base + "profile/").json()["results"], [])
        self.assertNotContains(c.get("/profile/"), "02:03")

    def test_ranking_and_private_results(self):
        for i in range(3):
            Result.objects.create(
                user=User.objects.create_user(str(i)),
                course=self.course,
                time=timedelta(seconds=i + 10),
                public=i > 0,
            )
        records = self.client.get(self.base + "records/").json()["records"]
        self.assertEqual([row["place"] for row in records], [1, 2])
        self.assertContains(self.client.get("/records/?q=2"), "2 место")

    @override_settings(DEBUG=False, YANDEX_METRIKA_ID="123456")
    def test_metrika_and_export(self):
        page = self.client.get(self.path)
        self.assertContains(page, 'ym(123456, "init"', count=1)
        self.assertContains(page, 'data-counter="123456"', count=3)
        r = self.client.post(self.path + "download/", {"request_id": str(uuid4())})
        self.assertTrue(b"".join(r.streaming_content))
        self.client.force_login(User.objects.create_superuser("Отчёт"))
        response = self.client.post(
            "/admin/core/download/",
            {
                "action": "export_csv",
                "_selected_action": str(Download.objects.get().pk),
            },
        )
        self.assertContains(response, ";clean;tiff")
        self.assertNotContains(response, self.user.email)

    def test_registration_and_csrf(self):
        c = Client(enforce_csrf_checks=True)
        data = {
            "user_name": "Тренер",
            "email": "coach@example.org",
            "password1": "Secure&94201",
            "password2": "Secure&94201",
        }
        url = self.base + "register/"
        self.assertEqual(c.post(url, data, content_type="application/json").status_code, 403)
        token = c.get(self.base + "session/").json()["csrf"]
        response = c.post(url, data, content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201)
        self.assertContains(c.get("/profile/"), "Тренер")
        self.assertEqual(self.client.post(url, data, content_type="application/json").status_code, 400)

    def test_update_route_and_hide_incomplete_course(self):
        from django.forms.models import inlineformset_factory
        from .admin import PointsFormSet

        formset = inlineformset_factory(
            Course, CoursePoint, formset=PointsFormSet, fields=['number', 'coordinates', 'radius', 'qr_id'],
        )
        data = {'points-TOTAL_FORMS': '0', 'points-INITIAL_FORMS': '0'}
        self.assertFalse(formset(data, instance=self.course).is_valid())
        original = self.course.pk
        self.course.name = 'Обновлённая дистанция'
        self.course.route_file = diagram('PNG')
        self.course.save()
        api = self.client.get(f'/api/v1/courses/{original}/').json()
        self.assertEqual(api['name'], self.course.name)
        self.assertEqual(api['map_id'], self.item.pk)
        self.assertContains(self.client.get(self.path), self.course.name)

    def test_footer_contacts_and_events(self):
        Result.objects.create(course=self.course, user=self.user, time=timedelta(seconds=30), public=True)
        home = self.client.get('/')
        self.assertContains(home, 'https://fondpotanin.ru/')
        self.assertContains(home, self.course.name)
        self.assertNotContains(home, 'Добавить новость')
        contacts = self.client.get('/contacts/')
        self.assertContains(contacts, 'https://cdutt.kirov.spb.ru/')
        self.assertContains(contacts, 'mailto:svetlanov.konstantin@yandex.ru')
        self.assertContains(contacts, 'tel:+79217914463')

    def test_legacy_map_without_media(self):
        for field in (self.item.file, self.item.compr_file):
            field.storage.delete(field.name)
        entry = self.client.get(self.base+'maps/').json()['maps'][0]
        self.assertIsNone(entry['file'])
        self.assertIsNone(entry['preview'])
        self.assertNotContains(self.client.get('/maps/'), self.item.compr_file.url)
        self.assertContains(self.client.get(self.path), 'Превью пока недоступно')
        response = self.client.post(self.path+'download/', {'request_id': str(uuid4())})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Download.objects.exists())
