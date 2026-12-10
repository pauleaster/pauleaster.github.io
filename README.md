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

The temporary root response can be run on port 8000 with:

```sh
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Run the application checks and smoke tests with:

```sh
.venv/bin/python manage.py check
.venv/bin/python -m pytest
```

This is only the application foundation; the Zola pages and templates have not
yet been migrated.
