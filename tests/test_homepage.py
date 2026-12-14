import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from django.contrib.staticfiles.finders import find
from django.contrib.staticfiles.views import serve as serve_static
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.test import Client, RequestFactory
from django.urls import reverse

from tests.page_facts import PageFacts
from tests.regression_differences import (
    APPROVED_PAGE_TITLES,
    is_removed_baseline_route,
)

CONTRACT_PATH = Path(__file__).parent / "regression" / "baseline-contract.json"
CONTRACT = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
HOME_ROUTE = next(route for route in CONTRACT["routes"] if route["path"] == "/")

def _read_homepage() -> tuple[bytes, PageFacts]:
    response = Client().get(reverse("website:home"), HTTP_HOST="localhost")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")

    parser = PageFacts()
    parser.feed(response.content.decode(response.charset or "utf-8"))
    return response.content, parser


def _resolved_path(href: str) -> str:
    return urlsplit(urljoin("http://testserver/", href)).path


def _expected_django_path(baseline_path: str) -> str:
    if baseline_path != "/" and any(
        route["path"].rstrip("/") == baseline_path for route in CONTRACT["routes"]
    ):
        return f"{baseline_path}/"
    return baseline_path


def test_homepage_matches_baseline_contract() -> None:
    content, page = _read_homepage()
    expected_title = APPROVED_PAGE_TITLES["/"]
    expected_heading = HOME_ROUTE["primary_heading"]
    representative_content = HOME_ROUTE["representative_content"]
    rendered_text = re.sub(r"\s+", " ", " ".join(page.text_parts))

    assert " ".join("".join(page.title_parts).split()) == expected_title
    assert " ".join("".join(page.heading_parts).split()) == expected_heading
    assert representative_content in rendered_text
    assert b"Django foundation is running." not in content


def test_homepage_does_not_render_content_metrics() -> None:
    _, page = _read_homepage()

    assert page.sections == []


def test_homepage_navigation_matches_contract() -> None:
    _, page = _read_homepage()
    rendered_text = re.sub(r"\s+", " ", " ".join(page.text_parts))
    expected_header = CONTRACT["navigation"]["header"]
    expected_cards = [
        item
        for item in CONTRACT["navigation"]["home_cards_in_order"]
        if not is_removed_baseline_route(item["path"])
    ]

    assert [link["label"].strip() for link in page.header_links] == [
        item["text"] for item in expected_header
    ]
    assert [_resolved_path(link["href"]) for link in page.header_links] == [
        _expected_django_path(item["path"]) for item in expected_header
    ]
    assert all(
        "pauleaster.dev" not in link["href"] for link in page.header_links
    )
    assert len(page.cards) == len(expected_cards)
    assert [card["label"].strip() for card in page.cards] == [
        item["text"] for item in expected_cards
    ]
    assert (
        "Django websites and cloud infrastructure on Google Cloud"
        in rendered_text
    )
    assert [_resolved_path(card["href"]) for card in page.cards] == [
        _expected_django_path(item["path"]) for item in expected_cards
    ]
    assert all("pauleaster.dev" not in card["href"] for card in page.cards)


def test_homepage_uses_local_static_assets_and_retains_external_cdn_links() -> None:
    content, page = _read_homepage()
    expected_assets = {
        static("favicon.ico"),
        static("main.css"),
    }

    assert expected_assets.issubset(
        set(page.stylesheets + page.icons + page.scripts)
    )
    assert page.icon_attributes[0]["type"] == "image/vnd.microsoft.icon"
    assert page.header_nav_attributes[0]["aria-label"] == "Primary navigation"
    assert find("favicon.ico")
    assert find("main.css")
    assert find("helpers/dark-light-switcher.js") is None
    assert all("dark-light-switcher.js" not in url for url in page.scripts)
    assert b'id="mode"' not in content
    assert b"dark-light-switcher.js" not in content
    for url in page.stylesheets + page.icons + page.scripts:
        assert "pauleaster.dev" not in url
    assert any(url.startswith("https://cdn.jsdelivr.net/") for url in page.stylesheets)


def test_footer_identifies_the_site_author() -> None:
    _, page = _read_homepage()

    assert " ".join("".join(page.footer_text_parts).split()) == (
        "Website designed by Paul Easter."
    )
    assert [(link["label"].strip(), link["href"]) for link in page.footer_links] == [
        ("Paul Easter", "mailto:Paul.John.Easter@gmail.com")
    ]


def test_homepage_class_attribute_supports_multiple_classes() -> None:
    rendered = render_to_string(
        "index.html",
        {
            "current_route": "website:home",
            "header_items": (),
            "home_url": "/",
            "menu_items": (
                {
                    "url": "/appdev/",
                    "text": "Application Development",
                    "class_name": "first-class second-class",
                    "alt": "Example description",
                },
            ),
            "static": static,
        },
        using="jinja2",
    )
    page = PageFacts()
    page.feed(rendered)

    assert "first-class second-class" in page.paragraph_classes


def test_favicon_static_response_uses_ico_content_type() -> None:
    request = RequestFactory().get(static("favicon.ico"))
    response = serve_static(request, "favicon.ico", insecure=True)

    try:
        assert response.status_code == 200
        assert response["Content-Type"] == "image/vnd.microsoft.icon"
    finally:
        response.close()


def test_legacy_root_asset_urls_redirect_to_configured_static_urls() -> None:
    client = Client()

    for path, asset in (
        ("/main.css", "main.css"),
        ("/favicon.ico", "favicon.ico"),
    ):
        response = client.get(path, HTTP_HOST="localhost")

        assert response.status_code == 301
        assert response["Location"] == static(asset)
