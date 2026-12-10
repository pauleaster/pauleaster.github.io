from django.templatetags.static import static
from django.urls import path
from django.views.generic.base import RedirectView

from website import views

app_name = "website"

urlpatterns = [
    path(
        "main.css",
        RedirectView.as_view(url=static("main.css"), permanent=True),
        name="legacy-main-css",
    ),
    path(
        "favicon.ico",
        RedirectView.as_view(url=static("favicon.ico"), permanent=True),
        name="legacy-favicon",
    ),
    path("", views.home, name="home"),
    path("page/1/", views.pagination_redirect, name="first-page"),
    path(
        "appdev/",
        views.content_page,
        {"slug": "appdev"},
        name="appdev",
    ),
    path(
        "astrophysics/",
        views.content_page,
        {"slug": "astrophysics"},
        name="astrophysics",
    ),
    path(
        "datascience/",
        views.content_page,
        {"slug": "datascience"},
        name="datascience",
    ),
    path(
        "webdevelopment/",
        views.content_page,
        {"slug": "webdevelopment"},
        name="webdevelopment",
    ),
    path(
        "documentation/",
        views.content_page,
        {"slug": "documentation"},
        name="documentation",
    ),
    path("contact/", views.contact, name="contact"),
]
