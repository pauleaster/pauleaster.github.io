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

The homepage and Markdown content pages use Django/Jinja2 templates. The
content loader reads the existing TOML front matter and Markdown files from
`content/` once per application process. Restart the development server after
editing content or `config.toml`; automatic content reload is not enabled.

The homepage's compiled `static/main.css` and
`static/helpers/dark-light-switcher.js` are copied from the generated production
baseline at commit `384538099cdb2a72fdcef21865695a62777916e5`. Their SHA-256
hashes are `667ae9f76de0e96040421e22960016eceb503222363b0e489beb84016360153b`
and `d130bc6258cdb1202c8b22d5f5432afb64d4721ce753c8b71e03965f25a5ab5b`,
respectively. The favicon and `chevron.svg` remain the existing source assets;
both were verified byte-identical to the baseline.
