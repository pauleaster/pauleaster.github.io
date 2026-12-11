from collections.abc import AsyncIterable
from pathlib import Path

import pytest
from django.core.management import call_command
from django.http import HttpResponse, StreamingHttpResponse
from django.templatetags.static import static
from django.test import Client
from django.test.client import ClientHandler
from pytest_django.fixtures import Settings


@pytest.fixture
def production_client(tmp_path: Path, settings: Settings) -> Client:
    settings.DEBUG = False
    settings.STATIC_ROOT = tmp_path
    settings.WHITENOISE_AUTOREFRESH = False
    settings.WHITENOISE_USE_FINDERS = False
    call_command("collectstatic", "--noinput", "--clear", verbosity=0)

    client = Client()
    client.handler = ClientHandler(enforce_csrf_checks=False)
    return client


def _read_body(response: HttpResponse | StreamingHttpResponse) -> bytes:
    try:
        if isinstance(response, StreamingHttpResponse):
            content = response.streaming_content
            if isinstance(content, AsyncIterable):
                raise TypeError("Expected synchronous streaming content.")
            return b"".join(content)
        return response.content
    finally:
        response.close()


def test_production_middleware_delivers_css_icon_images_and_video(
    production_client: Client,
) -> None:
    assets = (
        ("main.css", "text/css"),
        ("favicon.ico", "image/vnd.microsoft.icon"),
        ("BWPrimaryFrequency2sigma.jpg", "image/jpeg"),
        ("rns_rust_version.mp4", "video/mp4"),
        ("rns_rust_version.mov", "video/quicktime"),
    )

    for asset, expected_type in assets:
        response = production_client.get(
            static(asset),
            HTTP_HOST="localhost",
            HTTP_ACCEPT_ENCODING="identity",
        )

        assert response.status_code == 200
        assert response["Content-Type"].startswith(expected_type)
        assert _read_body(response)


def test_production_middleware_serves_video_byte_ranges(
    production_client: Client,
    settings: Settings,
) -> None:
    asset = "rns_rust_version.mp4"
    response = production_client.get(
        static(asset),
        HTTP_HOST="localhost",
        HTTP_ACCEPT_ENCODING="identity",
        HTTP_RANGE="bytes=0-15",
    )
    expected_file = Path(settings.BASE_DIR) / "static" / asset
    expected_body = expected_file.read_bytes()[:16]

    assert response.status_code == 206
    assert response["Content-Range"] == (
        f"bytes 0-15/{expected_file.stat().st_size}"
    )
    assert _read_body(response) == expected_body


def test_production_middleware_sets_cache_headers_and_404_for_missing_files(
    production_client: Client,
) -> None:
    response = production_client.get(
        static("main.css"),
        HTTP_HOST="localhost",
        HTTP_ACCEPT_ENCODING="identity",
    )
    missing = production_client.get(
        static("missing-production-asset.css"),
        HTTP_HOST="localhost",
    )

    assert "max-age=60" in response["Cache-Control"]
    assert missing.status_code == 404


@pytest.mark.parametrize(
    ("legacy_path", "asset", "expected_type"),
    (
        ("/main.css", "main.css", "text/css"),
        ("/favicon.ico", "favicon.ico", "image/vnd.microsoft.icon"),
    ),
)
def test_legacy_asset_redirects_resolve_through_production_middleware(
    production_client: Client,
    legacy_path: str,
    asset: str,
    expected_type: str,
) -> None:
    response = production_client.get(
        legacy_path,
        HTTP_HOST="localhost",
        follow=True,
    )

    assert response.redirect_chain == [(static(asset), 301)]
    assert response.status_code == 200
    assert response["Content-Type"].startswith(expected_type)
    assert _read_body(response)
