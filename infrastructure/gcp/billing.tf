resource "google_billing_budget" "website" {
  billing_account = var.billing_account_id
  display_name    = "Website Monthly Budget"

  budget_filter {
    projects        = ["projects/${google_project.website.number}"]
    calendar_period = "MONTH"
  }

  amount {
    specified_amount {
      currency_code = "AUD"
      units         = "3"
    }
  }

  threshold_rules {
    threshold_percent = 0.5
  }

  threshold_rules {
    threshold_percent = 0.9
  }

  threshold_rules {
    threshold_percent = 1.0
  }

  depends_on = [
    google_project_service.required_apis["billingbudgets.googleapis.com"]
  ]
}
