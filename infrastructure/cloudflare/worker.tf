resource "cloudflare_workers_script" "website" {
  account_id         = var.cloudflare_account_id
  script_name        = "website"
  main_module        = "worker.js"
  content_file       = "${path.module}/worker.js"
  content_sha256     = filesha256("${path.module}/worker.js")
  compatibility_date = "2026-12-14"
  keep_bindings      = ["secret_text"]
}

resource "cloudflare_workers_script_subdomain" "website" {
  account_id       = var.cloudflare_account_id
  script_name      = cloudflare_workers_script.website.script_name
  enabled          = true
  previews_enabled = false
}
