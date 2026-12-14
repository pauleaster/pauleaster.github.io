output "github_workload_identity_provider" {
  description = "Workload identity provider for GitHub Actions"
  value       = google_iam_workload_identity_pool_provider.github.name
}

output "github_deployment_service_account" {
  description = "Deployment service account for GitHub Actions"
  value       = google_service_account.website_deploy.email
}

output "artifact_registry_image" {
  description = "Artifact Registry application image path"
  value       = "${google_artifact_registry_repository.website.location}-docker.pkg.dev/${google_project.website.project_id}/${google_artifact_registry_repository.website.repository_id}/django"
}

output "cloud_run_service_name" {
  description = "Cloud Run deployment service"
  value       = google_cloud_run_v2_service.website.name
}

output "cloud_run_region" {
  description = "Cloud Run deployment region"
  value       = google_cloud_run_v2_service.website.location
}

output "cloud_run_url" {
  description = "Cloud Run application URL"
  value       = "https://${local.cloud_run_hostname}/"
}
