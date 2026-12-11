import pytest
from django.test import Client, RequestFactory, override_settings

from siteproject.settings import trusted_proxy_ssl_header


def test_forwarded_protocol_is_trusted_only_when_explicitly_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DJANGO_TRUSTED_PROXY_SSL_HEADER", raising=False)
    assert trusted_proxy_ssl_header() is None

    monkeypatch.setenv("DJANGO_TRUSTED_PROXY_SSL_HEADER", "true")
    assert trusted_proxy_ssl_header() == ("HTTP_X_FORWARDED_PROTO", "https")

    request = RequestFactory().get("/", HTTP_X_FORWARDED_PROTO="https")
    with override_settings(SECURE_PROXY_SSL_HEADER=None):
        assert not request.is_secure()
    with override_settings(
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https")
    ):
        assert request.is_secure()


@override_settings(
    SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    SECURE_HSTS_SECONDS=31536000,
    SECURE_HSTS_INCLUDE_SUBDOMAINS=False,
    SECURE_HSTS_PRELOAD=False,
)
def test_forwarded_https_response_has_production_hsts_header() -> None:
    response = Client().get(
        "/",
        HTTP_HOST="localhost",
        HTTP_X_FORWARDED_PROTO="https",
    )

    assert response.status_code == 200
    assert response["Strict-Transport-Security"] == "max-age=31536000"


@override_settings(ALLOWED_HOSTS=["allowed.example"])
def test_invalid_host_is_rejected() -> None:
    response = Client(raise_request_exception=False).get(
        "/",
        HTTP_HOST="not-allowed.example",
    )

    assert response.status_code == 400


def test_csrf_middleware_rejects_unsafe_requests_without_a_token() -> None:
    response = Client(enforce_csrf_checks=True).post(
        "/",
        HTTP_HOST="localhost",
    )

    assert response.status_code == 403
