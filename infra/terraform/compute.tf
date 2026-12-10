data "aws_caller_identity" "me" {}

# ---- logging ---------------------------------------------------------------------------------------
resource "aws_cloudwatch_log_group" "api" {
  name              = "/hqnn/${var.env}/api"
  retention_in_days = 90
  kms_key_id        = aws_kms_key.main.arn
}
resource "aws_cloudwatch_log_group" "worker" {
  name              = "/hqnn/${var.env}/worker"
  retention_in_days = 90
  kms_key_id        = aws_kms_key.main.arn
}

# ---- IAM: least privilege ----------------------------------------------------------------------------
data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "execution" {
  name               = "hqnn-${var.env}-exec"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}
resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}
data "aws_iam_policy_document" "execution_secrets" {
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.db.arn, aws_secretsmanager_secret.search.arn, aws_secretsmanager_secret.openai.arn, aws_secretsmanager_secret.jwt.arn]
  }
  statement {
    actions   = ["kms:Decrypt"]
    resources = [aws_kms_key.main.arn]
  }
}
resource "aws_iam_role_policy" "execution_secrets" {
  role   = aws_iam_role.execution.id
  policy = data.aws_iam_policy_document.execution_secrets.json
}

# The API role: its own S3 prefixes, send to the SQS queues, call Bedrock (Titan embeddings only). Nothing else.
data "aws_iam_policy_document" "api" {
  statement {
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.data.arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn]
  }
  statement {
    actions   = ["sqs:SendMessage", "sqs:GetQueueAttributes"]
    resources = [for q in aws_sqs_queue.q : q.arn]
  }
  statement {
    actions   = ["bedrock:InvokeModel"]
    resources = ["arn:aws:bedrock:${var.region}::foundation-model/amazon.titan-embed-text-v2:0"]
  }
  statement {
    actions   = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.main.arn]
  }
}
resource "aws_iam_role" "api" {
  name               = "hqnn-${var.env}-api"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}
resource "aws_iam_role_policy" "api" {
  role   = aws_iam_role.api.id
  policy = data.aws_iam_policy_document.api.json
}

# Each worker type gets only what its job kinds need: the cpu worker also receives from `cpu`; the
# heavy worker also receives from `heavy` and may use Braket.
data "aws_iam_policy_document" "worker_cpu" {
  source_policy_documents = [data.aws_iam_policy_document.api.json]
  statement {
    actions   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:ChangeMessageVisibility"]
    resources = [aws_sqs_queue.q["cpu"].arn]
  }
}
resource "aws_iam_role" "worker_cpu" {
  name               = "hqnn-${var.env}-worker-cpu"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}
resource "aws_iam_role_policy" "worker_cpu" {
  role   = aws_iam_role.worker_cpu.id
  policy = data.aws_iam_policy_document.worker_cpu.json
}

data "aws_iam_policy_document" "worker_heavy" {
  source_policy_documents = [data.aws_iam_policy_document.api.json]
  statement {
    actions   = ["braket:CreateQuantumTask", "braket:GetQuantumTask", "braket:CancelQuantumTask", "braket:GetDevice", "braket:SearchDevices"]
    resources = ["*"]
  }
}
resource "aws_iam_role" "worker_heavy" {
  name               = "hqnn-${var.env}-worker-heavy"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}
resource "aws_iam_role_policy" "worker_heavy" {
  role   = aws_iam_role.worker_heavy.id
  policy = data.aws_iam_policy_document.worker_heavy.json
}

data "aws_iam_policy_document" "worker_retro" {
  source_policy_documents = [data.aws_iam_policy_document.api.json]
  statement {
    actions   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:ChangeMessageVisibility"]
    resources = [aws_sqs_queue.q["retro"].arn]
  }
}
resource "aws_iam_role" "worker_retro" {
  name               = "hqnn-${var.env}-worker-retro"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}
resource "aws_iam_role_policy" "worker_retro" {
  role   = aws_iam_role.worker_retro.id
  policy = data.aws_iam_policy_document.worker_retro.json
}

