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

### Optional Chromium browser regression tests

Browser tests use the optional Playwright extra and a temporary local Django
WSGI server; they are separate from production dependencies. The standard
`pytest` command excludes browser tests by default. Passing `-m browser`
overrides that selection and runs the browser suite.

Install the development and browser extras with:
```sh
.venv/bin/python -m pip install -e '.[dev,browser]'
```

Playwright does not include Chromium's browser binary in the Python package.
After approval to download it, install Chromium with:

```sh
.venv/bin/python -m playwright install chromium
```

Run the browser checks with a disposable local Django key:

```sh
DJANGO_SECRET_KEY=browser-tests-only-non-secret-placeholder \
  .venv/bin/python -m pytest -m browser
```

To capture screenshots and non-asserting layout measurements for comparison:

```sh
DJANGO_BROWSER_SCREENSHOT_DIR=test-results/browser-baseline \
DJANGO_SECRET_KEY=browser-tests-only-non-secret-placeholder \
  .venv/bin/python -m pytest -m browser
```

The suite covers six principal routes and the custom 404 at 390, 768, 1024
and 1440 pixels. The browser suite records document overflow and
content-column widths and asserts that pages and embedded media fit their
responsive layouts. The earlier comparison baseline recorded homepage
overflow and a cramped 390-pixel app-development layout; those defects are
historical measurements, not required behavior. Screenshot and measurement
output is ignored by Git.

Compare the Django-rendered pages with an explicitly supplied historical
production HTML baseline using the standard-library parser/differ and Django
test client:

```sh
.venv/bin/python -m tests.regression.compare_html \
  --baseline /path/to/generated-site-baseline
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
content loader reads TOML front matter and Markdown files from `content/` once
per application process. Restart the development server after editing content;
automatic content reload is not enabled. The canonical home URL is configured
with `DJANGO_SITE_BASE_URL`.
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

Before the presentation replacement, `static/main.css` was a
baseline-derived stylesheet copied from the generated production site at commit
`384538099cdb2a72fdcef21865695a62777916e5` (SHA-256
`667ae9f76de0e96040421e22960016eceb503222363b0e489beb84016360153b`). The
earlier browser screenshots and layout measurements remain historical
comparison artifacts. The current stylesheet is independently authored, and
its sidebar chevron is drawn with CSS. The favicon remains a standalone static
asset.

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
  --error-logfile - --capture-output --no-control-socket \
  siteproject.wsgi:application
```

The optional Gunicorn control socket is disabled because the container's
non-root account has no writable home directory. Gunicorn 27.0.1 supports
`--no-control-socket`. The initial local container logged a control-server
permission error for `/nonexistent`, but continued serving requests; this
option prevents that unnecessary socket attempt in the next image build.
Gunicorn access logging is left disabled because Cloud Run records HTTP
request logs. The container uses an exec-based startup so Gunicorn receives
termination signals. The production container must run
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
| `DJANGO_SITE_BASE_URL` | Defaults to `https://pauleaster.dev` | Canonical home URL; this setting does not configure DNS or a custom domain |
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
configured together.

### Docker image (INV-05)

The image IDs, vulnerability findings and runtime checks recorded below belong
to the earlier INV-05 release candidate, before the presentation replacement.
They are historical evidence, not validation of the current image.

The single-stage Dockerfile builds for Linux/amd64 on the official
`python:3.12.16-slim-trixie` image, pinned to verified manifest digest
`sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217`,
and applies available Debian package
updates during the build, installs the project editably from
`pyproject.toml` without development extras, collects static files at build
time using a non-secret placeholder, and runs Gunicorn as UID/GID 10001. The
restricted `.dockerignore` retains the application, content, templates and
static media required by Django while excluding tests, `.env` files, local
environments and generated `staticfiles/`. The build has no legacy
site-generator configuration or Sass sources. Normalize.css, Fontsource fonts
and KaTeX remain separate third-party components with their own licensing
terms.

