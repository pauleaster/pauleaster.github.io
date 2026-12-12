resource "google_secret_manager_secret" "django_secret_key" {
  project             = google_project.website.project_id
  secret_id           = "django-secret-key"
  deletion_protection = true

  replication {
    auto {}
  }

  depends_on = [
    google_project_service.required_apis["secretmanager.googleapis.com"]
  ]
}
