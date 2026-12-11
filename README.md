# pauleaster.dev
This is the source for my website.

## Django development foundation

The Django migration foundation targets Python 3.12 and uses the existing `.venv`
virtual environment. From the repository root:

```sh
source .venv/bin/activate
.venv/bin/python -m pip install -e '.[dev]'
```

Set a fresh local secret key in the shell; do not commit real secrets:

```sh
export DJANGO_SECRET_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(50))')"
export DJANGO_DEBUG=1
export DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
```

`DJANGO_DEBUG` defaults to false. `DJANGO_ALLOWED_HOSTS` defaults to the two
local development hosts, and `DJANGO_STATIC_URL` defaults to `/static/`.
Production deployments must set their own secret key, debug setting, and
allowed hosts.

The migrated homepage can be run on port 8000 with:

```sh
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Run the application checks and smoke tests with:

```sh
.venv/bin/python manage.py check
.venv/bin/python -m pytest
```

Compare the Django-rendered pages with an explicitly supplied generated Zola
baseline using the standard-library HTML parser/differ (and the existing
Django test client):

```sh
.venv/bin/python -m tests.regression.compare_html \
  --baseline /path/to/generated-zola-site
```

The `--baseline` value may instead be an HTTP(S) base URL, such as a locally
running baseline server. The Django side is rendered with Django's test client,
so this command does not start or require the Django development server. The
tool reports route status and complete HTML token differences; non-URL
differences are never silently accepted. Review them against the approved
migration differences in `tests/regression_differences.py`. It preserves
canonical links, form actions, external URL components, and whitespace in code,
preformatted text, scripts, and styles. Only known internal routes, found
static assets, and the pagination refresh target receive the documented URL
normalization. Browser-collapsible text whitespace and whitespace outside the
document elements are normalized; all other token differences remain visible.

The homepage and Markdown content pages use Django/Jinja2 templates. The
content loader reads the existing TOML front matter and Markdown files from
`content/` once per application process. Restart the development server after
editing content or `config.toml`; automatic content reload is not enabled.
Content word counts use visible rendered Markdown text, including code and
mathematical expressions but excluding HTML tags, attributes, scripts, and
styles. Reading time is rounded up at the documented estimate of 200 words per
minute.

### Deferred deployment preparation

The current process-level content cache assumes one fixed URL prefix per
application process; it is not safe for serving multiple prefixes from one
process. `DJANGO_STATIC_URL` is configured independently and must match the
deployment's static-asset path. Before using a prefix such as `/aws/` or
`/gcp/`, verify canonical-URL expectations and test a fresh process. CDN
preparation remains deferred: the KaTeX resources are pinned to 0.15.1, while
the current normalize.css and Fontsource URLs are unpinned. Decide whether to
pin those resources or self-host the required assets before production
deployment.

The homepage's compiled `static/main.css` is copied from the generated
production baseline at commit `384538099cdb2a72fdcef21865695a62777916e5`.
Its SHA-256 hash is
`667ae9f76de0e96040421e22960016eceb503222363b0e489beb84016360153b`. The
inactive dark-mode helper from the baseline was intentionally not retained.
The favicon and `chevron.svg` remain the existing source assets; both were
verified byte-identical to the baseline.

### Production runtime preparation (INV-04)

The production runtime dependencies are Gunicorn (`gunicorn>=27.0.1,<28`) and
WhiteNoise (`whitenoise>=6.12,<6.13`). Gunicorn serves the existing WSGI
application; WhiteNoise serves files collected from the existing `static/`
directory into `STATIC_ROOT`. The source `static/` directory must remain in the
container because the content loader uses Django's staticfiles finders while
rewriting Markdown media URLs. Do not use manifest storage or fingerprinted
URLs for this initial deployment.

The intended startup command is:

```sh
exec gunicorn --bind "0.0.0.0:${PORT:-8080}" \
  --workers 1 --worker-class gthread --threads 4 \
  --timeout 60 --graceful-timeout 8 \
  --error-logfile - --capture-output \
  siteproject.wsgi:application
```

Gunicorn access logging is left disabled because Cloud Run records HTTP
request logs. The eventual container must use an exec-based startup so
Gunicorn receives termination signals. The production container must run
`collectstatic --noinput` during its build; that command imports Django
settings, so provide a clearly non-secret, command-scoped key rather than the
production secret:

```sh
DJANGO_SECRET_KEY=build-only-non-secret-placeholder \
DJANGO_DEBUG=False \
DJANGO_ALLOWED_HOSTS=localhost \
.venv/bin/python manage.py collectstatic --noinput
```

The value above is only to permit settings initialization during collection.
Do not pass the runtime secret through a Docker build argument, persistent
image environment variable, or build configuration.

| Environment variable | Development/default | Production |
|---|---|---|
| `DJANGO_SECRET_KEY` | Required; supply a fresh local value | Required; inject a strong value at runtime from Secret Manager |
| `DJANGO_DEBUG` | Defaults to `False`; use `1` for local development | Set to `False` |
| `DJANGO_ALLOWED_HOSTS` | Defaults to `localhost,127.0.0.1` | Exact Cloud Run hostname, without scheme or path; no wildcard |
| `DJANGO_STATIC_URL` | Defaults to `/static/` | Keep `/static/` for the initial deployment |
| `DJANGO_TRUSTED_PROXY_SSL_HEADER` | Defaults to `False` | Set to `True` behind Cloud Run's trusted proxy |
| `PORT` | Gunicorn fallback is `8080` | Supplied by Cloud Run; Gunicorn binds to this value |

Only enable `DJANGO_TRUSTED_PROXY_SSL_HEADER` when the trusted proxy sanitizes
and sets `X-Forwarded-Proto`. Django then recognizes HTTPS after TLS
termination. Production HSTS uses a one-year max age without subdomain or
preload directives; it is disabled when `DJANGO_DEBUG=True`. Leave
`SECURE_SSL_REDIRECT` disabled for Cloud Run because its external endpoint
redirects HTTP to HTTPS. Django's deployment check cannot know that the
hosting layer performs this redirect, so its SSL-redirect warning is expected.

Use the existing homepage as the eventual Cloud Run HTTP startup probe; no
separate health endpoint is needed. The probe must send a `Host` header matching
`DJANGO_ALLOWED_HOSTS`, and the service hostname and allowlist must be
configured together. For the container stage (INV-05), use a Python 3.12 slim
Linux/amd64 image, run as non-root, install runtime dependencies from
`pyproject.toml`, and include the application packages, templates, Markdown
content, `config.toml`, original static assets and collected static assets.
Include the Karzok theme license and applicable attribution notices, but not
the theme source; inject the production secret only at runtime.
