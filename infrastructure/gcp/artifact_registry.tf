resource "google_artifact_registry_repository" "website" {
  project       = google_project.website.project_id
  location      = "australia-southeast2"
  repository_id = "website"
  description   = "Docker images for the Django website"
  format        = "DOCKER"

  vulnerability_scanning_config {
    enablement_config = "DISABLED"
  }

  depends_on = [
    google_project_service.required_apis["artifactregistry.googleapis.com"]
  ]
}
