"""Compare Django-rendered pages with an explicitly supplied HTML baseline."""

import argparse
import difflib
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import urlopen

from tests.regression_differences import (
    APPROVED_HTML_DIFFERENCES,
    APPROVED_TRAILING_SLASH_DIFFERENCES,
    is_removed_baseline_route,
)

CONTRACT_PATH = Path(__file__).with_name("baseline-contract.json")
CONTRACT = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
PRODUCTION_NETLOC = "pauleaster.dev"
PRESERVE_WHITESPACE_TAGS = frozenset({"code", "pre", "script", "style"})
REFRESH_URL = re.compile(
    r"^(?P<prefix>\s*[^;]+;\s*url\s*=\s*)(?P<target>.*?)(?P<suffix>\s*)$",
    re.IGNORECASE,
)

KNOWN_ROUTE_PATHS = frozenset(
    route["path"]
    for route in CONTRACT["routes"]
    if route["path"] != "/404.html"
    and not is_removed_baseline_route(route["path"])
)
TRAILING_SLASH_EQUIVALENCES = {
    **APPROVED_TRAILING_SLASH_DIFFERENCES,
    **{target: target for target in APPROVED_TRAILING_SLASH_DIFFERENCES.values()},
}


def _known_static_asset(path: str) -> str | None:
    from django.contrib.staticfiles.finders import find
    from django.templatetags.static import static

    static_url = urlsplit(static(""))
    if static_url.scheme or static_url.netloc or not static_url.path.startswith("/"):
        return None

    if path.startswith(static_url.path):
        candidate = path.removeprefix(static_url.path)
    else:
        candidate = path.lstrip("/")
    if candidate and find(candidate):
        return candidate
    return None


def _known_route(path: str) -> str | None:
    if path in TRAILING_SLASH_EQUIVALENCES:
        return TRAILING_SLASH_EQUIVALENCES[path]
    if path in KNOWN_ROUTE_PATHS:
        return path
    return None


def _normalize_internal_url(value: str) -> str:
    parts = urlsplit(value)
    is_production_origin = (
        parts.scheme.lower() == "https"
        and parts.netloc.lower() == PRODUCTION_NETLOC
    )
    is_local_path = not parts.scheme and not parts.netloc and value.startswith("/")
    if not is_production_origin and not is_local_path:
        return value

    path = parts.path or "/"
    asset = _known_static_asset(path)
    if asset is not None:
        from django.templatetags.static import static

        static_parts = urlsplit(static(asset))
        if static_parts.scheme or static_parts.netloc:
            return value
        path = static_parts.path
    else:
        route = _known_route(path)
        if route is None:
            return value
        path = route

    return urlunsplit(("", "", path, parts.query, parts.fragment))


def normalize_url_attribute(
    value: str,
    *,
    tag: str,
    attribute: str,
    rel: str = "",
) -> str:
    """Normalize only explicitly approved internal href/src and refresh URLs."""
    if attribute not in {"href", "src"}:
        return value
    if tag == "link" and "canonical" in rel.lower().split():
        return value
    return _normalize_internal_url(value)


def _normalize_refresh_content(value: str, route_path: str) -> str:
    if route_path != "/page/1/":
        return value
    match = REFRESH_URL.fullmatch(value)
    if match is None:
        return value

    target = match.group("target")
    quote = target[0] if target[:1] in {"'", '"'} and target[-1:] == target[:1] else ""
    unquoted_target = target[1:-1] if quote else target
    normalized_target = _normalize_internal_url(unquoted_target)
    if quote:
        normalized_target = f"{quote}{normalized_target}{quote}"
    return f"{match.group('prefix')}{normalized_target}{match.group('suffix')}"


class _CanonicalHTMLParser(HTMLParser):
    def __init__(self, route_path: str) -> None:
        super().__init__()
        self.route_path = route_path
        self.tokens: list[str] = []
        self._preserve_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        rel = attr_map.get("rel") or ""
        normalized_attrs: list[tuple[str, str | None]] = []
        for name, value in attrs:
            if value is not None and name in {"href", "src"}:
                value = normalize_url_attribute(
                    value,
                    tag=tag,
                    attribute=name,
                    rel=rel,
                )
            elif (
                value is not None
                and name == "content"
                and tag == "meta"
                and (attr_map.get("http-equiv") or "").lower() == "refresh"
            ):
                value = _normalize_refresh_content(value, self.route_path)
            normalized_attrs.append((name, value))

        self.tokens.append(f"START {tag} {sorted(normalized_attrs)!r}")
        if tag in PRESERVE_WHITESPACE_TAGS:
            self._preserve_depth += 1

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        self.tokens.append(f"END {tag}")
        if tag in PRESERVE_WHITESPACE_TAGS and self._preserve_depth:
            self._preserve_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._preserve_depth:
            data = re.sub(r"\s+", " ", data)
        self.tokens.append(f"DATA {data!r}")

    def handle_comment(self, data: str) -> None:
        self.tokens.append(f"COMMENT {data!r}")

    def handle_decl(self, decl: str) -> None:
        self.tokens.append(f"DECL {decl!r}")

    def unknown_decl(self, data: str) -> None:
        self.tokens.append(f"UNKNOWN_DECL {data!r}")

    def handle_pi(self, data: str) -> None:
        self.tokens.append(f"PI {data!r}")


