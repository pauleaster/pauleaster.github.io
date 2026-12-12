resource "google_service_account" "website_runtime" {
  project      = google_project.website.project_id
  account_id   = "website-runtime"
  display_name = "Website Runtime"
  description  = "Runtime identity for the Django Cloud Run service"

  depends_on = [
    google_project_service.required_apis["iam.googleapis.com"]
  ]
}
resource "google_secret_manager_secret_iam_member" "website_runtime" {
  project   = google_project.website.project_id
  secret_id = google_secret_manager_secret.django_secret_key.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.website_runtime.member
}