# ---- ECS Fargate: the API and the cpu worker (the same image, two entrypoints) ----------------------------
resource "aws_ecs_cluster" "main" {
  name = "hqnn-${var.env}"
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

locals {
  # Trained models live in S3 (models/<name>/PRODUCTION and models/<name>/<version>/...). The inference engine reads them
  # from <LOCAL_STORAGE_DIR>/models, so each container copies them down once, before it starts serving.
  model_sync_py = <<-PY
    import os, boto3
    b, root = os.environ["S3_BUCKET"], os.environ["LOCAL_STORAGE_DIR"]
    s3 = boto3.client("s3")
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=b, Prefix="models/"):
        for o in page.get("Contents", []):
            if o["Key"].endswith("/"):
                continue
            dest = os.path.join(root, o["Key"])
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            s3.download_file(b, o["Key"], dest)
  PY
  common_env = [
    { name = "APP_ENV", value = var.env == "prod" ? "production" : "staging" },
    { name = "PLATFORM_ADMIN_EMAILS", value = var.platform_admin_emails },
    { name = "TOKEN_CAP_OVERRIDES", value = var.token_cap_overrides },
    { name = "AUTH_MODE", value = var.auth_mode },
    { name = "COGNITO_REGION", value = var.region },
    { name = "COGNITO_USER_POOL_ID", value = aws_cognito_user_pool.main.id },
    { name = "COGNITO_APP_CLIENT_ID", value = aws_cognito_user_pool_client.web.id },
    { name = "STORAGE_BACKEND", value = "aws" },
    { name = "QUEUE_BACKEND", value = "aws" },
    { name = "S3_BUCKET", value = aws_s3_bucket.data.bucket },
    { name = "SQS_CPU_QUEUE_URL", value = aws_sqs_queue.q["cpu"].url },
    { name = "SQS_HEAVY_QUEUE_URL", value = aws_sqs_queue.q["heavy"].url },
    { name = "SQS_RETRO_QUEUE_URL", value = aws_sqs_queue.q["retro"].url },
    { name = "OPENAI_MODEL", value = var.openai_model },
    { name = "EMBEDDING_BACKEND", value = "bedrock" },
    { name = "OPENAI_AGENTS_DISABLE_TRACING", value = "1" },
    { name = "CACHE_URL", value = local.cache_url },
    { name = "LOCAL_STORAGE_DIR", value = "/tmp/hqnn" },
    { name = "MODEL_SYNC_PY", value = local.model_sync_py },
    { name = "CORS_ORIGINS", value = jsonencode(var.web_domain == "" ? [] : ["https://${var.web_domain}"]) },
  ]
  db_url_secret = [
    { name = "DB_SECRET", valueFrom = aws_secretsmanager_secret.db.arn },
    { name = "TAVILY_API_KEY", valueFrom = aws_secretsmanager_secret.search.arn },
    { name = "OPENAI_API_KEY", valueFrom = aws_secretsmanager_secret.openai.arn },
    { name = "DEV_JWT_SECRET", valueFrom = aws_secretsmanager_secret.jwt.arn },
  ]
  db_host = aws_db_instance.main.address
}

resource "aws_ecs_task_definition" "api" {
  family                   = "hqnn-api"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 1024
  memory                   = 4096
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.api.arn
  container_definitions = jsonencode([{
    name         = "api"
    image        = var.api_image
    essential    = true
    portMappings = [{ containerPort = 8000 }]
    user         = "10001"
    environment  = concat(local.common_env, [{ name = "DB_HOST", value = local.db_host }])
    secrets      = local.db_url_secret
    # The entrypoint script builds DATABASE_URL from DB_HOST + DB_SECRET (Secrets Manager), so no credential is in the task definition.
    command = ["sh", "-c", "python -c \"$MODEL_SYNC_PY\" && export DATABASE_URL=\"postgresql+asyncpg://$(python -c 'import json,os;d=json.loads(os.environ[\"DB_SECRET\"]);print(d[\"username\"]+\":\"+d[\"password\"])')@$DB_HOST:5432/hqnn\" && alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --no-server-header"]
    logConfiguration = {
      logDriver = "awslogs"
      options   = { awslogs-group = aws_cloudwatch_log_group.api.name, awslogs-region = var.region, awslogs-stream-prefix = "api" }
    }
    healthCheck = { command = ["CMD-SHELL", "python -c \"import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')\""], interval = 15, timeout = 3, retries = 3 }
  }])
}

