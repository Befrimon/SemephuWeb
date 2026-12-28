from django.urls import path
from django.views.generic import TemplateView

from . import api
from .views import (
    HomeView,
    MapDetail,
    MapList,
    ProfileView,
    RecordsView,
    RegisterView,
    download,
)


def page(name):
    return TemplateView.as_view(template_name=f"core/{name}.html")


urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("about/", page("about"), name="about"),
    path("maps/", MapList.as_view(), name="maps"),
    path("maps/<int:pk>/", MapDetail.as_view(), name="map_detail"),
    path("rules/", page("rules"), name="rules"),
    path("records/", RecordsView.as_view(), name="records"),
    path("contacts/", page("contacts"), name="contacts"),
    path("profile/", ProfileView.as_view(), name="profile"),
    path("accounts/register/", RegisterView.as_view(), name="register"),
]

urlpatterns += [
    path("maps/<int:pk>/download/", download, name="download"),
    path("maps/<int:pk>/download/<int:course_id>/", download, name="download-route"),
    path("api/v1/session/", api.session),
    path("api/v1/register/", api.register),
    path("api/v1/records/", api.records),
    path("api/v1/login/", api.sign_in),
    path("api/v1/logout/", api.sign_out),
    path("api/v1/maps/", api.maps),
    path("api/v1/maps/<int:pk>/file/", api.map_file, name="api-map-file"),
    path("api/v1/maps/<int:pk>/courses/", api.courses, name="api-courses"),
    path("api/v1/courses/<int:pk>/", api.course_detail),
    path("api/v1/courses/<int:pk>/file/", api.course_file, name="api-course-file"),
    path("api/v1/results/", api.submit),
    path("api/v1/profile/", api.profile),
]
