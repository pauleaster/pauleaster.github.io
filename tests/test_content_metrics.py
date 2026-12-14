from pathlib import Path
from types import SimpleNamespace

import pytest
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.test import Client, override_settings

from tests.page_facts import PageFacts
from website import content
from website.content import (
    PageSource,
    _count_rendered_words,
    _reading_time,
    get_site_content,
)


@pytest.fixture(autouse=True)
def clear_content_cache():
    get_site_content.cache_clear()
    yield
    get_site_content.cache_clear()


@pytest.mark.parametrize(
    ("slug", "expected"),
    [
        ("appdev", 1352),
        ("astrophysics", 40),
        ("datascience", 1029),
        ("webdevelopment", 183),
    ],
)
def test_current_word_counts_use_rendered_content(slug: str, expected: int) -> None:
    assert get_site_content().pages_by_slug[slug].word_count == expected


@pytest.mark.parametrize(
    ("path", "expected_count", "expected_reading_time"),
    [
        ("/appdev/", "1352 words", "7 minutes to read"),
        ("/astrophysics/", "40 words", "1 minute to read"),
        ("/datascience/", "1029 words", "6 minutes to read"),
        ("/webdevelopment/", "183 words", "1 minute to read"),
    ],
)
def test_content_pages_render_dynamic_metrics(
    path: str, expected_count: str, expected_reading_time: str
) -> None:
    response = Client().get(path, HTTP_HOST="localhost")
    page = PageFacts()
    page.feed(response.content.decode(response.charset or "utf-8"))

    assert response.status_code == 200
    assert expected_count in page.sections
    assert expected_reading_time in page.sections


def test_webdevelopment_page_renders_front_matter_date() -> None:
    response = Client().get("/webdevelopment/", HTTP_HOST="localhost")
    page = PageFacts()
    page.feed(response.content.decode(response.charset or "utf-8"))

    assert response.status_code == 200
    assert "Updated: 2026-12-14" in page.sections


@pytest.mark.parametrize(
    ("word_count", "expected_minutes"),
    [(0, 0), (1, 1), (200, 1), (201, 2)],
)
def test_reading_time_uses_ceiling_at_200_words_per_minute(
    word_count: int, expected_minutes: int
) -> None:
    assert _reading_time(word_count) == expected_minutes


def test_word_count_includes_visible_text_and_excludes_markup_attributes_scripts_and_styles() -> None:
    rendered = """
        <h1 title="attribute words">A Māori heading</h1>
        <p>paragraph <a href="/hidden/path">link label</a> <code>code_text</code>
        and $x_1$ owner’s</p>
        <div>raw <strong>HTML</strong> text</div>
        <pre>two code</pre>
        <script>script hidden</script>
        <style>.secret { color: red; }</style>
    """

    assert _count_rendered_words(rendered) == 15


def test_reloading_changed_content_recalculates_metrics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content_dir = tmp_path / "content"
    content_dir.mkdir()
    source_path = content_dir / "example.md"
    source_path.write_text(
        '+++\ntitle = "Example"\nweight = 1\n+++\n'
        "# One\n\nA [linked label](/appdev/) and `code`.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        content, "PAGE_SOURCES", (PageSource("appdev", "content/example.md"),)
    )
    monkeypatch.setattr(content, "_MENU_ITEMS", ())
    monkeypatch.setattr(content, "_HEADER_ITEMS", ())

    with override_settings(
        BASE_DIR=tmp_path, SITE_BASE_URL="https://pauleaster.dev"
    ):
        first_count = get_site_content().pages_by_slug["appdev"].word_count
        source_path.write_text(
            source_path.read_text(encoding="utf-8") + "\n\nThree new words.\n",
            encoding="utf-8",
        )

        assert get_site_content().pages_by_slug["appdev"].word_count == first_count

        get_site_content.cache_clear()
        updated_count = get_site_content().pages_by_slug["appdev"].word_count

    assert first_count == 6
    assert updated_count == 9


def test_zero_word_reading_time_uses_correct_display_wording() -> None:
    rendered = render_to_string(
        "page.html",
        {
            "current_route": "website:appdev",
            "header_items": (),
            "home_url": "/",
            "menu_items": (),
            "page": SimpleNamespace(
                title="Empty",
                route_name="website:appdev",
                url="/appdev/",
                word_count=0,
                reading_time=0,
                date=None,
                html="",
                toc=(),
                math_enabled=False,
            ),
            "sidebar_pages": (),
            "sidebar_contact": SimpleNamespace(url="/contact/", title="Contact"),
            "show_word_count": True,
            "show_reading_time": True,
            "static": static,
        },
        using="jinja2",
    )
    page = PageFacts()
    page.feed(rendered)

    assert any(
        " ".join(section.split()) == "less than a minute to read"
        for section in page.sections
    )
