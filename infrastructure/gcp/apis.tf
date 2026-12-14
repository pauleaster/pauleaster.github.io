resource "google_project_service" "required_apis" {
  for_each = toset([
    "artifactregistry.googleapis.com",
    "run.googleapis.com",
    "secretmanager.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "sts.googleapis.com",
    "billingbudgets.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "cloudbilling.googleapis.com"
  ])

  project = google_project.website.project_id
  service = each.value

  disable_on_destroy = false
}
moved {
  from = google_project_service.artifact_registry
  to   = google_project_service.required_apis["artifactregistry.googleapis.com"]
}

import {
  to = google_project_service.required_apis["iamcredentials.googleapis.com"]
  id = "pauleaster-website/iamcredentials.googleapis.com"
}
