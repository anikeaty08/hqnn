variable "region" {
  type    = string
  default = "ap-southeast-2" # the region this AWS account is provisioned for
}

variable "env" {
  type    = string
  default = "prod"
}

variable "domain" {
  type        = string
  description = "API domain, e.g. api.example.com"
}

variable "certificate_arn" {
  type        = string
  default     = ""
  description = "ACM certificate for the ALB (same region). Required unless hosted_zone_id is set, in which case Terraform issues one."
}

variable "domain_name" {
  type        = string
  default     = "supratik24.tech"
  description = "Apex domain; used only when hosted_zone_id is set"
}

variable "subdomain" {
  type        = string
  default     = "app"
  description = "Subdomain of domain_name that points at the ALB (app.supratik24.tech); used only when hosted_zone_id is set"
}

variable "hosted_zone_id" {
  type        = string
  default     = ""
  description = "Route 53 hosted zone ID for domain_name. Leave empty to skip the ACM certificate and DNS record."
}

variable "api_image" {
  type        = string
  description = "ECR image URI:tag for the API and the cpu worker"
}

variable "heavy_image" {
  type        = string
  description = "ECR image URI:tag for the Batch (heavy) worker"
}

variable "retro_image" {
  type        = string
  description = "ECR image URI:tag for the RDKit-compatible AiZynthFinder worker"
}

variable "openai_model" {
  type        = string
  default     = "gpt-4.1"
  description = "OpenAI model id the agents use (OPENAI_MODEL). The API key lives in Secrets Manager, set out-of-band."
}

variable "alert_email" {
  type = string
}

variable "monthly_budget_usd" {
  type    = number
  default = 500
}

variable "api_desired_count" {
  type    = number
  default = 2
}

variable "cpu_worker_min" {
  type    = number
  default = 1
}

variable "cpu_worker_max" {
  type    = number
  default = 6
}

variable "retro_worker_max" {
  type    = number
  default = 2
}

variable "heavy_dispatcher_max_concurrency" {
  type    = number
  default = 10
}

variable "batch_instance_types" {
  type    = list(string)
  default = ["m7i-flex.large"]
}

variable "cache_node_type" {
  type    = string
  default = "cache.t4g.micro"
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.medium"
}

variable "web_image" {
  type        = string
  default     = ""
  description = "ECR image URI:tag for the Next.js frontend. Empty skips the web service."
}

variable "web_domain" {
  type        = string
  default     = ""
  description = "Hostname the website is served on, e.g. drugs.supratik24.tech (must be covered by the ALB certificate)"
}

variable "platform_admin_emails" {
  type        = string
  default     = ""
  description = "Comma-separated emails of the only people who may promote a model for everyone. Empty means nobody can."
}

variable "db_backup_days" {
  type        = number
  default     = 14
  description = "Automated backup retention. AWS free-tier plan accounts allow at most 1."
}

variable "db_multi_az" {
  type        = bool
  default     = true
  description = "Standby replica in a second zone. Not available on free-tier plan accounts."
}

variable "db_performance_insights" {
  type    = bool
  default = true
}

variable "db_storage_gb" {
  type    = number
  default = 50
}

variable "db_max_storage_gb" {
  type        = number
  default     = 500
  description = "Storage autoscaling ceiling; 0 turns autoscaling off (free-tier plan accounts)."
}

variable "heavy_dispatcher_reserve" {
  type        = bool
  default     = true
  description = "Reserve Lambda concurrency for the dispatcher. Needs an account quota above 10; free-tier plan accounts must set false."
}

variable "auth_mode" {
  type        = string
  default     = "cognito"
  description = "cognito (hosted UI) or local (the app's own accounts and signed sessions, which the bundled website uses)"
}

variable "token_cap_overrides" {
  type        = string
  default     = "supratiksangram24@gmail.com=2000000"
  description = "email=limit pairs, comma separated: a different daily AI token cap for named people (the default is 500000)."
}
