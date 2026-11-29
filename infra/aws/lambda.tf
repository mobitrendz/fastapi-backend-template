# Two functions from the same zip (scripts/build-lambda-zip.sh):
#   api    - app.main:app behind a Function URL (only CloudFront may call it)
#   worker - app.aws.worker:app for queued emails and the scheduled purge
# The AWS Lambda Web Adapter layer runs Uvicorn and forwards each invocation.
# CI (deploy-aws.yml) uploads the real code; Terraform only creates a placeholder.

locals {
  public_url         = var.public_url != "" ? var.public_url : "https://${aws_cloudfront_distribution.app.domain_name}"
  adapter_layer_arn  = "arn:aws:lambda:${var.region}:753240598075:layer:LambdaAdapterLayerArm64:${var.lambda_adapter_layer_version}"
  api_function_name  = "${var.name}-api"
  work_function_name = "${var.name}-worker"
  worker_timeout     = 60

  app_environment = {
    ENVIRONMENT  = "production"
    PROJECT_NAME = var.project_name
    STACK_NAME   = var.stack_name
    # Same origin as the SPA (CloudFront), so CORS only needs this one origin.
    FRONTEND_HOST = var.public_url != "" ? var.public_url : "https://localhost"
    ALLOWED_HOSTS = "*" # Host is the Function URL; the origin secret guards access.

    SECRET_KEY          = var.secret_key
    SUPER_USER_NAME     = var.super_user_name
    SUPER_USER_EMAIL    = var.super_user_email
    SUPER_USER_PASSWORD = var.super_user_password

    POSTGRES_SERVER   = var.postgres_server
    POSTGRES_PORT     = tostring(var.postgres_port)
    POSTGRES_DB       = var.postgres_db
    POSTGRES_USER     = var.postgres_user
    POSTGRES_PASSWORD = var.postgres_password
    POSTGRES_SSLMODE  = var.postgres_sslmode
    PGSSLROOTCERT     = var.postgres_ssl_root_cert
    # One request per instance: a tiny pool keeps Neon's connection count low.
    DB_POOL_SIZE    = "2"
    DB_MAX_OVERFLOW = "0"

    SMTP_HOST         = var.smtp_host
    SMTP_PORT         = tostring(var.smtp_port)
    SMTP_USER         = var.smtp_user
    SMTP_PASSWORD     = var.smtp_password
    SMTP_TLS          = tostring(var.smtp_tls)
    EMAILS_FROM_EMAIL = var.emails_from_email
    EMAIL_QUEUE_URL   = aws_sqs_queue.emails.url

    AUDIT_RETENTION_DAYS = tostring(var.audit_retention_days)
    METRICS_ENABLED      = "false" # /metrics would be per instance
    LOG_LEVEL            = "INFO"

    DEFER_RESPONSE_UNTIL_COMPLETE = "true"
    ORIGIN_VERIFY_SECRET          = random_password.origin_verify.result

    # Lambda Web Adapter + Uvicorn
    AWS_LAMBDA_EXEC_WRAPPER      = "/opt/bootstrap"
    AWS_LWA_PORT                 = "8000"
    AWS_LWA_READINESS_CHECK_PATH = "/health/live"
    WEB_CONCURRENCY              = "1"
    FORWARDED_ALLOW_IPS          = "127.0.0.1"
    PYTHONDONTWRITEBYTECODE      = "1"
  }
}

resource "random_password" "origin_verify" {
  length  = 48
  special = false
}

data "archive_file" "placeholder" {
  type        = "zip"
  output_path = "${path.module}/.terraform/placeholder.zip"

  source {
    filename = "run.sh"
    content  = "#!/bin/sh\n# Placeholder until the first deploy uploads build/lambda.zip.\nexec python3 -m http.server 8000\n"
  }
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.api_function_name}"
  retention_in_days = var.log_retention_days
}

resource "aws_cloudwatch_log_group" "worker" {
  name              = "/aws/lambda/${local.work_function_name}"
  retention_in_days = var.log_retention_days
}

resource "aws_lambda_function" "api" {
  function_name = local.api_function_name
  role          = aws_iam_role.api.arn
  runtime       = "python3.12"
  architectures = ["arm64"]
  handler       = "run.sh"
  layers        = [local.adapter_layer_arn]
  memory_size   = var.lambda_memory_mb
  timeout       = 30

  filename         = data.archive_file.placeholder.output_path
  source_code_hash = data.archive_file.placeholder.output_base64sha256

  environment {
    variables = merge(local.app_environment, { APP_MODULE = "app.main:app" })
  }

  lifecycle {
    ignore_changes = [filename, source_code_hash]
  }

  depends_on = [aws_cloudwatch_log_group.api]
}

resource "aws_lambda_function" "worker" {
  function_name = local.work_function_name
  role          = aws_iam_role.worker.arn
  runtime       = "python3.12"
  architectures = ["arm64"]
  handler       = "run.sh"
  layers        = [local.adapter_layer_arn]
  memory_size   = var.lambda_memory_mb
  timeout       = local.worker_timeout

  filename         = data.archive_file.placeholder.output_path
  source_code_hash = data.archive_file.placeholder.output_base64sha256

  environment {
    variables = merge(local.app_environment, { APP_MODULE = "app.aws.worker:app" })
  }

  lifecycle {
    ignore_changes = [filename, source_code_hash]
  }

  depends_on = [aws_cloudwatch_log_group.worker]
}

# --- Public Function URL (CloudFront is the only intended caller) --------------------
resource "aws_lambda_function_url" "api" {
  function_name      = aws_lambda_function.api.function_name
  authorization_type = "NONE"
}

# Since October 2025 a public Function URL needs both statements.
resource "aws_lambda_permission" "api_url" {
  statement_id           = "FunctionURLAllowPublicAccess"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.api.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "api_url_invoke" {
  statement_id             = "FunctionURLInvokeAllowPublicAccess"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.api.function_name
  principal                = "*"
  invoked_via_function_url = true
}
