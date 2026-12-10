data "archive_file" "heavy_dispatcher" {
  type        = "zip"
  source_file = "${path.module}/../../backend/app/tools/aws_batch_dispatch.py"
  output_path = "${path.module}/.terraform/heavy-dispatcher.zip"
}

resource "aws_cloudwatch_log_group" "heavy_dispatcher" {
  name              = "/hqnn/${var.env}/heavy-dispatcher"
  retention_in_days = 90
  kms_key_id        = aws_kms_key.main.arn
}

data "aws_iam_policy_document" "heavy_dispatcher_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "heavy_dispatcher" {
  name               = "hqnn-${var.env}-heavy-dispatcher"
  assume_role_policy = data.aws_iam_policy_document.heavy_dispatcher_assume.json
}

resource "aws_iam_role_policy_attachment" "heavy_dispatcher_vpc" {
  role       = aws_iam_role.heavy_dispatcher.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

data "aws_iam_policy_document" "heavy_dispatcher" {
  statement {
    actions   = ["batch:SubmitJob"]
    resources = [aws_batch_job_queue.heavy.arn, aws_batch_job_definition.heavy_worker.arn]
  }
  statement {
    actions   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
    resources = [aws_sqs_queue.q["heavy"].arn]
  }
  statement {
    actions   = ["kms:Decrypt"]
    resources = [aws_kms_key.main.arn]
  }
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.heavy_dispatcher.arn}:*"]
  }
}

resource "aws_iam_role_policy" "heavy_dispatcher" {
  role   = aws_iam_role.heavy_dispatcher.id
  policy = data.aws_iam_policy_document.heavy_dispatcher.json
}

resource "aws_lambda_function" "heavy_dispatcher" {
  function_name                  = "hqnn-${var.env}-heavy-dispatcher"
  role                           = aws_iam_role.heavy_dispatcher.arn
  runtime                        = "python3.12"
  handler                        = "aws_batch_dispatch.lambda_handler"
  filename                       = data.archive_file.heavy_dispatcher.output_path
  source_code_hash               = data.archive_file.heavy_dispatcher.output_base64sha256
  timeout                        = 20
  memory_size                    = 256
  reserved_concurrent_executions = var.heavy_dispatcher_reserve ? var.heavy_dispatcher_max_concurrency : -1

  environment {
    variables = {
      AWS_BATCH_JOB_QUEUE      = aws_batch_job_queue.heavy.arn
      AWS_BATCH_JOB_DEFINITION = aws_batch_job_definition.heavy_worker.arn
    }
  }

  vpc_config {
    subnet_ids         = aws_subnet.private[*].id
    security_group_ids = [aws_security_group.app.id]
  }

  depends_on = [aws_iam_role_policy.heavy_dispatcher, aws_iam_role_policy_attachment.heavy_dispatcher_vpc]
}

resource "aws_lambda_event_source_mapping" "heavy_dispatcher" {
  event_source_arn                   = aws_sqs_queue.q["heavy"].arn
  function_name                      = aws_lambda_function.heavy_dispatcher.arn
  batch_size                         = 1
  function_response_types            = ["ReportBatchItemFailures"]
  maximum_batching_window_in_seconds = 0

  scaling_config {
    maximum_concurrency = var.heavy_dispatcher_max_concurrency
  }
}
