import json
import logging
import re
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlsplit

import pytest
from django.contrib.staticfiles.finders import find
from django.templatetags.static import static
from django.test import Client, RequestFactory, override_settings
from django.urls import get_script_prefix, reverse, set_script_prefix

from tests.page_facts import PageFacts
from tests.regression_differences import (
    APPROVED_CONTENT_HEADING_IDS,
    APPROVED_CONTENT_TOC_IDS,
    APPROVED_PAGE_TITLES,
    APPROVED_REMOVED_SECTIONS,
    REMOVED_BASELINE_ROUTES,
    is_removed_baseline_route,
)
from website.content import get_site_content

CONTRACT_PATH = Path(__file__).parent / "regression" / "baseline-contract.json"
CONTRACT = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


class ContentRoute(TypedDict):
    path: str
    source: str
    title: str
    primary_heading: str
    representative_content: str
    heading_fragment_ids: list[str]
    toc_fragment_ids: list[str]


CONTENT_ROUTES: list[ContentRoute] = [
    route
    for route in CONTRACT["routes"]
    if "heading_fragment_ids" in route
    and not is_removed_baseline_route(route["path"])
]
ACTIVE_PAGE_PATHS: list[str] = [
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


@pytest.mark.parametrize(
    "route",
    CONTENT_ROUTES,
    ids=[route["path"] for route in CONTENT_ROUTES],
)
def test_content_pages_match_baseline_contract(route: ContentRoute) -> None:
    _html, page = _render_path(route["path"])

    assert _normalized_text(page.title_parts) == route["title"]
    assert _normalized_text([page.headings[0]["text"]]) == route["primary_heading"]
    assert route["representative_content"] in _normalized_text(page.text_parts)
    expected_heading_ids = APPROVED_CONTENT_HEADING_IDS.get(
        route["path"], tuple(route["heading_fragment_ids"])
    )
    assert tuple(
        heading["id"] for heading in page.headings if heading["id"]
    ) == expected_heading_ids
    expected_toc_ids = APPROVED_CONTENT_TOC_IDS.get(
        route["path"], tuple(route["toc_fragment_ids"])
    )
    assert tuple(
        urlsplit(link["href"]).fragment for link in page.toc_links
    ) == expected_toc_ids
    assert [link["href"] for link in page.toc_links] == [
        f'{route["path"]}#{fragment}' for fragment in expected_toc_ids
    ]
    assert sum(link["aria-current"] == "page" for link in page.sidebar_links) == 1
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
        _html, page = _render_path(route["path"])
        assert [link["href"] for link in page.sidebar_links] == expected_paths
        assert sum(link["aria-current"] == "page" for link in page.sidebar_links) == 1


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
@override_settings(DEBUG=False)
def test_removed_documentation_routes_return_404(path: str) -> None:
    response = Client(raise_request_exception=False).get(path, HTTP_HOST="localhost")

    assert response.status_code == 404


@pytest.mark.parametrize("path", ["/unknown-stage-2-route/", "/404.html"])
@override_settings(DEBUG=False)
def test_unknown_and_generated_error_document_return_migrated_404(path: str) -> None:
    response = Client(raise_request_exception=False).get(path, HTTP_HOST="localhost")
    html = response.content.decode(response.charset or "utf-8")
    page = PageFacts()
    page.feed(html)

    assert response.status_code == 404
    assert response["Content-Type"].startswith("text/html")
    assert _normalized_text(page.title_parts) == "404 Page Not Found"
    assert "Sorry, cannot access this page!" in _normalized_text(page.text_parts)
    assert "The requested page doesn't exist or you don't have access to it." in (
        _normalized_text(page.text_parts)
    )
    assert [link["label"].strip() for link in page.header_links] == ["Home", "Contact"]
    assert [link["href"] for link in page.header_links] == ["/", "/contact/"]
    assert any(
        link["label"].strip() == "Back to the main website" and link["href"] == "/"
        for link in page.content_links
    )
    assert "Traceback" not in html
    assert "Technical 404" not in html


@override_settings(DEBUG=False)
def test_404_handler_does_not_load_normal_site_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_if_loaded():
        raise AssertionError("The 404 handler must not load site content.")

    monkeypatch.setattr("website.views.get_site_content", fail_if_loaded)
    response = Client(raise_request_exception=False).get(
        "/unknown-stage-2-route/", HTTP_HOST="localhost"
    )

    assert response.status_code == 404
    assert b"Back to the main website" in response.content


@override_settings(DEBUG=False)
def test_application_exceptions_remain_500_and_do_not_expose_debug_details(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail_content_load():
        raise RuntimeError("content loader failure")

    monkeypatch.setattr("website.views.get_site_content", fail_content_load)
    request_logger = logging.getLogger("django.request")
    request_logger.addHandler(caplog.handler)
    try:
        response = Client(raise_request_exception=False).get(
            "/appdev/", HTTP_HOST="localhost"
        )
    finally:
        request_logger.removeHandler(caplog.handler)

    assert response.status_code == 500
    assert b"content loader failure" not in response.content
    assert b"Traceback" not in response.content
    logged_exceptions = [
        record
        for record in caplog.records
        if record.name == "django.request" and record.exc_info
    ]
    assert len(logged_exceptions) == 1
    exception_info = logged_exceptions[0].exc_info
    assert isinstance(exception_info, tuple)
    exception = exception_info[1]
    assert isinstance(exception, RuntimeError)
    assert str(exception) == "content loader failure"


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
    method = attributes.get("method")
    assert method is not None
    assert method.upper() == expected["method"]
    assert attributes["target"] == expected["target"]
    inputs = form["inputs"]
    assert [
        {key: value for key, value in item.items() if value is not None}
        for item in inputs
    ] == expected["inputs"]


def test_katex_is_enabled_only_on_the_data_science_page() -> None:
    for route in CONTENT_ROUTES:
        _html, page = _render_path(route["path"])
        katex_resources = [
            url
            for url in page.stylesheets + page.scripts
            if "katex@0.15.1" in url
        ]
        if route["path"] == "/datascience/":
            assert len(katex_resources) == 4
            assert static("math.js") in page.scripts
        else:
            assert katex_resources == []
            assert static("math.js") not in page.scripts


def test_markdown_edge_cases_preserve_content_and_semantic_code_blocks() -> None:
    appdev_html, _ = _render_path("/appdev/")
    data_science_html, _ = _render_path("/datascience/")

    assert "<em><strong>2x</strong></em>" in appdev_html
    assert re.search(
        r"</div>\s*The first plot shows.*?values predicted from the model\."
        r"\s*<p>The second plot",
        data_science_html,
        re.DOTALL,
    )
    code_blocks = re.findall(
        r"<pre><code>(.*?)</code></pre>", data_science_html, re.DOTALL
    )
    assert len(code_blocks) == 1
    assert "1." in code_blocks[0]
    assert re.search(
        r"After training H\(f\) can be predicted given \(K, M\)\.",
        code_blocks[0],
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

    assert _normalized_text(page.title_parts) == APPROVED_PAGE_TITLES["/contact/"]
    assert _normalized_text(page.heading_parts) == route["primary_heading"]
    rendered = _normalized_text(page.text_parts)
    assert "Email:" in rendered
    assert "Phone:" in rendered
    assert "Stuff" not in rendered
    assert page.sections == []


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


@pytest.mark.parametrize(
    "path",
    ["/", *(route["path"] for route in CONTENT_ROUTES), "/contact/"],
)
def test_shared_header_navigation_and_active_state(path: str) -> None:
    _, page = _render_path(path)
    expected_header = CONTRACT["navigation"]["header"]

    assert [link["label"].strip() for link in page.header_links] == [
        item["text"] for item in expected_header
    ]
    assert [link["href"] for link in page.header_links] == [
        reverse("website:home"),
        reverse("website:contact"),
    ]
    assert all(
        "pauleaster.dev" not in link["href"] for link in page.header_links
    )

    active = [link["aria-current"] == "page" for link in page.header_links]
    if path == "/":
        assert active == [True, False]
    elif path == "/contact/":
        assert active == [False, True]
    else:
        assert active == [False, False]


def test_astrophysics_internal_links_target_data_science() -> None:
    _, page = _render_path("/astrophysics/")
    local_links = [
        link
        for link in page.content_links
        if urlsplit(link["href"]).path == reverse("website:datascience")
    ]

    assert len(local_links) == 2
    assert all("pauleaster.dev" not in link["href"] for link in local_links)


def test_data_science_self_link_preserves_heading_fragment() -> None:
    _, page = _render_path("/datascience/")
    self_links = [
        link
        for link in page.content_links
        if urlsplit(link["href"]).path == reverse("website:datascience")
        and urlsplit(link["href"]).fragment
        == "principal-components-analysis-and-random-forest-regression"
    ]

    assert len(self_links) == 1
    assert (
        "principal-components-analysis-and-random-forest-regression" in page.ids
    )


@pytest.mark.parametrize("path", ["/appdev/", "/datascience/"])
def test_internal_static_image_anchors_resolve_from_content_pages(path: str) -> None:
    _, page = _render_path(path)
    static_prefix = urlsplit(static("")).path
    image_sources = {image.get("src") for image in page.images}
    image_links = {
        urlsplit(link["href"]).path
        for link in page.content_links
        if urlsplit(link["href"]).path.startswith(static_prefix)
    }

    assert image_sources
    assert image_sources <= image_links
    for source in image_sources:
        assert source is not None
        asset_path = urlsplit(source).path.removeprefix(static_prefix)
        assert find(asset_path)


@pytest.mark.parametrize(
    "path",
    ["/", *(route["path"] for route in CONTENT_ROUTES), "/contact/"],
)
def test_retained_page_navigation_has_no_production_origin_urls(path: str) -> None:
    _, page = _render_path(path)
    links = (
        page.header_links
        + page.sidebar_links
        + page.toc_links
        + page.content_links
    )

    assert all("pauleaster.dev" not in link["href"] for link in links)


def test_pagination_redirect_uses_prefix_aware_reversed_home_url() -> None:
    from website.views import pagination_redirect

    previous_prefix = get_script_prefix()
    get_site_content.cache_clear()
    set_script_prefix("/aws/")
    try:
        response = pagination_redirect(RequestFactory().get("/aws/page/1/"))
        page = PageFacts()
        page.feed(response.content.decode(response.charset or "utf-8"))
    finally:
        set_script_prefix(previous_prefix)
        get_site_content.cache_clear()

    refresh = next(
        meta
        for meta in page.metas
        if (meta.get("http-equiv") or "").lower() == "refresh"
    )
    assert refresh["content"] == "0; url=/aws/"
    assert page.canonicals == ["https://pauleaster.dev/"]
