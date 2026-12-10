from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse

from website.content import Page, SiteContent, get_site_content


def _shared_context(site: SiteContent, current_route: str) -> dict[str, object]:
    return {
        "home_url": reverse("website:home"),
        "current_route": current_route,
        "header_items": site.header_items,
        "menu_items": site.menu_items,
        "static": static,
    }


def home(request: HttpRequest) -> HttpResponse:
    site = get_site_content()
    return render(
        request,
        "index.html",
        _shared_context(site, "website:home"),
    )


def content_page(request: HttpRequest, slug: str) -> HttpResponse:
    site = get_site_content()
    page = site.pages_by_slug.get(slug)
    if page is None or page.is_contact:
        raise Http404

    return render(
        request,
        "page.html",
        _page_context(site, page),
    )


def contact(request: HttpRequest) -> HttpResponse:
    site = get_site_content()
    return render(
        request,
        "contact.html",
        _page_context(site, site.contact_page),
    )


def pagination_redirect(request: HttpRequest) -> HttpResponse:
    site = get_site_content()
    return render(
        request,
        "page_redirect.html",
        {
            "canonical_home_url": site.canonical_home_url,
            "home_url": reverse("website:home"),
        },
    )


def page_not_found(request: HttpRequest, exception: Exception) -> HttpResponse:
    return render(
        request,
        "404.html",
        {
            "home_url": reverse("website:home"),
            "current_route": "",
            "header_items": (
                {
                    "text": "Contact",
                    "route_name": "website:contact",
                    "url": reverse("website:contact"),
                },
            ),
            "static": static,
        },
        status=404,
    )


def _page_context(site: SiteContent, page: Page) -> dict[str, object]:
    context = _shared_context(site, page.route_name)
    context.update(
        {
            "page": page,
            "sidebar_pages": site.sidebar_pages,
            "sidebar_contact": site.contact_page,
            "show_word_count": site.show_word_count,
            "show_reading_time": site.show_reading_time,
        }
    )
    return context