resource "aws_ecs_task_definition" "worker_cpu" {
  family                   = "hqnn-worker-cpu"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 2048
  memory                   = 8192
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.worker_cpu.arn
  container_definitions = jsonencode([{
    name        = "worker"
    image       = var.api_image
    essential   = true
    user        = "10001"
    environment = concat(local.common_env, [{ name = "DB_HOST", value = local.db_host }])
    secrets     = local.db_url_secret
    command     = ["sh", "-c", "python -c \"$MODEL_SYNC_PY\" && export DATABASE_URL=\"postgresql+asyncpg://$(python -c 'import json,os;d=json.loads(os.environ[\"DB_SECRET\"]);print(d[\"username\"]+\":\"+d[\"password\"])')@$DB_HOST:5432/hqnn\" && exec python -m app.worker --queue cpu"]
    healthCheck = { command = ["CMD", "python", "-c", "import sys; sys.exit(0 if b'app.worker' in open('/proc/1/cmdline','rb').read() else 1)"], interval = 15, timeout = 3, retries = 3, startPeriod = 60 }
    stopTimeout = 120
    logConfiguration = {
      logDriver = "awslogs"
      options   = { awslogs-group = aws_cloudwatch_log_group.worker.name, awslogs-region = var.region, awslogs-stream-prefix = "cpu" }
    }
  }])
}

resource "aws_ecs_task_definition" "worker_retro" {
  family                   = "hqnn-worker-retro"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 2048
  memory                   = 8192
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.worker_retro.arn
  ephemeral_storage {
    size_in_gib = 50
  }
  container_definitions = jsonencode([{
    name        = "worker"
    image       = var.retro_image
    essential   = true
    user        = "10001"
    environment = concat(local.common_env, [{ name = "DB_HOST", value = local.db_host }, { name = "AIZYNTH_CONFIG", value = "/srv/aizynth/config.yml" }])
    secrets     = local.db_url_secret
    command     = ["sh", "-c", "test -s /srv/aizynth/config.yml && export DATABASE_URL=\"postgresql+asyncpg://$(python -c 'import json,os;d=json.loads(os.environ[\"DB_SECRET\"]);print(d[\"username\"]+\":\"+d[\"password\"])')@$DB_HOST:5432/hqnn\" && exec python -m app.worker --queue retro"]
    healthCheck = { command = ["CMD", "python", "-c", "import sys; sys.exit(0 if b'app.worker' in open('/proc/1/cmdline','rb').read() else 1)"], interval = 15, timeout = 3, retries = 3, startPeriod = 60 }
    stopTimeout = 120
    logConfiguration = {
      logDriver = "awslogs"
      options   = { awslogs-group = aws_cloudwatch_log_group.worker.name, awslogs-region = var.region, awslogs-stream-prefix = "retro" }
    }
  }])
}

resource "aws_ecs_service" "api" {
  name            = "api"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.api.arn
  desired_count   = var.api_desired_count
  launch_type     = "FARGATE"
  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.app.id]
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.api.arn
    container_name   = "api"
    container_port   = 8000
  }
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  health_check_grace_period_seconds = 60
}

# The cpu worker scales on queue depth, from zero.
resource "aws_ecs_service" "worker_cpu" {
  name            = "worker-cpu"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.worker_cpu.arn
  desired_count   = 0
  launch_type     = "FARGATE"
  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.app.id]
  }
  lifecycle { ignore_changes = [desired_count] } # owned by the autoscaler
}
resource "aws_appautoscaling_target" "worker_cpu" {
  service_namespace  = "ecs"
  resource_id        = "service/${aws_ecs_cluster.main.name}/${aws_ecs_service.worker_cpu.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  min_capacity       = var.cpu_worker_min  # one always running: no cold start for generation and the like
  max_capacity       = var.cpu_worker_max
}
resource "aws_appautoscaling_policy" "worker_cpu" {
  name               = "queue-depth"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = aws_appautoscaling_target.worker_cpu.service_namespace
  resource_id        = aws_appautoscaling_target.worker_cpu.resource_id
  scalable_dimension = aws_appautoscaling_target.worker_cpu.scalable_dimension
  target_tracking_scaling_policy_configuration {
    # Below 1, so a single waiting job is enough to start a worker from zero (with 2, a backlog of 1 or 2 never did).
    target_value = 0.5 # messages visible per running worker
    customized_metric_specification {
      metric_name = "ApproximateNumberOfMessagesVisible"
      namespace   = "AWS/SQS"
      statistic   = "Average"
      dimensions {
        name  = "QueueName"
        value = aws_sqs_queue.q["cpu"].name
      }
    }
  }
}

