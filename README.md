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
