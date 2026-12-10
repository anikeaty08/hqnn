# The website (Next.js standalone) behind the same ALB, routed by host name. The API URL is baked into the
# image at build time (NEXT_PUBLIC_API_URL), so there is nothing secret here.
locals {
  web_enabled = var.web_image != "" && var.web_domain != ""
}

resource "aws_ecr_repository" "web" {
  name                 = "hqnn-web"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
}

resource "aws_cloudwatch_log_group" "web" {
  name              = "/hqnn/${var.env}/web"
  retention_in_days = 30
}

resource "aws_iam_role" "web" {
  name               = "hqnn-${var.env}-web"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json # no permissions: the site only serves static pages
}

resource "aws_ecs_task_definition" "web" {
  count                    = local.web_enabled ? 1 : 0
  family                   = "hqnn-web"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.web.arn
  container_definitions = jsonencode([{
    name         = "web"
    image        = var.web_image
    essential    = true
    portMappings = [{ containerPort = 3000 }]
    user         = "1001"
    logConfiguration = {
      logDriver = "awslogs"
      options   = { awslogs-group = aws_cloudwatch_log_group.web.name, awslogs-region = var.region, awslogs-stream-prefix = "web" }
    }
  }])
}

resource "aws_lb_target_group" "web" {
  count       = local.web_enabled ? 1 : 0
  name        = "hqnn-web-${var.env}"
  port        = 3000
  protocol    = "HTTP"
  vpc_id      = aws_vpc.main.id
  target_type = "ip"
  health_check {
    path    = "/"
    matcher = "200-399"
  }
  deregistration_delay = 30
}

resource "aws_lb_listener_rule" "web" {
  count        = local.web_enabled ? 1 : 0
  listener_arn = aws_lb_listener.https.arn
  priority     = 10
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.web[0].arn
  }
  condition {
    host_header { values = [var.web_domain] }
  }
}

resource "aws_ecs_service" "web" {
  count           = local.web_enabled ? 1 : 0
  name            = "web"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.web[0].arn
  desired_count   = 1
  launch_type     = "FARGATE"
  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.app.id]
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.web[0].arn
    container_name   = "web"
    container_port   = 3000
  }
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  health_check_grace_period_seconds = 60
}

output "ecr_web" { value = aws_ecr_repository.web.repository_url }