`runtime-constraints.txt` pins the eight runtime dependency versions verified
locally; `pyproject.toml` remains the authoritative dependency declaration.
The release-candidate pipless Linux/amd64 image ID is
`sha256:0714213fc948a701a97552e1d357b70db22a2a9298a114b1fdc118986027be99`.
Its final Scout scan reported 0 critical, 1 high, 1 medium and 27 low
vulnerabilities (29 total, 132 indexed packages, 90 MB), with no reported
fixable vulnerabilities or Python package findings. Scout package locations
and pip's
[vendoring manifest](https://raw.githubusercontent.com/pypa/pip/26.2/src/pip/_vendor/vendor.txt)
identified the additional certifi, msgpack, urllib3 and setuptools findings
as pip-vendored components listed in
`pip/_vendor/bom.cdx.json`, not independent application runtime packages.
The eight pinned application dependencies had no reported findings. The
five fixable OpenSSL/glibc high findings were resolved by Debian package
updates.

Pip is needed to install dependencies and the editable application during
image construction, but the application imports and Gunicorn startup do not
use pip at runtime. The Dockerfile retains pip 26.2.0 for that build step, then
uninstalls it and removes Python's bundled `ensurepip` pip wheel in the same
`RUN` instruction. This removes pip's unnecessary vendored tooling from the
merged runtime filesystem without changing vendored package contents or the
application dependencies. Runtime verification confirmed that `pip` is neither
importable nor executable, no bundled pip wheel remains, the editable finder
maps application imports to `/app`, and `collectstatic` had succeeded during
the owner-managed build.

The pip findings affect packages used while pip performs build-time
installation; removing pip reduces their runtime exposure but does not
eliminate build-time exposure. The pinned base image's lower layers still
contain their original pip and ensurepip wheel bytes; the Dockerfile cleanup
hides those paths in the merged runtime filesystem but cannot erase inherited
layer data. The final Scout scan confirms the pip-vendored findings are no
longer reported; this does not remove their bytes from inherited layers.

The remaining high finding is CVE-2026-148636 in Debian's Perl package; the
[Debian tracker](https://security-tracker.debian.org/tracker/CVE-2026-148636)
has not published a Trixie fix and classifies the issue as minor. The
[upstream CPAN advisory](https://lists.security.metacpan.org/cve-announce/msg/45730513/)
describes CPU exhaustion when CPAN::Meta::YAML parses an attacker-controlled
YAML document. This application reads packaged Markdown and TOML content and
has no Perl or YAML parsing path, so no direct request-to-vulnerable-parser
path was identified. The Perl package remains in the image; treat the finding
as a residual risk if future code or operational tooling parses untrusted YAML.
Do not remove the package as part of this deployment work.

The scan also reported one medium finding, CVE-2025-45582, in Debian's `tar`
package without a reported fix, plus 27 low-severity findings.

The digest-pinned base reference prevents the Dockerfile from silently
following a changed tag:

```sh
docker build --pull --platform=linux/amd64 \
  --tag pauleaster-django:inv0625-presentation .
docker scout cves --platform linux/amd64 pauleaster-django:inv0625-presentation
```

For a local production-mode check, this command generates a disposable
runtime-only secret and publishes container port 8080 only on host loopback
port 8002. Configure production secrets separately at runtime; do not put
them in the image or build arguments.

```sh
DJANGO_SECRET_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(50))')" \
docker run --name pauleaster-django-presentation \
  --publish 127.0.0.1:8002:8080 \
  --env DJANGO_SECRET_KEY \
  --env DJANGO_DEBUG=False \
  --env DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1 \
  --env DJANGO_STATIC_URL=/static/ \
  --env DJANGO_TRUSTED_PROXY_SSL_HEADER=True \
  --env PORT=8080 \
  pauleaster-django:inv0625-presentation
```

Check the image identity and configured non-root account with
`docker image inspect` and `docker exec pauleaster-django-presentation id`. The
existing environment-variable contract above applies; the local command
supplies the temporary key at runtime. After startup, use
`docker logs pauleaster-django-presentation` to inspect Gunicorn output. Stop the
foreground container with Ctrl+C; it is deliberately not auto-removed, so its
container metadata and logs remain available for inspection. Remove it only
when the owner chooses, using `docker rm pauleaster-django-presentation`.

Verify `/`, `/appdev/`, `/astrophysics/`, `/datascience/`, `/webdevelopment/`
and `/contact/` on `127.0.0.1:8002`, plus the production 404, static MIME and
cache headers, video range response, legacy redirects, Host rejection and
forwarded-HTTPS/HSTS behavior. The owner-started container was verified as
Linux/amd64 with effective UID/GID 10001; all eight pinned dependencies matched
their `importlib.metadata` versions. Application imports and editable
installation resolved to `/app`; required runtime files were root-owned and
readable, and development files and GitHub Pages `CNAME` were absent. All six
pages returned 200; production 404, legacy redirects, static MIME/cache
headers, exact 16-byte MP4 range, invalid-Host rejection, CSRF rejection and
forwarded-HTTPS/HSTS checks passed. The earlier INV-05 release container
`pauleaster-django-inv05-release` was verified against image ID
`sha256:0714213fc948a701a97552e1d357b70db22a2a9298a114b1fdc118986027be99`,
Linux/amd64, running as UID/GID 10001. Gunicorn 27.0.1 started its worker
without the previous control-socket permission error. All six pages returned
200, `/static/main.css` returned `text/css` with content, and an unknown page
returned the production 404 without debug details. The owner reports the
release scan unchanged: 0 critical, 1 high, 1 medium and 27 low findings, with
no reported fixable vulnerabilities or Python package findings.

Docker 27.1.1 predates Docker 28's fix for
localhost-published port exposure; although this command binds to 127.0.0.1,
perform local checks on a trusted network and do not assume the old daemon
provides Docker 28's isolation guarantees. This work does not upgrade Docker
or change host firewall rules.

## Licensing

The root [LICENSE](./LICENSE) applies to original source code and website
content or media only to the extent that Paul Easter holds the relevant
copyright. It does not relicense third-party software, fonts, or media; those
remain subject to their own licences and notices. Review ownership and
licensing separately before redistributing any content or asset that was not
created by the copyright holder.
