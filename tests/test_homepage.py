import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from django.contrib.staticfiles.finders import find
from django.templatetags.static import static
from django.test import Client
from django.urls import reverse

CONTRACT_PATH = Path(__file__).parent / "regression" / "baseline-contract.json"
CONTRACT = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
HOME_ROUTE = next(route for route in CONTRACT["routes"] if route["path"] == "/")


class HomepageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title_parts: list[str] = []
        self.heading_parts: list[str] = []
        self.text_parts: list[str] = []
        self.cards: list[dict[str, str]] = []
        self.header_links: list[dict[str, str]] = []
        self.stylesheets: list[str] = []
        self.icons: list[str] = []
        self.scripts: list[str] = []
        self._in_title = False
        self._in_heading = False
        self._in_card_heading = False
        self._in_header_nav = False
        self._card: dict[str, str] | None = None
        self._header_link: dict[str, str] | None = None

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()

        if tag == "title":
            self._in_title = True
        elif tag == "nav" and "header-nav" in classes:
            self._in_header_nav = True
        elif tag == "h1" and "welcome" in classes:
            self._in_heading = True
        elif tag == "h3" and "menu-index" in classes and self._card is not None:
            self._in_card_heading = True
        elif tag == "a":
            if "menu-a" in classes:
                self._card = {"href": attributes.get("href") or "", "label": ""}
            elif self._in_header_nav:
                self._header_link = {
                    "href": attributes.get("href") or "",
                    "label": "",
                }
        elif tag == "link":
            rel = (attributes.get("rel") or "").split()
            href = attributes.get("href") or ""
            if "stylesheet" in rel:
                self.stylesheets.append(href)
            if "icon" in rel or "shortcut" in rel:
                self.icons.append(href)
        elif tag == "script" and attributes.get("src"):
            self.scripts.append(attributes["src"] or "")

    def handle_data(self, data: str) -> None:
        self.text_parts.append(data)
        if self._in_title:
            self.title_parts.append(data)
        if self._in_heading:
            self.heading_parts.append(data)
        if self._in_card_heading and self._card is not None:
            self._card["label"] += data
        if self._header_link is not None:
            self._header_link["label"] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "h1":
            self._in_heading = False
        elif tag == "h3":
            self._in_card_heading = False
        elif tag == "a":
            if self._card is not None:
                self.cards.append(self._card)
                self._card = None
            if self._header_link is not None:
                self.header_links.append(self._header_link)
                self._header_link = None
        elif tag == "nav":
            self._in_header_nav = False


def _read_homepage() -> tuple[bytes, HomepageParser]:
    response = Client().get(reverse("website:home"), HTTP_HOST="localhost")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")

    parser = HomepageParser()
    parser.feed(response.content.decode(response.charset or "utf-8"))
    return response.content, parser


def _resolved_path(href: str) -> str:
    return urlsplit(urljoin("http://testserver/", href)).path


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
    expected_cards = CONTRACT["navigation"]["home_cards_in_order"]

    assert [link["label"].strip() for link in page.header_links] == [
        item["text"] for item in expected_header
    ]
    assert [_resolved_path(link["href"]) for link in page.header_links] == [
        item["path"] for item in expected_header
    ]
    assert all(
        "pauleaster.dev" not in link["href"] for link in page.header_links
    )
    assert len(page.cards) == 5
    assert [card["label"].strip() for card in page.cards] == [
        item["text"] for item in expected_cards
    ]
    assert [_resolved_path(card["href"]) for card in page.cards] == [
        item["path"] for item in expected_cards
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
