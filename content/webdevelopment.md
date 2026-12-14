+++
title = "Web development"
weight = 30

date = "2021-03-12"
+++

# Current website architecture

This website is implemented in Python 3.12 and Django. Jinja2 templates provide
the HTML presentation, while the article pages are maintained as Markdown with
TOML front matter and rendered by the Django application.

The presentation uses semantic HTML and independently authored responsive CSS.
No frontend framework or asset compilation step is required. Pytest covers
application behavior, with optional Chromium browser tests using Playwright
for route, navigation, content-rendering, and responsive-layout regressions.

The production image is built with Docker. Gunicorn serves the Django WSGI
application, and WhiteNoise serves collected static files. The Cloud Run
service and its supporting GCP infrastructure are managed with Terraform.

# Deployment status

The Django application has been deployed to Cloud Run. GitHub Actions runs
Django system checks, Ruff, pytest, and Linux/amd64 production image builds on
pushes to the development and production branches, plus pull requests targeting
production. The production workflow validates the exact commit, authenticates
through Workload Identity Federation, publishes an image tagged with the full
commit SHA, and updates the existing Cloud Run service by immutable digest. It
then verifies that the ready revision receives all service traffic and runs
non-destructive HTTP smoke tests. This describes the configured workflow; it
does not assert that an automated production deployment has succeeded.

The `pauleaster.dev` custom domain remains on the existing GitHub Pages
deployment and is not yet connected to the Django Cloud Run service. The AWS
demonstration form on the Application development page is separate from this
website's hosting; this site is not deployed to AWS and has no Square
integration.
