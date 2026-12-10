# The `heavy` queue: HQNN training and docking on on-demand CPU instances that scale to zero (none of it uses a GPU: PennyLane simulators and Vina).
data "aws_iam_policy_document" "batch_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["batch.amazonaws.com"]
    }
  }
}
resource "aws_iam_role" "batch_service" {
  name               = "hqnn-${var.env}-batch-service"
  assume_role_policy = data.aws_iam_policy_document.batch_assume.json
}
resource "aws_iam_role_policy_attachment" "batch_service" {
  role       = aws_iam_role.batch_service.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSBatchServiceRole"
}
data "aws_iam_policy_document" "ec2_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}
resource "aws_iam_role" "batch_instance" {
  name               = "hqnn-${var.env}-batch-instance"
  assume_role_policy = data.aws_iam_policy_document.ec2_assume.json
}
resource "aws_iam_role_policy_attachment" "batch_instance" {
  role       = aws_iam_role.batch_instance.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEC2ContainerServiceforEC2Role"
}
resource "aws_iam_instance_profile" "batch" {
  name = "hqnn-${var.env}-batch"
  role = aws_iam_role.batch_instance.name
}
resource "aws_security_group" "batch" {
  name   = "hqnn-batch"
  vpc_id = aws_vpc.main.id
  egress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"] # through the NAT gateway: the ECS service the server must join, and RCSB for protein structures
  }
  egress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = [aws_vpc.main.cidr_block] # the database is inside the VPC; naming its group would loop with its own ingress rule
  }
}

resource "aws_batch_compute_environment" "cpu_spot" {
  compute_environment_name_prefix = "hqnn-cpu-od-"
  type                            = "MANAGED"
  service_role                    = aws_iam_role.batch_service.arn
  compute_resources {
    type                = "EC2" # the organization this account belongs to denies Spot instances; on-demand ones start only while a job waits
    allocation_strategy = "BEST_FIT_PROGRESSIVE"
    min_vcpus           = 2 # one 2-vCPU server always running, so docking and training start at once with no cold start
    desired_vcpus       = 2
    max_vcpus           = 8 # this account is on the AWS Free Plan: only 2-vCPU free-tier server types can be launched
    instance_type       = var.batch_instance_types
    instance_role       = aws_iam_instance_profile.batch.arn
    subnets             = aws_subnet.private[*].id
    security_group_ids  = [aws_security_group.batch.id]
  }
  lifecycle { create_before_destroy = true }
}
resource "aws_batch_job_queue" "heavy" {
  name     = "hqnn-${var.env}-heavy"
  state    = "ENABLED"
  priority = 1
  compute_environment_order {
    order               = 1
    compute_environment = aws_batch_compute_environment.cpu_spot.arn
  }
}
resource "aws_batch_job_definition" "heavy_worker" {
  name                  = "hqnn-${var.env}-heavy-worker"
  type                  = "container"
  platform_capabilities = ["EC2"]
  parameters            = { JOB_ID = "unset" }
  retry_strategy {
    attempts = 3
    evaluate_on_exit {
      action           = "RETRY"
      on_status_reason = "Host EC2*" # Spot reclaim: retry; the job resumes from its checkpoint
    }
    evaluate_on_exit {
      action       = "RETRY"
      on_exit_code = "1" # The one-shot runner releases its claim on SIGTERM before Batch retries.
    }
    evaluate_on_exit {
      action    = "EXIT"
      on_reason = "*"
    }
  }
  container_properties = jsonencode({
    image            = var.heavy_image
    jobRoleArn       = aws_iam_role.worker_heavy.arn
    executionRoleArn = aws_iam_role.execution.arn
    user             = "10001"
    resourceRequirements = [
      { type = "VCPU", value = "2" },
      { type = "MEMORY", value = "7000" },
    ]
    environment = concat(local.common_env, [{ name = "DB_HOST", value = local.db_host }])
    secrets     = local.db_url_secret
    command     = ["sh", "-c", "export DATABASE_URL=\"postgresql+asyncpg://$(python -c 'import json,os;d=json.loads(os.environ[\"DB_SECRET\"]);print(d[\"username\"]+\":\"+d[\"password\"])')@$DB_HOST:5432/hqnn\" && exec python -m app.worker --queue heavy --job-id \"$JOB_ID\""]
    logConfiguration = {
      logDriver = "awslogs"
      options   = { awslogs-group = aws_cloudwatch_log_group.worker.name, awslogs-region = var.region, awslogs-stream-prefix = "heavy" }
    }
  })
}
