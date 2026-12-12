FROM python:3.12.16-slim-trixie@sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app \
        --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin app

COPY pyproject.toml runtime-constraints.txt ./
COPY siteproject/ ./siteproject/
COPY website/ ./website/

RUN python -m pip install --no-cache-dir --upgrade pip==26.2.0 \
    && python -m pip install --no-cache-dir \
        --constraint runtime-constraints.txt \
        --editable . \
    && python -m pip uninstall --yes pip \
    && rm -f /usr/local/lib/python3.12/ensurepip/_bundled/pip-*.whl

COPY manage.py config.toml ./
COPY content/ ./content/
COPY templates/ ./templates/
COPY static/ ./static/
COPY themes/karzok/LICENSE ./licenses/karzok/LICENSE

RUN DJANGO_SECRET_KEY=build-only-non-secret-placeholder \
    DJANGO_DEBUG=False \
    DJANGO_ALLOWED_HOSTS=localhost \
    python manage.py collectstatic --noinput

USER 10001:10001

EXPOSE 8080

CMD ["sh", "-c", "exec gunicorn --bind \"0.0.0.0:${PORT:-8080}\" --workers 1 --worker-class gthread --threads 4 --timeout 60 --graceful-timeout 8 --error-logfile - --capture-output --no-control-socket siteproject.wsgi:application"]
