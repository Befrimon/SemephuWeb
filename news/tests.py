from django.test import TestCase
from django.urls import reverse
from wagtail.models import Site

from core.models import User

from .models import Article


class NewsTests(TestCase):
    def setUp(self):
        self.root = Site.objects.get(is_default_site=True).root_page
        self.editor = User.objects.create_superuser(
            "Редактор", "example12345", email="editor@example.org"
        )

    def test_editor(self):
        self.assertTrue(Article.can_create_at(self.root))
        self.assertEqual(self.client.get("/cms/").status_code, 302)
        self.client.force_login(self.editor)
        self.assertContains(self.client.get("/"), "Добавить новость")
        for url in (
            "/cms/",
            reverse("wagtailadmin_pages:add", args=["news", "article", self.root.pk]),
            "/cms/users/",
            "/admin/core/course/add/",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url, follow=True).status_code, 200)

    def test_draft_publication_and_unpublishing(self):
        page = Article(
            title="Первый старт",
            slug="first",
            summary="На площадке",
            body="<p>Встречаемся у школы</p>",
            live=False,
        )
        self.root.add_child(instance=page)
        revision = page.save_revision(user=self.editor)
        self.assertNotContains(self.client.get("/"), page.title)
        self.assertEqual(self.client.get("/news/first/").status_code, 404)
        revision.publish(user=self.editor)
        for path in ("/", "/news/"):
            self.assertContains(self.client.get(path), "/news/first/")
        self.assertContains(self.client.get("/news/first/"), "Встречаемся")
        page.refresh_from_db()
        page.unpublish()
        self.assertNotContains(self.client.get("/"), page.title)
        self.assertEqual(self.client.get("/news/first/").status_code, 404)
