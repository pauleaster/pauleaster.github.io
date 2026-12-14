resource "cloudflare_ruleset" "redirects" {
  zone_id     = var.cloudflare_zone_id
  name        = "Website redirects"
  description = "Canonical website URL redirects"
  kind        = "zone"
  phase       = "http_request_dynamic_redirect"

  rules = [
    {
      ref         = "www_to_apex"
      description = "Redirect www to canonical HTTPS domain"
      expression  = "http.host eq \"www.pauleaster.dev\""
      action      = "redirect"
      enabled     = true

      action_parameters = {
        from_value = {
          status_code           = 308
          preserve_query_string = true

          target_url = {
            expression = "concat(\"https://pauleaster.dev\", http.request.uri.path)"
          }
        }
      }
    }
  ]
}
