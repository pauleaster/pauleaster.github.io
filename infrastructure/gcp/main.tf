resource "google_project" "website" {
  name            = "Paul Easter Website"
  project_id      = "pauleaster-website"
  billing_account = var.billing_account_id

  lifecycle {
    prevent_destroy = true
  }
}
import {
  to = google_project.website
  id = "pauleaster-website"
}
