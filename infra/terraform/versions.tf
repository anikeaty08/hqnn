terraform {
  required_version = ">= 1.6"
  required_providers {
    archive = { source = "hashicorp/archive", version = "~> 2.7" }
    aws     = { source = "hashicorp/aws", version = "~> 5.60" }
    random  = { source = "hashicorp/random", version = "~> 3.6" }
  }
  # Remote state: create the bucket + lock table once, then `terraform init -backend-config=...`
  backend "s3" {}
}

provider "aws" {
  region = var.region
  default_tags { tags = { Project = "hqnn", Env = var.env, ManagedBy = "terraform" } }
}