resource "aws_ecs_service" "worker_retro" {
  name            = "worker-retro"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.worker_retro.arn
  desired_count   = 0
  launch_type     = "FARGATE"
  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.app.id]
  }
  lifecycle { ignore_changes = [desired_count] }
}
resource "aws_appautoscaling_target" "worker_retro" {
  service_namespace  = "ecs"
  resource_id        = "service/${aws_ecs_cluster.main.name}/${aws_ecs_service.worker_retro.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  min_capacity       = 0
  max_capacity       = var.retro_worker_max
}
resource "aws_appautoscaling_policy" "worker_retro" {
  name               = "retro-queue-depth"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = aws_appautoscaling_target.worker_retro.service_namespace
  resource_id        = aws_appautoscaling_target.worker_retro.resource_id
  scalable_dimension = aws_appautoscaling_target.worker_retro.scalable_dimension
  target_tracking_scaling_policy_configuration {
    target_value = 0.5 # below 1: one waiting job starts a worker from zero
    customized_metric_specification {
      metric_name = "ApproximateNumberOfMessagesVisible"
      namespace   = "AWS/SQS"
      statistic   = "Average"
      dimensions {
        name  = "QueueName"
        value = aws_sqs_queue.q["retro"].name
      }
    }
  }
}

# ---- ALB + WAF (TLS 1.2+, WebSocket upgrade works through the ALB; idle timeout 60 s = the 25 s ping) ------
resource "aws_lb" "main" {
  name                       = "hqnn-${var.env}"
  load_balancer_type         = "application"
  subnets                    = aws_subnet.public[*].id
  security_groups            = [aws_security_group.alb.id]
  idle_timeout               = 60
  drop_invalid_header_fields = true
  enable_deletion_protection = var.env == "prod"
}
resource "aws_lb_target_group" "api" {
  name        = "hqnn-api-${var.env}"
  port        = 8000
  protocol    = "HTTP"
  vpc_id      = aws_vpc.main.id
  target_type = "ip"
  health_check {
    path    = "/ready"
    matcher = "200"
  }
  deregistration_delay = 30
}
resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.main.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = local.alb_certificate_arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.api.arn
  }
}

resource "aws_wafv2_web_acl" "main" {
  name  = "hqnn-${var.env}"
  scope = "REGIONAL"
  default_action {
    allow {}
  }
  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "hqnn-waf"
    sampled_requests_enabled   = true
  }
  rule {
    name     = "rate-limit-per-ip"
    priority = 1
    action {
      block {}
    }
    statement {
      rate_based_statement {
        limit              = 2000
        aggregate_key_type = "IP"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "rate"
      sampled_requests_enabled   = true
    }
  }
  dynamic "rule" {
    for_each = { common = "AWSManagedRulesCommonRuleSet", bad_inputs = "AWSManagedRulesKnownBadInputsRuleSet", sqli = "AWSManagedRulesSQLiRuleSet" }
    content {
      name     = rule.key
      priority = 10 + index(keys({ common = 1, bad_inputs = 1, sqli = 1 }), rule.key)
      override_action {
        none {}
      }
      statement {
        managed_rule_group_statement {
          name        = rule.value
          vendor_name = "AWS"
        }
      }
      visibility_config {
        cloudwatch_metrics_enabled = true
        metric_name                = rule.key
        sampled_requests_enabled   = true
      }
    }
  }
}
resource "aws_wafv2_web_acl_association" "alb" {
  resource_arn = aws_lb.main.arn
  web_acl_arn  = aws_wafv2_web_acl.main.arn
}
