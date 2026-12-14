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

The Django application has been deployed to Cloud Run. GitHub Actions currently
runs Django checks, Ruff, pytest, and a production Docker build on the
`development/django` branch; it does not publish an image or deploy a Cloud Run
revision. Automated GCP authentication and application deployment remain
planned work.

The `pauleaster.dev` custom domain remains on the existing GitHub Pages
deployment and is not yet connected to the Django Cloud Run service. The AWS
demonstration form on the Application development page is separate from this
website's hosting; this site is not deployed to AWS and has no Square
integration.
