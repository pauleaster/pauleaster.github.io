APPROVED_REMOVED_SECTIONS = {
    "/documentation/": ("/documentation/TLSBufferComm/",),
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
