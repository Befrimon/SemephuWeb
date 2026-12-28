from django.views.generic import ListView
from wagtail.models import Site

from .models import Article


def published_news(request):
    site = Site.find_for_request(request)
    if not site:
        return Article.objects.none()
    return (
        Article.objects.child_of(site.root_page)
        .live()
        .public()
        .select_related("cover")
        .order_by("-first_published_at", "-pk")
    )


class NewsList(ListView):
    template_name = "news/list.html"
    context_object_name = "articles"
    paginate_by = 9

    def get_queryset(self):
        return published_news(self.request)
