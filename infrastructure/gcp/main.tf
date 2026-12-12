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

resource "google_project" "website" {
  name       = "Paul Easter Website"
  project_id = "pauleaster-website"

  lifecycle {
    prevent_destroy = true
  }
}
import {
  to = google_project.website
  id = "pauleaster-website"
}