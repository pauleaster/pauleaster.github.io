import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _environment_bool(name: str, *, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default

    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ImproperlyConfigured(f"{name} must be a boolean value.")


def trusted_proxy_ssl_header() -> tuple[str, str] | None:
    if not _environment_bool("DJANGO_TRUSTED_PROXY_SSL_HEADER", default=False):
        return None
    return ("HTTP_X_FORWARDED_PROTO", "https")


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY in the environment.")

DEBUG = _environment_bool("DJANGO_DEBUG", default=False)
SITE_BASE_URL = os.environ.get("DJANGO_SITE_BASE_URL", "https://pauleaster.dev").rstrip(
    "/"
)
SECURE_PROXY_SSL_HEADER = trusted_proxy_ssl_header()
SECURE_HSTS_SECONDS = 0 if DEBUG else 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
CSRF_COOKIE_SECURE = not DEBUG
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

ROOT_URLCONF = "siteproject.urls"
WSGI_APPLICATION = "siteproject.wsgi.application"

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "website",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

LOGGING: dict[str, object] = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "stderr": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stderr",
            "level": "INFO",
        },
    },
    "loggers": {
        "django.request": {
            "handlers": ["stderr"],
            "level": "WARNING",
            "propagate": False,
        },
        "website": {
            "handlers": ["stderr"],
            "level": "INFO",
            "propagate": False,
        },
    },
}

TEMPLATES: list[dict[str, object]] = [
    {
        "BACKEND": "django.template.backends.jinja2.Jinja2",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {},
    }
]

DATABASES = {}

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = os.environ.get("DJANGO_STATIC_URL", "/static/")
if not STATIC_URL.endswith("/"):
    raise ImproperlyConfigured("DJANGO_STATIC_URL must end with '/'.")

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}
WHITENOISE_MIMETYPES = {".ico": "image/vnd.microsoft.icon"}

STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
