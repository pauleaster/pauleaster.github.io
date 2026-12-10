import re
import tomllib
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Protocol, TypedDict, cast
from urllib.parse import urlsplit, urlunsplit

import markdown
from django.conf import settings
from django.contrib.staticfiles.finders import find
from django.templatetags.static import static
from django.urls import reverse


@dataclass(frozen=True)
class PageSource:
    slug: str
    path: str
    is_contact: bool = False


@dataclass(frozen=True)
class TOCItem:
    title: str
    anchor: str
    url: str


class _TocToken(TypedDict):
    name: str
    id: str


class _MarkdownWithToc(Protocol):
    toc_tokens: list[_TocToken]


@dataclass(frozen=True)
class Page:
    slug: str
    route_name: str
    url: str
    title: str
    weight: int
    date: str | None
    math_enabled: bool
    html: str
    toc: tuple[TOCItem, ...]
    word_count: int
    reading_time: int
    is_contact: bool


@dataclass(frozen=True)
class NavigationItem:
    text: str
    route_name: str
    url: str
    class_name: str = ""
    alt: str = ""


@dataclass(frozen=True)
class SiteContent:
    pages: tuple[Page, ...]
    pages_by_slug: dict[str, Page]
    menu_items: tuple[NavigationItem, ...]
    header_items: tuple[NavigationItem, ...]
    canonical_home_url: str
    show_word_count: bool
    show_reading_time: bool

    @property
    def sidebar_pages(self) -> tuple[Page, ...]:
        return tuple(page for page in self.pages if not page.is_contact)

    @property
    def contact_page(self) -> Page:
        return self.pages_by_slug["contact"]


PAGE_SOURCES = (
    PageSource("appdev", "content/appdev.md"),
    PageSource("astrophysics", "content/astrophysics.md"),
    PageSource("datascience", "content/datascience.md"),
    PageSource("webdevelopment", "content/webdevelopment.md"),
    PageSource("contact", "content/contact/_index.md", is_contact=True),
)

_WORDS_PER_MINUTE = 200
_WORD_TOKEN = re.compile(r"\b[\w]+(?:['’][\w]+)*\b")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_HTML_URL_ATTRIBUTE = re.compile(
    r"""(?P<prefix>\b(?:href|src)\s*=\s*)(?P<quote>["'])(?P<url>[^"']*)(?P=quote)""",
    re.IGNORECASE,
)
_MARKDOWN_LINK = re.compile(
    r"(?P<prefix>\]\()(?P<url>(?:https?://pauleaster\.dev)?/[^)\s]*)(?P<suffix>\))",
    re.IGNORECASE,
)
_TRIPLE_EMPHASIS = re.compile(r"(?<!\\)\*\*\*(.+?)(?<!\\)\*\*\*")
_RAW_HTML_CONTINUATION = re.compile(
    r"(?m)</div>[ \t]*\r?\n(?![ \t]*\r?\n)[ \t]*[^\s<]"
)
_PARAGRAPH_AFTER_RAW_DIV = re.compile(r"(?s)(</div>\s*)<p>(.*?)</p>")
_PLAIN_CODE_BLOCK = re.compile(r"(?s)<pre><code>(.*?)</code></pre>")
_RAW_HTML_BREAK_GROUP = re.compile(
    r"(?m)</div>[ \t]*\r?\n"
    r"(?=(?:^[ \t]*<br\s*/?>[ \t]*(?:\r?\n|$)){2,})"
)
_PARAGRAPH_BREAK_GROUP = re.compile(r"(?s)<p>((?:\s*<br\s*/?>)+\s*)</p>")
_CODE_TRAILING_SPACE = re.compile(r"(?m)^( {4}\S.*?)([ \t]+)$")
_MATH = re.compile(r"(?<!\\)(\${1,2})(.+?)\1")


class _RenderedTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.text_parts: list[str] = []
        self._ignored_content_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._ignored_content_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._ignored_content_depth:
            self._ignored_content_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._ignored_content_depth:
            self.text_parts.append(data)


def _count_rendered_words(html: str) -> int:
    parser = _RenderedTextParser()
    parser.feed(html)
    return len(_WORD_TOKEN.findall(" ".join(parser.text_parts)))


def _reading_time(word_count: int) -> int:
    """Estimate minutes at 200 words per minute, rounded up."""
    return (word_count + _WORDS_PER_MINUTE - 1) // _WORDS_PER_MINUTE


