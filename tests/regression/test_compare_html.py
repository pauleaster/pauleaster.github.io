from io import BytesIO

from django.templatetags.static import static

import tests.regression.compare_html as comparator
from tests.regression.compare_html import (
    canonical_html_tokens,
    normalize_url_attribute,
)


def _normalize(
    value: str, *, tag: str = "a", attribute: str = "href", rel: str = ""
) -> str:
    return normalize_url_attribute(
        value,
        tag=tag,
        attribute=attribute,
        rel=rel,
    )


def test_exact_production_route_and_approved_slash_difference_normalize() -> None:
    production = _normalize(
        "https://pauleaster.dev/appdev?view=full#section"
    )
    local = _normalize("/appdev/?view=full#section")

    assert production == local == "/appdev/?view=full#section"


def test_only_known_static_assets_map_to_the_django_static_namespace() -> None:
    production = _normalize(
        "https://pauleaster.dev/main.css",
        tag="link",
        attribute="href",
    )
    local = _normalize(static("main.css"), tag="link", attribute="href")

    assert production == local == static("main.css")
    assert _normalize("https://pauleaster.dev/not-a-static-file") == (
        "https://pauleaster.dev/not-a-static-file"
    )


def test_unapproved_trailing_slash_differences_remain_visible() -> None:
    assert _normalize("/unregistered-page") != _normalize("/unregistered-page/")


def test_external_url_scheme_host_port_path_query_and_fragment_are_preserved() -> None:
    external_urls = [
        "http://vendor.example/path?q=1#part",
        "https://vendor.example/path?q=1#part",
        "https://other.example/path?q=1#part",
        "https://vendor.example:8443/path?q=1#part",
        "https://vendor.example/other?q=1#part",
        "https://vendor.example/path?q=2#part",
        "https://vendor.example/path?q=1#other",
        "http://pauleaster.dev/appdev",
        "https://pauleaster.dev:443/appdev",
    ]

    assert [_normalize(url) for url in external_urls] == external_urls
    assert len({_normalize(url) for url in external_urls}) == len(external_urls)


def test_protocol_relative_external_urls_remain_unchanged() -> None:
    url = "//cdn.example/assets/site.css"

    assert _normalize(url, tag="link") == url
    assert _normalize(url, tag="link") != _normalize(
        "https://cdn.example/assets/site.css", tag="link"
    )


def test_canonical_urls_and_form_actions_are_never_normalized() -> None:
    canonical = "https://pauleaster.dev/"
    assert _normalize(
        canonical,
        tag="link",
        attribute="href",
        rel="canonical",
    ) == canonical
    assert _normalize(
        canonical,
        tag="form",
        attribute="action",
    ) == canonical

    canonical_html = canonical_html_tokens(
        '<link rel="canonical" href="https://pauleaster.dev/">', "/"
    )
    local_canonical_html = canonical_html_tokens(
        '<link rel="canonical" href="/">', "/"
    )
    assert canonical_html != local_canonical_html

    external_form = canonical_html_tokens(
        '<form action="https://example.org/submit"></form>', "/"
    )
    local_form = canonical_html_tokens('<form action="/submit"></form>', "/")
    assert external_form != local_form


def test_refresh_target_normalizes_only_on_the_pagination_route() -> None:
    baseline = (
        '<meta http-equiv="refresh" '
        'content="0; url=https://pauleaster.dev/">'
    )
    django = '<meta http-equiv="refresh" content="0; url=/">'

    assert canonical_html_tokens(baseline, "/page/1/") == canonical_html_tokens(
        django, "/page/1/"
    )
    assert canonical_html_tokens(baseline, "/contact/") != canonical_html_tokens(
        django, "/contact/"
    )


def test_code_pre_and_script_whitespace_is_preserved() -> None:
    pairs = [
        ("<code>a  b</code>", "<code>a b</code>"),
        ("<pre>a  \n b</pre>", "<pre>a \n b</pre>"),
        ("<script>let x =  1;</script>", "<script>let x = 1;</script>"),
    ]

    for first, second in pairs:
        assert canonical_html_tokens(first, "/") != canonical_html_tokens(second, "/")


def test_collapsible_whitespace_outside_preserved_elements_is_normalized() -> None:
    assert canonical_html_tokens("<p>one   two</p>", "/") == canonical_html_tokens(
        "<p>one two</p>", "/"
    )


def test_baseline_can_be_loaded_from_an_explicit_directory(
    tmp_path,
) -> None:
    page_path = tmp_path / "appdev" / "index.html"
    page_path.parent.mkdir()
    page_path.write_text("<h1>Baseline</h1>", encoding="utf-8")

    html, status = comparator._read_baseline(str(tmp_path), "/appdev/")

    assert html == "<h1>Baseline</h1>"
    assert status is None


def test_baseline_can_be_loaded_from_an_explicit_url(monkeypatch) -> None:
    class FakeResponse(BytesIO):
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            self.close()

    requested_urls: list[str] = []

    def fake_urlopen(url: str, *, timeout: int) -> FakeResponse:
        requested_urls.append(url)
        assert timeout == 10
        return FakeResponse(b"<h1>Baseline</h1>")

    monkeypatch.setattr(comparator, "urlopen", fake_urlopen)
    html, status = comparator._read_baseline(
        "http://baseline.example/site/", "/appdev/"
    )

    assert requested_urls == ["http://baseline.example/site/appdev/"]
    assert html == "<h1>Baseline</h1>"
    assert status == 200
