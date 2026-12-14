locals {
  cloud_run_service_name = "website"
  cloud_run_region       = "australia-southeast2"
  cloud_run_hostname     = "${local.cloud_run_service_name}-${google_project.website.number}.${local.cloud_run_region}.run.app"
}
resource "google_cloud_run_v2_service" "website" {
  project              = google_project.website.project_id
  name                 = local.cloud_run_service_name
  location             = local.cloud_run_region
  deletion_protection  = true
  ingress              = "INGRESS_TRAFFIC_ALL"
  invoker_iam_disabled = false

  lifecycle {
    ignore_changes = [
      client,
      client_version,
      template[0].containers[0].image,
    ]
  }
  scaling {
    min_instance_count = 0
    max_instance_count = 1
  }

  template {
    service_account                  = google_service_account.website_runtime.email
    max_instance_request_concurrency = 4
    timeout                          = "60s"

    containers {
      image = "australia-southeast2-docker.pkg.dev/pauleaster-website/website/django@sha256:cd7b9b4466e3ba737285d59dcd325451fae69909ce3667e61ad1c4a689149b4d"

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }

        cpu_idle          = true
        startup_cpu_boost = false
      }

      env {
        name  = "DJANGO_DEBUG"
        value = "False"
      }

      env {
        name  = "DJANGO_ALLOWED_HOSTS"
        value = local.cloud_run_hostname
      }

      env {
        name  = "DJANGO_STATIC_URL"
        value = "/static/"
      }

      env {
        name  = "DJANGO_TRUSTED_PROXY_SSL_HEADER"
        value = "True"
      }

      env {
        name = "DJANGO_SECRET_KEY"

        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.django_secret_key.secret_id
            version = "1"
          }
        }
      }
    }
  }

  depends_on = [
    google_project_service.required_apis["run.googleapis.com"],
    google_secret_manager_secret_iam_member.website_runtime,
    google_artifact_registry_repository.website
  ]
}
