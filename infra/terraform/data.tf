resource "aws_kms_key" "main" {
  description         = "hqnn data at rest"
  enable_key_rotation = true
  policy              = data.aws_iam_policy_document.kms.json
}

# The account keeps full control (so IAM policies keep working), and CloudWatch Logs may use the key
# for the encrypted log groups.
data "aws_iam_policy_document" "kms" {
  statement {
    sid       = "AccountAdmin"
    actions   = ["kms:*"]
    resources = ["*"]
    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${data.aws_caller_identity.me.account_id}:root"]
    }
  }
  statement {
    sid       = "CloudWatchLogs"
    actions   = ["kms:Encrypt*", "kms:Decrypt*", "kms:ReEncrypt*", "kms:GenerateDataKey*", "kms:Describe*"]
    resources = ["*"]
    principals {
      type        = "Service"
      identifiers = ["logs.${var.region}.amazonaws.com"]
    }
    condition {
      test     = "ArnLike"
      variable = "kms:EncryptionContext:aws:logs:arn"
      values   = ["arn:aws:logs:${var.region}:${data.aws_caller_identity.me.account_id}:log-group:/hqnn/*"]
    }
  }
}

resource "random_password" "db" {
  length  = 32
  special = false
}

resource "aws_secretsmanager_secret" "db" {
  name       = "hqnn/${var.env}/database"
  kms_key_id = aws_kms_key.main.arn
}
resource "aws_secretsmanager_secret_version" "db" {
  secret_id     = aws_secretsmanager_secret.db.id
  secret_string = jsonencode({ username = "hqnn", password = random_password.db.result })
}

resource "aws_secretsmanager_secret" "search" {
  name       = "hqnn/${var.env}/search-api-key"
  kms_key_id = aws_kms_key.main.arn
}

# The OpenAI API key. Only the secret container is managed here; set the value out-of-band, e.g.
#   aws secretsmanager put-secret-value --secret-id hqnn/<env>/openai-api-key --secret-string <key>
# Nothing secret is in code or Terraform state.
resource "aws_secretsmanager_secret" "openai" {
  name       = "hqnn/${var.env}/openai-api-key"
  kms_key_id = aws_kms_key.main.arn
}

resource "aws_db_subnet_group" "main" {
  name       = "hqnn"
  subnet_ids = aws_subnet.private[*].id
}

# PostgreSQL 16 in a private subnet with no internet route; pgvector is enabled by the first migration.
resource "aws_db_instance" "main" {
  identifier                      = "hqnn-${var.env}"
  engine                          = "postgres"
  engine_version                  = "16"
  instance_class                  = var.db_instance_class
  allocated_storage               = var.db_storage_gb
  max_allocated_storage           = var.db_max_storage_gb == 0 ? null : var.db_max_storage_gb
  storage_type                    = "gp3"
  storage_encrypted               = true
  kms_key_id                      = aws_kms_key.main.arn
  db_name                         = "hqnn"
  username                        = "hqnn"
  password                        = random_password.db.result
  db_subnet_group_name            = aws_db_subnet_group.main.name
  vpc_security_group_ids          = [aws_security_group.db.id]
  publicly_accessible             = false
  multi_az                        = var.db_multi_az
  backup_retention_period         = var.db_backup_days
  deletion_protection             = var.env == "prod"
  skip_final_snapshot             = var.env != "prod"
  final_snapshot_identifier       = var.env == "prod" ? "hqnn-final" : null
  auto_minor_version_upgrade      = true
  performance_insights_enabled    = var.db_performance_insights
  enabled_cloudwatch_logs_exports = ["postgresql"]
}

resource "aws_s3_bucket" "data" { bucket_prefix = "hqnn-${var.env}-" }
resource "aws_s3_bucket_public_access_block" "data" {
  bucket                  = aws_s3_bucket.data.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_server_side_encryption_configuration" "data" {
  bucket = aws_s3_bucket.data.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.main.arn
    }
  }
}
resource "aws_s3_bucket_versioning" "data" {
  bucket = aws_s3_bucket.data.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_cors_configuration" "data" {
  bucket = aws_s3_bucket.data.id
  cors_rule { # direct browser uploads through presigned POST
    allowed_methods = ["POST", "GET"]
    allowed_origins = ["https://${var.web_domain != "" ? var.web_domain : var.domain}"] # the browser uploads from the website, not the API host
    allowed_headers = ["*"]
    max_age_seconds = 3000
  }
}
resource "aws_s3_bucket_lifecycle_configuration" "data" {
  bucket = aws_s3_bucket.data.id
  rule {
    id     = "raw-uploads-30d"
    status = "Enabled"
    filter { prefix = "uploads/" }
    expiration { days = 30 }
  }
  rule {
    id     = "checkpoints-7d"
    status = "Enabled"
    filter { prefix = "checkpoints/" }
    expiration { days = 7 }
  }
  rule {
    id     = "archive-1y"
    status = "Enabled"
    filter { prefix = "archive/" }
    transition {
      days          = 30
      storage_class = "GLACIER_IR"
    }
  }
}
resource "aws_s3_bucket_policy" "tls_only" {
  bucket = aws_s3_bucket.data.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.data.arn, "${aws_s3_bucket.data.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

# Every worker queue has a dead-letter queue: maxReceiveCount = 3 (docs/design/jobs.md).
resource "aws_sqs_queue" "dlq" {
  for_each                  = toset(["cpu", "heavy", "retro"])
  name                      = "hqnn-${var.env}-${each.key}-dlq"
  message_retention_seconds = 1209600
  kms_master_key_id         = aws_kms_key.main.id
}
resource "aws_sqs_queue" "q" {
  for_each                   = toset(["cpu", "heavy", "retro"])
  name                       = "hqnn-${var.env}-${each.key}"
  visibility_timeout_seconds = 120
  receive_wait_time_seconds  = 20
  kms_master_key_id          = aws_kms_key.main.id
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dlq[each.key].arn
    maxReceiveCount     = each.key == "heavy" ? 5 : 3
  })
}

resource "aws_ecr_repository" "api" {
  name                 = "hqnn-api"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
}
resource "aws_ecr_repository" "heavy" {
  name                 = "hqnn-heavy"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
}
resource "aws_ecr_repository" "retro" {
  name                 = "hqnn-retro"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
}

# Signing key for the app-managed sessions (AUTH_MODE=local). Generated here, never committed, never printed.
resource "random_password" "jwt" {
  length  = 64
  special = false
}
resource "aws_secretsmanager_secret" "jwt" {
  name       = "hqnn/${var.env}/session-signing-key"
  kms_key_id = aws_kms_key.main.arn
}
resource "aws_secretsmanager_secret_version" "jwt" {
  secret_id     = aws_secretsmanager_secret.jwt.id
  secret_string = random_password.jwt.result
}
