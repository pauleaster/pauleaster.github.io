import tomllib
from pathlib import Path
from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse

with (Path(settings.BASE_DIR) / "config.toml").open("rb") as config_file:
    _SITE_CONFIG: dict[str, Any] = tomllib.load(config_file)


def _site_relative_path(configured_url: str) -> str:
    prefix = "$base_url/"
    if not configured_url.startswith(prefix):
        raise ValueError(f"Expected an internal URL beginning with {prefix!r}.")
    return configured_url.removeprefix(prefix)


_EXTRA = _SITE_CONFIG["extra"]
_MENU_ITEMS: list[dict[str, str]] = [
    {
        "text": item["text"],
        "path": _site_relative_path(item["link"]),
        "class_name": item["class"],
        "alt": item.get("alt", ""),
    }
    for item in _EXTRA["menu"]
]
_HEADER_ITEMS: list[dict[str, str]] = [
    {
        "text": item["text"],
        "path": _site_relative_path(item["link"]),
    }
    for item in _EXTRA["header"]
]


def home(request: HttpRequest) -> HttpResponse:
    return render(
        request,
        "index.html",
        {
            "home_url": reverse("website:home"),
            "current_path": request.path,
            "header_items": _HEADER_ITEMS,
            "menu_items": _MENU_ITEMS,
            "static": static,
        },
    )
