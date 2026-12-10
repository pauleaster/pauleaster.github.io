import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from django.contrib.staticfiles.finders import find
from django.templatetags.static import static
from django.test import Client
from django.urls import reverse

from tests.page_facts import PageFacts
from tests.regression_differences import is_removed_baseline_route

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
    expected_title = HOME_ROUTE["title"]
    expected_heading = HOME_ROUTE["primary_heading"]
    representative_content = HOME_ROUTE["representative_content"]
    rendered_text = re.sub(r"\s+", " ", " ".join(page.text_parts))

    assert expected_title == ""
    assert " ".join("".join(page.title_parts).split()) == expected_title
    assert " ".join("".join(page.heading_parts).split()) == expected_heading
    assert representative_content in rendered_text
    assert b"Django foundation is running." not in content


def test_homepage_navigation_matches_contract() -> None:
    _, page = _read_homepage()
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
    assert [_resolved_path(card["href"]) for card in page.cards] == [
        _expected_django_path(item["path"]) for item in expected_cards
    ]
    assert all("pauleaster.dev" not in card["href"] for card in page.cards)


def test_homepage_uses_local_static_assets_and_retains_external_cdn_links() -> None:
    _, page = _read_homepage()
    expected_assets = {
        static("favicon.ico"),
        static("main.css"),
        static("helpers/dark-light-switcher.js"),
    }

    assert expected_assets.issubset(
        set(page.stylesheets + page.icons + page.scripts)
    )
    assert find("favicon.ico")
    assert find("main.css")
    assert find("helpers/dark-light-switcher.js")
    for url in page.stylesheets + page.icons + page.scripts:
        assert "pauleaster.dev" not in url
    assert any(url.startswith("https://cdn.jsdelivr.net/") for url in page.stylesheets)


def test_legacy_root_asset_urls_redirect_to_configured_static_urls() -> None:
    client = Client()

    for path, asset in (
        ("/main.css", "main.css"),
        ("/favicon.ico", "favicon.ico"),
    ):
        response = client.get(path, HTTP_HOST="localhost")

        assert response.status_code == 301
        assert response["Location"] == static(asset)
