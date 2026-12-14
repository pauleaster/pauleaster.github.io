resource "cloudflare_workers_custom_domain" "website" {
  account_id       = var.cloudflare_account_id
  zone_id          = var.cloudflare_zone_id
  hostname         = "pauleaster.dev"
  service          = cloudflare_workers_script.website.script_name
  enabled          = true
  previews_enabled = false
}
