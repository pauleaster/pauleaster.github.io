+++
title = "Web development"
weight = 30

date = "2026-12-14"
+++

# Website architecture

This website is implemented in Python 3.12 and Django. Jinja2 templates provide
the HTML presentation, while the article pages are maintained as Markdown with
TOML front matter and rendered by the Django application.

The presentation uses semantic HTML and independently authored responsive CSS.
No frontend framework or asset compilation step is required. Pytest covers
application behaviour, with Chromium browser tests using Playwright for route,
navigation, content-rendering and responsive-layout regressions.

The production image is built with Docker. Gunicorn serves the Django WSGI
application, and WhiteNoise serves collected static files.

# Deployment

The website is hosted on Google Cloud Run, with its supporting infrastructure
managed using Terraform.

GitHub Actions provides continuous integration and deployment (CI/CD),
including Django system checks, Ruff, pytest and Linux/amd64 production image
builds.

The production deployment workflow authenticates to Google Cloud through
Workload Identity Federation, eliminating the need for persistent service
account credentials. Container images are published to Artifact Registry and
deployed to Cloud Run using immutable image digests.

Automated post-deployment verification checks the deployed revision, traffic
allocation and application functionality through HTTP smoke tests.
