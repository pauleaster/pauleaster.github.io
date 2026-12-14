locals {
  github_repository_id       = "414863483"
  github_repository_owner_id = "42950830"
  github_production_ref      = "refs/heads/production/django"
}

resource "google_service_account" "website_deploy" {
  project      = google_project.website.project_id
  account_id   = "website-deploy"
  display_name = "Website Deployment"
  description  = "GitHub Actions deployment identity for the Django website"

  depends_on = [
    google_project_service.required_apis["iam.googleapis.com"]
  ]
}

resource "google_iam_workload_identity_pool" "github_actions" {
  project                   = google_project.website.project_id
  workload_identity_pool_id = "github-actions"
  display_name              = "GitHub Actions"
  description               = "Federated identities for website deployment"

  depends_on = [
    google_project_service.required_apis["iam.googleapis.com"],
    google_project_service.required_apis["iamcredentials.googleapis.com"],
    google_project_service.required_apis["sts.googleapis.com"]
  ]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  project                            = google_project.website.project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.github_actions.workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  display_name                       = "GitHub OIDC"

  attribute_mapping = {
    "google.subject"                = "assertion.sub"
    "attribute.repository_id"       = "assertion.repository_id"
    "attribute.repository_owner_id" = "assertion.repository_owner_id"
    "attribute.ref"                 = "assertion.ref"
  }

  attribute_condition = <<-EOT
    assertion.repository_id == "${local.github_repository_id}" &&
    assertion.repository_owner_id == "${local.github_repository_owner_id}" &&
    assertion.ref == "${local.github_production_ref}"
  EOT

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account_iam_member" "github_deploy_identity" {
  service_account_id = google_service_account.website_deploy.name
  role               = "roles/iam.workloadIdentityUser"

  member = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github_actions.name}/attribute.repository_id/${local.github_repository_id}"
}

resource "google_artifact_registry_repository_iam_member" "website_deploy" {
  project    = google_project.website.project_id
  location   = google_artifact_registry_repository.website.location
  repository = google_artifact_registry_repository.website.repository_id
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.website_deploy.member
}

resource "google_cloud_run_v2_service_iam_member" "website_deploy" {
  project  = google_project.website.project_id
  location = google_cloud_run_v2_service.website.location
  name     = google_cloud_run_v2_service.website.name
  role     = "roles/run.developer"
  member   = google_service_account.website_deploy.member
}

resource "google_service_account_iam_member" "website_deploy_runtime" {
  service_account_id = google_service_account.website_runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.website_deploy.member
}
