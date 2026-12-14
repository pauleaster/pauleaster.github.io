resource "cloudflare_dns_record" "www" {
  zone_id = var.cloudflare_zone_id
  name    = "www.pauleaster.dev"
  type    = "A"
  content = "192.0.2.1"
  proxied = true
  ttl     = 1
}