def canonical_html_tokens(html: str, route_path: str) -> list[str]:
    parser = _CanonicalHTMLParser(route_path)
    parser.feed(html)
    parser.close()
    tokens = parser.tokens
    while tokens and tokens[0] == "DATA ' '":
        tokens.pop(0)
    while tokens and tokens[-1] == "DATA ' '":
        tokens.pop()
    return tokens


def _baseline_file(root: Path, route_path: str) -> Path:
    if route_path == "/":
        return root / "index.html"
    if route_path == "/404.html":
        return root / "404.html"
    return root.joinpath(*route_path.strip("/").split("/"), "index.html")


def _read_baseline(
    baseline: str, route_path: str
) -> tuple[str, int | None]:
    parsed = urlsplit(baseline)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        if parsed.query or parsed.fragment:
            raise ValueError("Baseline URL must not include a query or fragment.")
        url = f"{baseline.rstrip('/')}{route_path}"
        try:
            with urlopen(url, timeout=10) as response:
                return response.read().decode("utf-8"), response.status
        except HTTPError as error:
            return error.read().decode("utf-8"), error.code

    if parsed.scheme or parsed.netloc:
        raise ValueError("Baseline must be a local directory or an HTTP(S) URL.")
    root = Path(baseline).expanduser()
    page_path = _baseline_file(root, route_path)
    return page_path.read_text(encoding="utf-8"), None


def _approved_notes(route_path: str) -> tuple[str, ...]:
    return APPROVED_HTML_DIFFERENCES.get(route_path, ())


def compare_baseline(baseline: str) -> int:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "siteproject.settings")
    import django

    django.setup()
    from django.test import Client, override_settings

    print(f"Baseline: {baseline}")
    print("Approved route trailing-slash equivalences:")
    for old_path, new_path in APPROVED_TRAILING_SLASH_DIFFERENCES.items():
        print(f"  {old_path} <=> {new_path}")

    client = Client()
    failures = 0
    routes = [route["path"] for route in CONTRACT["routes"]]
    for route_path in routes:
        if is_removed_baseline_route(route_path):
            print(f"APPROVED REMOVAL {route_path}: omitted from Django comparison.")
            continue

        try:
            baseline_html, baseline_status = _read_baseline(baseline, route_path)
        except FileNotFoundError as error:
            print(f"BASELINE MISSING {route_path}: {error}", file=sys.stderr)
            failures += 1
            continue

        with override_settings(DEBUG=False):
            response = client.get(route_path, HTTP_HOST="localhost")
        expected_status = 404 if route_path == "/404.html" else 200
        status_ok = response.status_code == expected_status
        baseline_status_ok = (
            baseline_status is None
            or baseline_status == 200
            or route_path == "/404.html" and baseline_status == 404
        )
        print(
            f"{route_path}: Django HTTP {response.status_code}; "
            f"baseline {'file' if baseline_status is None else f'HTTP {baseline_status}'}"
        )
        if not status_ok:
            print(f"  STATUS DIFFERENCE: expected Django HTTP {expected_status}.")
            failures += 1
        if not baseline_status_ok:
            print("  BASELINE STATUS DIFFERENCE: expected the generated page to be HTTP 200.")
            failures += 1

        notes = _approved_notes(route_path)
        if notes:
            print("  Approved HTML differences (still shown in the comparison):")
            for note in notes:
                print(f"    - {note}")

        current_html = response.content.decode(response.charset or "utf-8")
        baseline_tokens = canonical_html_tokens(baseline_html, route_path)
        current_tokens = canonical_html_tokens(current_html, route_path)
        if baseline_tokens == current_tokens:
            print("  HTML matches after approved URL and formatting normalization.")
            continue

        failures += 1
        print("  HTML DIFFERENCE (not auto-accepted):")
        print(
            "\n".join(
                difflib.unified_diff(
                    baseline_tokens,
                    current_tokens,
                    fromfile=f"baseline:{route_path}",
                    tofile=f"django:{route_path}",
                    lineterm="",
                )
            )
        )

    if failures:
        print(f"Comparison reported {failures} route/status difference(s).")
        return 1
    print("All compared routes and statuses match.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare Django-rendered pages with a historical HTML baseline."
    )
    parser.add_argument(
        "--baseline",
        required=True,
        help="Generated baseline directory or its HTTP(S) base URL.",
    )
    args = parser.parse_args()
    return compare_baseline(args.baseline)


if __name__ == "__main__":
    raise SystemExit(main())
