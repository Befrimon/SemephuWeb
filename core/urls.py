from django.urls import path
from django.views.generic import TemplateView

from .views import MapDetail, MapList, ProfileView, RecordsView, RegisterView


def page(name):
    return TemplateView.as_view(template_name=f"core/{name}.html")


urlpatterns = [
    path("", page("home"), name="home"),
    path("about/", page("about"), name="about"),
    path("maps/", MapList.as_view(), name="maps"),
    path("maps/<int:pk>/", MapDetail.as_view(), name="map_detail"),
    path("rules/", page("rules"), name="rules"),
    path("records/", RecordsView.as_view(), name="records"),
    path("contacts/", page("contacts"), name="contacts"),
    path("profile/", ProfileView.as_view(), name="profile"),
    path("accounts/register/", RegisterView.as_view(), name="register"),
]