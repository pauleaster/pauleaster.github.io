APPROVED_REMOVED_SECTIONS = {
    "/documentation/": ("/documentation/TLSBufferComm/",),
}

APPROVED_TRAILING_SLASH_DIFFERENCES = {
    "/appdev": "/appdev/",
    "/astrophysics": "/astrophysics/",
    "/contact": "/contact/",
    "/datascience": "/datascience/",
    "/webdevelopment": "/webdevelopment/",
}

APPROVED_PAGE_TITLES = {
    "/": "Paul Easter — Software Engineering",
    "/contact/": "Contact — Paul Easter",
}

APPROVED_CONTENT_HEADING_IDS = {
    "/webdevelopment/": ("current-website-architecture", "deployment-status"),
}
APPROVED_CONTENT_TOC_IDS = {
    "/webdevelopment/": ("current-website-architecture", "deployment-status"),
}

_SHARED_HTML_DIFFERENCES = (
    "The inactive dark-mode control and helper script were removed.",
    "The inherited theme presentation was replaced with independent Django markup and CSS.",
    "The footer now identifies the site author without theme attribution.",
    "The favicon MIME declaration and active navigation vocabulary URL were corrected.",
)

APPROVED_HTML_DIFFERENCES: dict[str, tuple[str, ...]] = {
    "/": (
        *_SHARED_HTML_DIFFERENCES,
        "The homepage title was made descriptive.",
        "The Documentation card was removed as an approved section removal.",
    ),
    "/appdev/": (
        *_SHARED_HTML_DIFFERENCES,
        "The Documentation sidebar entry was removed as an approved section removal.",
        "Word count and reading time now use rendered content.",
    ),
    "/astrophysics/": (
        *_SHARED_HTML_DIFFERENCES,
        "The Documentation sidebar entry was removed as an approved section removal.",
        "Word count and reading time now use rendered content.",
    ),
    "/datascience/": (
        *_SHARED_HTML_DIFFERENCES,
        "The Documentation sidebar entry was removed as an approved section removal.",
        "Word count and reading time now use rendered content.",
    ),
    "/webdevelopment/": (
        *_SHARED_HTML_DIFFERENCES,
        "The Documentation sidebar entry was removed as an approved section removal.",
        "Word count and reading time now use rendered content.",
        "The web development article now documents the current Django architecture and deployment status.",
    ),
    "/contact/": (
        *_SHARED_HTML_DIFFERENCES,
        "The Contact title was made descriptive.",
    ),
    "/page/1/": ("The pagination refresh target now uses the local reversed homepage URL.",),
    "/404.html": (
        *_SHARED_HTML_DIFFERENCES,
        "The generated error document is now served by Django with HTTP 404.",
    ),
}

REMOVED_BASELINE_ROUTES = frozenset(
    route
    for section, descendants in APPROVED_REMOVED_SECTIONS.items()
    for route in (section, *descendants)
)


def normalize_route_path(path: str) -> str:
    return "/" if path == "/" else f"{path.rstrip('/')}/"


def is_removed_baseline_route(path: str) -> bool:
    return normalize_route_path(path) in REMOVED_BASELINE_ROUTES


def approved_route_path(path: str) -> str | None:
    if path in APPROVED_TRAILING_SLASH_DIFFERENCES:
        return APPROVED_TRAILING_SLASH_DIFFERENCES[path]
    if path in APPROVED_TRAILING_SLASH_DIFFERENCES.values():
        return path
    return None