def parse_front_matter(
    source: str, *, source_name: str = "<content>"
) -> tuple[dict[str, Any], str]:
    lines = source.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "+++":
        raise ValueError(f"{source_name}: expected TOML front matter.")

    closing_line = next(
        (
            index
            for index, line in enumerate(lines[1:], start=1)
            if line.rstrip("\r\n") == "+++"
        ),
        None,
    )
    if closing_line is None:
        raise ValueError(f"{source_name}: TOML front matter is not closed.")

    front_matter = "".join(lines[1:closing_line])
    body = "".join(lines[closing_line + 1 :])
    return tomllib.loads(front_matter), body


def _append_query_and_fragment(target: str, source: str) -> str:
    target_parts = urlsplit(target)
    source_parts = urlsplit(source)
    return urlunsplit(
        (
            target_parts.scheme,
            target_parts.netloc,
            target_parts.path,
            source_parts.query or target_parts.query,
            source_parts.fragment or target_parts.fragment,
        )
    )


def _localize_url(
    value: str, route_urls: dict[str, str]
) -> str:
    parts = urlsplit(value)
    is_production_origin = parts.hostname == "pauleaster.dev"
    if parts.scheme and not is_production_origin:
        return value
    if parts.netloc and not is_production_origin:
        return value
    if not is_production_origin and not value.startswith("/"):
        return value

    path = parts.path or "/"
    slug = path.strip("/")
    if slug == "":
        target = reverse("website:home")
    elif slug in route_urls:
        target = route_urls[slug]
    else:
        asset_path = path.lstrip("/")
        if not asset_path or not find(asset_path):
            raise FileNotFoundError(
                f"Internal Markdown URL {value!r} has no page route or static asset."
            )
        target = static(asset_path)

    return _append_query_and_fragment(target, value)


def _rewrite_outside_html_comments(
    source: str, pattern: re.Pattern[str], replacement: Any, route_urls: dict[str, str]
) -> str:
    rewritten: list[str] = []
    cursor = 0
    for comment in _HTML_COMMENT.finditer(source):
        rewritten.append(pattern.sub(replacement(route_urls), source[cursor : comment.start()]))
        rewritten.append(comment.group())
        cursor = comment.end()
    rewritten.append(pattern.sub(replacement(route_urls), source[cursor:]))
    return "".join(rewritten)


def _url_replacement(route_urls: dict[str, str]):
    def replace(match: re.Match[str]) -> str:
        target = _localize_url(match.group("url"), route_urls)
        if "quote" in match.groupdict():
            return f"{match.group('prefix')}{match.group('quote')}{target}{match.group('quote')}"
        return f"{match.group('prefix')}{target}{match.group('suffix')}"

    return replace


def _rewrite_content_urls(source: str, route_urls: dict[str, str]) -> str:
    source = _rewrite_outside_html_comments(
        source, _MARKDOWN_LINK, _url_replacement, route_urls
    )
    return _rewrite_outside_html_comments(
        source, _HTML_URL_ATTRIBUTE, _url_replacement, route_urls
    )


def _render_markdown(
    source: str, route_urls: dict[str, str], page_url: str
) -> tuple[str, tuple[TOCItem, ...]]:
    source = _rewrite_content_urls(source, route_urls)
    source = _TRIPLE_EMPHASIS.sub(r"_**\1**_", source)
    raw_html_continuations = len(_RAW_HTML_CONTINUATION.findall(source))
    raw_html_break_groups = len(_RAW_HTML_BREAK_GROUP.findall(source))
    code_trailing_spaces: dict[str, str] = {}

    def protect_code_trailing_space(match: re.Match[str]) -> str:
        marker = f"ZOLACODETRAILINGSPACE{len(code_trailing_spaces)}TOKEN"
        code_trailing_spaces[marker] = match.group(2)
        return match.group(1) + marker

    source = _CODE_TRAILING_SPACE.sub(protect_code_trailing_space, source)
    math_expressions: dict[str, str] = {}

    def protect_math(match: re.Match[str]) -> str:
        placeholder = f"ZOLAMATHPLACEHOLDER{len(math_expressions)}TOKEN"
        math_expressions[placeholder] = match.group().replace(r"\_", "_")
        return placeholder

    source = _MATH.sub(protect_math, source)
    parser = markdown.Markdown(extensions=["toc"])
    html = parser.convert(source)
    html = _PLAIN_CODE_BLOCK.sub(_render_plain_code_block, html)
    for marker, spaces in code_trailing_spaces.items():
        html = html.replace(marker, spaces)
    for _ in range(raw_html_break_groups):
        match = _PARAGRAPH_BREAK_GROUP.search(html)
        if match is None:
            raise ValueError("Could not preserve a Zola raw-HTML break group.")
        html = html[: match.start()] + match.group(1) + html[match.end() :]
    for _ in range(raw_html_continuations):
        match = _PARAGRAPH_AFTER_RAW_DIV.search(html)
        if match is None:
            raise ValueError("Could not preserve a Zola raw-HTML continuation.")
        html = (
            html[: match.start()]
            + match.group(1)
            + match.group(2)
            + "\n"
            + html[match.end() :]
        )
    for placeholder, expression in math_expressions.items():
        html = html.replace(placeholder, expression)

    toc_tokens = cast(_MarkdownWithToc, parser).toc_tokens
    toc = tuple(
        TOCItem(
            title=heading["name"],
            anchor=heading["id"],
            url=f"{page_url}#{heading['id']}",
        )
        for heading in toc_tokens
    )
    return html, toc


