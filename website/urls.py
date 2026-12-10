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
]
