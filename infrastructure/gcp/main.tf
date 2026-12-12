terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 7.0"
    }
  }
}
provider "google" {
  project = "pauleaster-website"
  region  = "australia-southeast2"
}
variable "billing_account_id" {
  description = "Google Cloud billing account ID"
  type        = string
}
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
