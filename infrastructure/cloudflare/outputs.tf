output "worker_name" {
  description = "Deployed Cloudflare Worker name"
  value       = cloudflare_workers_script.website.script_name
}

output "worker_url" {
  description = "Temporary public Worker endpoint"
  value       = "https://${cloudflare_workers_script.website.script_name}.paul-john-easter.workers.dev"
}
