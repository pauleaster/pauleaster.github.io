from django.apps import apps
from django.conf import settings
from django.template.loader import render_to_string
from django.test import Client
from django.urls import reverse


def test_django_initializes() -> None:
    assert apps.ready
    assert apps.is_installed("website")


def test_root_route_returns_200() -> None:
    response = Client().get(reverse("website:home"), HTTP_HOST="localhost")

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")
    assert b"Paul Easter's website" in response.content


def test_jinja2_backend_renders_template() -> None:
    rendered = render_to_string(
        "django_smoke.html",
        {"message": "Jinja2 backend works."},
        using="jinja2",
    )

    assert rendered.strip() == "Jinja2 backend works."


def test_application_does_not_configure_a_database() -> None:
    database_configs = settings.DATABASES.values()
    assert all(
        config["ENGINE"] == "django.db.backends.dummy" for config in database_configs
    )
    assert "django.contrib.admin" not in settings.INSTALLED_APPS
    assert "django.contrib.sessions" not in settings.INSTALLED_APPS
