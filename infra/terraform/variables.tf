variable "region" {
  type    = string
  default = "us-east-1"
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
  description = "ACM certificate for the ALB (same region)"
}

variable "api_image" {
  type        = string
  description = "ECR image URI:tag for the API and the cpu worker"
}

variable "heavy_image" {
  type        = string
  description = "ECR image URI:tag for the Batch (GPU) worker"
}

variable "retro_image" {
  type        = string
  description = "ECR image URI:tag for the RDKit-compatible AiZynthFinder worker"
}

variable "bedrock_model_id" {
  type    = string
  default = "bedrock/anthropic.claude-sonnet-4-5-20250929-v1:0"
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

variable "batch_gpu_instance_types" {
  type    = list(string)
  default = ["g5.xlarge", "g4dn.xlarge"]
}

variable "cache_node_type" {
  type    = string
  default = "cache.t4g.micro"
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.medium"
}
