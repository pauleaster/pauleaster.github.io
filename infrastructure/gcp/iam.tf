resource "google_service_account" "website_runtime" {
  project      = google_project.website.project_id
  account_id   = "website-runtime"
  display_name = "Website Runtime"
  description  = "Runtime identity for the Django Cloud Run service"

  depends_on = [
    google_project_service.required_apis["iam.googleapis.com"]
  ]
}
