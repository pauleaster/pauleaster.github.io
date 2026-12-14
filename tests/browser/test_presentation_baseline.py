from __future__ import annotations

import json
import os
from collections.abc import Iterator
from pathlib import Path
from threading import Thread
from typing import TYPE_CHECKING
from urllib.parse import urljoin, urlsplit
from wsgiref.simple_server import make_server

import pytest
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.wsgi import get_wsgi_application
from pytest_django.fixtures import Settings

if TYPE_CHECKING:
    import playwright.sync_api as playwright_api
    from playwright.sync_api import Browser, Page
else:
    playwright_api = pytest.importorskip(
        "playwright.sync_api",
        reason="Install the optional browser extra to run Chromium regression tests.",
    )


pytestmark = pytest.mark.browser

VIEWPORT_WIDTHS = (390, 768, 1024, 1440)
NOT_FOUND_PATH = "/__browser-regression-404__/"
ROUTES = (
    ("/", 200, "Paul Easter — Software Engineering"),
    ("/appdev/", 200, "Application development"),
    ("/astrophysics/", 200, "Astrophysics"),
    ("/datascience/", 200, "Data Science"),
    ("/webdevelopment/", 200, "Web development"),
    ("/contact/", 200, "Contact — Paul Easter"),
    (NOT_FOUND_PATH, 404, "404 Page Not Found"),
)
CONTENT_ROUTES = (
    ("/appdev/", "Application development"),
    ("/astrophysics/", "Astrophysics"),
    ("/datascience/", "Data Science"),
    ("/webdevelopment/", "Web development"),
)
SCREENSHOT_CASES = {
    ("/", 390),
    ("/", 1440),
    ("/appdev/", 390),
    ("/datascience/", 390),
    ("/datascience/", 1440),
    (NOT_FOUND_PATH, 390),
    (NOT_FOUND_PATH, 1440),
}


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with playwright_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    yield page
    page.close()


@pytest.fixture
def browser_server() -> Iterator[str]:
    # pytest-django's live_server fixture requires a database; this site is stateless.
    application = StaticFilesHandler(get_wsgi_application())
    server = make_server("127.0.0.1", 0, application)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def _capture_baseline(page: Page, path: str, width: int) -> None:
    output_dir = os.environ.get("DJANGO_BROWSER_SCREENSHOT_DIR")
    if not output_dir:
        return

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    slug = "home" if path == "/" else "not-found" if path == NOT_FOUND_PATH else path.strip("/")
    stem = f"{slug}-{width}"

    page.wait_for_function(
        "() => Array.from(document.images).every((image) => image.complete)"
    )
    if path == "/datascience/":
        page.get_by_role("math").first.wait_for()

    measurements = page.evaluate(
        """() => {
            const dimensions = (element) => {
                if (!element) return null;
                const rect = element.getBoundingClientRect();
                return {
                    width: Math.round(rect.width),
                    height: Math.round(rect.height),
                };
            };
            const root = document.documentElement;
            return {
                viewportWidth: window.innerWidth,
                documentClientWidth: root.clientWidth,
                documentScrollWidth: root.scrollWidth,
                horizontalOverflow: Math.max(0, root.scrollWidth - root.clientWidth),
                article: dimensions(document.querySelector("main article")),
                sidebar: dimensions(document.querySelector("main nav")),
                tableOfContents: dimensions(document.querySelector("main aside")),
                videos: Array.from(
                    document.querySelectorAll("video"),
                    (video) => dimensions(video),
                ),
            };
        }"""
    )
    (directory / f"{stem}.json").write_text(
        json.dumps(measurements, indent=2) + "\n",
        encoding="utf-8",
    )

    if (path, width) in SCREENSHOT_CASES:
        page.screenshot(
            path=str(directory / f"{stem}.png"),
            full_page=False,
            animations="disabled",
        )


@pytest.mark.parametrize(
    ("path", "expected_status", "expected_title"),
    ROUTES,
    ids=("home", "appdev", "astrophysics", "datascience", "webdevelopment", "contact", "404"),
)
@pytest.mark.parametrize("viewport_width", VIEWPORT_WIDTHS)
def test_routes_render_at_supported_viewports(
    settings: Settings,
    browser_server: str,
    page: Page,
    path: str,
    expected_status: int,
    expected_title: str,
    viewport_width: int,
) -> None:
    settings.DEBUG = False
    page.set_viewport_size({"width": viewport_width, "height": 900})
    response = page.goto(
        urljoin(browser_server, path),
        wait_until="domcontentloaded",
    )

    assert response is not None
    assert response.status == expected_status
    assert page.title().strip() == expected_title

    header = page.get_by_role("banner")
    navigation = header.get_by_role("navigation")
    assert [link.inner_text().strip() for link in navigation.get_by_role("link").all()] == [
        "Home",
        "Contact",
    ]

    footer = page.get_by_role("contentinfo")
    assert footer.is_visible()
    assert "Website designed by" in footer.inner_text()
    author_link = footer.get_by_role("link", name="Paul Easter")
    author_href = author_link.get_attribute("href")
    assert author_href is not None and author_href.startswith("mailto:")

    dimensions = page.evaluate(
        """() => ({
            clientWidth: document.documentElement.clientWidth,
            scrollWidth: document.documentElement.scrollWidth,
        })"""
    )
    assert dimensions["scrollWidth"] <= dimensions["clientWidth"]

    _capture_baseline(page, path, viewport_width)