def _render_plain_code_block(match: re.Match[str]) -> str:
    lines = match.group(1).splitlines(keepends=True)
    highlighted = "".join(f"<span>{line}</span>" for line in lines)
    return (
        '<pre style="background-color:#2b303b;color:#c0c5ce;"><code>'
        f"{highlighted}</code></pre>"
    )


def _date_as_string(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, str):
        return value
    raise TypeError(f"Unsupported Markdown date value: {type(value).__name__}.")


def _load_page(
    definition: PageSource, route_urls: dict[str, str]
) -> Page:
    source_path = Path(settings.BASE_DIR) / definition.path
    metadata, body = parse_front_matter(
        source_path.read_text(encoding="utf-8"), source_name=definition.path
    )
    title = metadata.get("title")
    weight = metadata.get("weight")
    if not isinstance(title, str) or not isinstance(weight, int):
        raise TypeError(f"{definition.path}: title and integer weight are required.")

    route_name = f"website:{definition.slug}"
    page_url = route_urls[definition.slug]
    extra_value = metadata.get("extra", {})
    if not isinstance(extra_value, dict):
        raise TypeError(f"{definition.path}: extra front matter must be a table.")
    extra = cast(dict[str, Any], extra_value)

    if definition.is_contact:
        html, toc = "", ()
    else:
        html, toc = _render_markdown(body, route_urls, page_url)
    word_count = _count_rendered_words(html)
    reading_time = _reading_time(word_count)

    return Page(
        slug=definition.slug,
        route_name=route_name,
        url=page_url,
        title=title,
        weight=weight,
        date=_date_as_string(metadata.get("date")),
        math_enabled=extra.get("math") is True,
        html=html,
        toc=toc,
        word_count=word_count,
        reading_time=reading_time,
        is_contact=definition.is_contact,
    )


@lru_cache(maxsize=1)
def get_site_content() -> SiteContent:
    base_dir = Path(settings.BASE_DIR)
    with (base_dir / "config.toml").open("rb") as config_file:
        config: dict[str, Any] = tomllib.load(config_file)
    base_url = config.get("base_url")
    if not isinstance(base_url, str):
        raise TypeError("config.toml must define a string base_url.")

    route_urls = {
        definition.slug: reverse(f"website:{definition.slug}")
        for definition in PAGE_SOURCES
    }
    pages = tuple(
        sorted(
            (_load_page(definition, route_urls) for definition in PAGE_SOURCES),
            key=lambda page: page.weight,
        )
    )
    pages_by_slug = {page.slug: page for page in pages}

    def navigation_item(item: dict[str, Any]) -> NavigationItem:
        configured_url = item["link"]
        prefix = "$base_url/"
        if not isinstance(configured_url, str) or not configured_url.startswith(prefix):
            raise ValueError("Expected an internal config URL beginning with '$base_url/'.")
        slug = configured_url.removeprefix(prefix)
        if slug not in route_urls:
            raise ValueError(f"No named Django route exists for config path {slug!r}.")
        return NavigationItem(
            text=item["text"],
            route_name=f"website:{slug}",
            url=route_urls[slug],
            class_name=item.get("class", ""),
            alt=item.get("alt", ""),
        )

    extra = config["extra"]
    return SiteContent(
        pages=pages,
        pages_by_slug=pages_by_slug,
        menu_items=tuple(navigation_item(item) for item in extra["menu"]),
        header_items=tuple(navigation_item(item) for item in extra["header"]),
        canonical_home_url=f"{base_url.rstrip('/')}/",
        show_word_count=extra.get("show_word_count", False),
        show_reading_time=extra.get("show_reading_time", False),
    )
