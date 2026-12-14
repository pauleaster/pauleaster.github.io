resource "google_service_account" "website_invoker" {
  project      = google_project.website.project_id
  account_id   = "website-invoker"
  display_name = "Website Invocation"
  description  = "Dedicated identity for external website invocation"

  depends_on = [
    google_project_service.required_apis["iam.googleapis.com"]
  ]
}

resource "google_cloud_run_v2_service_iam_member" "website_invoker" {
  project  = google_project.website.project_id
  location = google_cloud_run_v2_service.website.location
  name     = google_cloud_run_v2_service.website.name
  role     = "roles/run.servicesInvoker"
  member   = google_service_account.website_invoker.member
}
