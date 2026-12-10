import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from django.contrib.staticfiles.finders import find
from django.templatetags.static import static
from django.test import Client, override_settings

from tests.page_facts import PageFacts
from tests.regression_differences import (
    APPROVED_REMOVED_SECTIONS,
    REMOVED_BASELINE_ROUTES,
    is_removed_baseline_route,
)

CONTRACT_PATH = Path(__file__).parent / "regression" / "baseline-contract.json"
CONTRACT = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
CONTENT_ROUTES = [
    route
    for route in CONTRACT["routes"]
    if "heading_fragment_ids" in route
    and not is_removed_baseline_route(route["path"])
]
ACTIVE_PAGE_PATHS = [
    route["path"]
    for route in CONTRACT["routes"]
    if route["source"].startswith("content/")
    and not is_removed_baseline_route(route["path"])
]


def _render_path(path: str) -> tuple[str, PageFacts]:
    response = Client().get(path, HTTP_HOST="localhost")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")

    html = response.content.decode(response.charset or "utf-8")
    parser = PageFacts()
    parser.feed(html)
    return html, parser


def _normalized_text(parts: list[str]) -> str:
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


@pytest.mark.parametrize("route", CONTENT_ROUTES, ids=lambda route: route["path"])
def test_content_pages_match_baseline_contract(route: dict[str, object]) -> None:
    html, page = _render_path(route["path"])

    assert _normalized_text(page.title_parts) == route["title"]
    assert _normalized_text([page.headings[0]["text"]]) == route["primary_heading"]
    assert route["representative_content"] in _normalized_text(page.text_parts)
    assert [
        heading["id"] for heading in page.headings if heading["id"]
    ] == route["heading_fragment_ids"]
    assert [urlsplit(link["href"]).fragment for link in page.toc_links] == route[
        "toc_fragment_ids"
    ]
    assert [link["href"] for link in page.toc_links] == [
        f'{route["path"]}#{fragment}' for fragment in route["toc_fragment_ids"]
    ]
    assert html.count("sidebar-link-a__active") == 2
    assert all(
        "pauleaster.dev" not in link["href"]
        for link in page.header_links + page.sidebar_links + page.toc_links
    )


def test_page_sidebar_order_and_active_route_match_contract() -> None:
    expected_paths = [
        path
        for path in CONTRACT["navigation"]["page_sidebar_paths_in_order"]
        if not is_removed_baseline_route(path)
    ]

    for route in CONTENT_ROUTES:
        html, page = _render_path(route["path"])
        assert [link["href"] for link in page.sidebar_links] == expected_paths
        assert html.count("sidebar-link-a__active") == 2


@pytest.mark.parametrize("path", ACTIVE_PAGE_PATHS)
def test_retained_website_pages_return_200(path: str) -> None:
    response = Client().get(path, HTTP_HOST="localhost")

    assert response.status_code == 200


def test_removed_documentation_section_is_absent_from_navigation() -> None:
    removed_section_paths = set(APPROVED_REMOVED_SECTIONS)
    _, homepage = _render_path("/")
    _, content_page = _render_path("/appdev/")

    assert all(
        urlsplit(card["href"]).path not in removed_section_paths
        for card in homepage.cards
    )
    assert all(
        urlsplit(link["href"]).path not in removed_section_paths
        for link in content_page.sidebar_links
    )


@pytest.mark.parametrize("path", sorted(REMOVED_BASELINE_ROUTES))
@override_settings(DEBUG=True)
def test_removed_documentation_routes_return_404(path: str) -> None:
    response = Client().get(path, HTTP_HOST="localhost")

    assert response.status_code == 404


def test_content_media_uses_configured_local_static_urls() -> None:
    for route in CONTENT_ROUTES:
        _, page = _render_path(route["path"])
        for attributes in page.images + page.sources:
            asset_url = attributes.get("src")
            assert asset_url
            assert asset_url.startswith(static(""))
            asset_path = urlsplit(asset_url).path.removeprefix(static(""))
            assert find(asset_path)


def test_appdev_aws_demo_markup_matches_contract_without_submission() -> None:
    expected = CONTRACT["aws_demo_form"]
    _, page = _render_path(expected["page"])

    assert len(page.forms) == 1
    form = page.forms[0]
    attributes = form["attrs"]
    assert attributes["action"] == expected["action"]
    assert attributes["method"].upper() == expected["method"]
    assert attributes["target"] == expected["target"]
    inputs = form["inputs"]
    assert [
        {key: value for key, value in item.items() if value is not None}
        for item in inputs
    ] == expected["inputs"]


def test_katex_is_enabled_only_on_the_data_science_page() -> None:
    for route in CONTENT_ROUTES:
        html, page = _render_path(route["path"])
        katex_resources = [
            url
            for url in page.stylesheets + page.scripts
            if "katex@0.15.1" in url
        ]
        if route["path"] == "/datascience/":
            assert len(katex_resources) == 4
            assert "renderMathInElement(document.body" in html
            assert "left: '$$', right: '$$', display: true" in html
            assert "left: '$', right: '$', display: false" in html
            assert "throwOnError : false" in html
            assert "strict: false" in html
        else:
            assert katex_resources == []


def test_zola_markdown_edge_cases_match_baseline_html_structure() -> None:
    appdev_html, _ = _render_path("/appdev/")
    data_science_html, _ = _render_path("/datascience/")

    assert "<em><strong>2x</strong></em>" in appdev_html
    assert re.search(
        r"</div>\s*The first plot shows.*?values predicted from the model\."
        r"\s*<p>The second plot",
        data_science_html,
        re.DOTALL,
    )
    assert (
        '<pre style="background-color:#2b303b;color:#c0c5ce;"><code><span>1.'
        in data_science_html
    )
    assert re.search(
        r"After training H\(f\) can be predicted given \(K, M\)\. \n</span>",
        data_science_html,
    )
    assert re.search(
        r"</div>\s*<br>\s*<br>\s*<br>\s*<br>\s*<br>",
        data_science_html,
    )
    assert r"\bar{k}_{2}" in data_science_html
    assert r"\bar{k}\_{2}" not in data_science_html


def test_contact_page_matches_template_output_not_section_markdown() -> None:
    route = next(route for route in CONTRACT["routes"] if route["path"] == "/contact/")
    _, page = _render_path(route["path"])

    assert _normalized_text(page.title_parts) == route["title"]
    assert _normalized_text(page.heading_parts) == route["primary_heading"]
    rendered = _normalized_text(page.text_parts)
    assert "Email:" in rendered
    assert "Phone:" in rendered
    assert "Stuff" not in rendered


def test_first_pagination_page_preserves_the_meta_refresh_contract() -> None:
    _, page = _render_path("/page/1/")
    refresh = next(
        meta
        for meta in page.metas
        if (meta.get("http-equiv") or "").lower() == "refresh"
    )

    assert _normalized_text(page.title_parts) == "Redirect"
    assert refresh["content"] == "0; url=/"
    assert page.canonicals == ["https://pauleaster.dev/"]
    assert [link["href"] for link in page.content_links] == ["/"]
