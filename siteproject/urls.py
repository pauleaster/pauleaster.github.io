from django.urls import include, path

urlpatterns = [
    path("", include(("website.urls", "website"), namespace="website")),
]

handler404 = "website.views.page_not_found"
