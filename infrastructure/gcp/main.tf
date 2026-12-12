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
resource "google_project_service" "required_apis" {
  for_each = toset([
    "artifactregistry.googleapis.com",
    "run.googleapis.com",
    "secretmanager.googleapis.com",
    "iam.googleapis.com",
    "billingbudgets.googleapis.com"
  ])

  project = google_project.website.project_id
  service = each.value

  disable_on_destroy = false
}
moved {
  from = google_project_service.artifact_registry
  to   = google_project_service.required_apis["artifactregistry.googleapis.com"]
}