def test_homepage_navigation_opens_data_science(browser_server: str, page: Page) -> None:
    page.goto(urljoin(browser_server, "/"), wait_until="domcontentloaded")
    destination = page.get_by_role("link").filter(
        has=page.get_by_role("heading", name="Data Science", exact=True)
    )
    destination.click()

    assert urlsplit(page.url).path == "/datascience/"
    assert page.get_by_role("heading", name="Data Science", exact=True).is_visible()


@pytest.mark.parametrize(("path", "title"), CONTENT_ROUTES)
@pytest.mark.parametrize("viewport_width", VIEWPORT_WIDTHS)
def test_sidebar_indicates_current_page(
    browser_server: str,
    page: Page,
    path: str,
    title: str,
    viewport_width: int,
) -> None:
    page.set_viewport_size({"width": viewport_width, "height": 900})
    page.goto(urljoin(browser_server, path), wait_until="domcontentloaded")
    sidebar = page.get_by_role("main").get_by_role("navigation")
    links = sidebar.get_by_role("link").all()
    current_link = sidebar.get_by_role("link", name=title, exact=True)

    assert current_link.is_visible()
    assert current_link.get_attribute("href") == path
    assert current_link.get_attribute("aria-current") == "page"
    assert any(link.get_attribute("href") == "/contact/" for link in links)

    layout = page.evaluate(
        """() => {
            const box = (selector) => {
                const element = document.querySelector(selector);
                const rect = element.getBoundingClientRect();
                return {
                    left: rect.left,
                    top: rect.top,
                    right: rect.right,
                    bottom: rect.bottom,
                    width: rect.width,
                };
            };
            return {
                article: box("main article"),
                sidebar: box("main nav"),
                toc: box("main aside"),
            };
        }"""
    )
    assert layout["article"]["width"] >= viewport_width * (
        0.8 if viewport_width <= 640 else 0.4
    )
    if viewport_width <= 1024:
        assert layout["toc"]["top"] >= layout["article"]["bottom"]
    if viewport_width <= 640:
        assert layout["sidebar"]["bottom"] <= layout["article"]["top"]
        assert layout["toc"]["width"] >= viewport_width * 0.8

    document_widths = page.evaluate(
        """() => ({
            clientWidth: document.documentElement.clientWidth,
            scrollWidth: document.documentElement.scrollWidth,
        })"""
    )
    assert document_widths["scrollWidth"] <= document_widths["clientWidth"]


def test_sidebar_navigation_opens_selected_page(
    browser_server: str,
    page: Page,
) -> None:
    page.goto(urljoin(browser_server, "/appdev/"), wait_until="domcontentloaded")
    page.get_by_role("main").get_by_role("link", name="Data Science", exact=True).click()

    assert urlsplit(page.url).path == "/datascience/"
    assert page.get_by_role("heading", name="Data Science", exact=True).is_visible()


@pytest.mark.parametrize("viewport_width", (390, 1440))
def test_table_of_contents_navigation_updates_heading_fragment(
    browser_server: str,
    page: Page,
    viewport_width: int,
) -> None:
    page.set_viewport_size({"width": viewport_width, "height": 900})
    page.goto(
        urljoin(browser_server, "/datascience/"),
        wait_until="domcontentloaded",
    )
    link = page.get_by_role("complementary").get_by_role(
        "link",
        name="Parameter estimation using Bayesian inference",
        exact=True,
    )
    href = link.get_attribute("href")
    assert href is not None
    fragment = urlsplit(href).fragment
    link.click()

    assert urlsplit(page.url).fragment == fragment
    assert page.get_by_role(
        "heading",
        name="Parameter estimation using Bayesian inference",
        exact=True,
    ).is_visible()


def test_mathematics_is_rendered_as_accessible_math(
    browser_server: str,
    page: Page,
) -> None:
    page.goto(
        urljoin(browser_server, "/datascience/"),
        wait_until="domcontentloaded",
    )

    math = page.get_by_role("math")
    math.first.wait_for()
    assert math.count() > 0


def test_images_videos_code_and_demo_form_are_present(
    browser_server: str,
    page: Page,
) -> None:
    page.goto(
        urljoin(browser_server, "/datascience/"),
        wait_until="domcontentloaded",
    )
    page.wait_for_function(
        "() => Array.from(document.images).every((image) => image.complete)"
    )

    images = page.locator("img")
    assert images.count() > 0
    assert all(
        images.evaluate_all("elements => elements.map(image => image.naturalWidth > 0)")
    )
    assert page.locator("pre code").first.is_visible()

    page.set_viewport_size({"width": 390, "height": 900})
    page.goto(urljoin(browser_server, "/appdev/"), wait_until="domcontentloaded")
    videos = page.locator("video")
    assert videos.count() > 0
    assert all(
        videos.evaluate_all(
            """elements => elements.map(video => {
                const rect = video.getBoundingClientRect();
                const article = document.querySelector("main article");
                const articleRect = article.getBoundingClientRect();
                return video.controls
                    && rect.width > 0
                    && rect.height > 0
                    && rect.width <= articleRect.width
                    && rect.right <= articleRect.right;
            })"""
        )
    )
    document_widths = page.evaluate(
        """() => ({
            clientWidth: document.documentElement.clientWidth,
            scrollWidth: document.documentElement.scrollWidth,
        })"""
    )
    assert document_widths["scrollWidth"] <= document_widths["clientWidth"]

    form = page.locator("form")
    assert form.count() == 1
    assert form.is_visible()
    action = form.get_attribute("action")
    assert action is not None and action.startswith("https://")
