# Emails: API -> SQS -> worker. Failed messages are retried, then kept in the DLQ.
# Note: an SQS event source mapping long-polls even when idle (roughly 650,000
# requests a month); the Always Free tier includes 1,000,000.

resource "aws_sqs_queue" "emails_dlq" {
  name                      = "${var.name}-emails-dlq"
  message_retention_seconds = 1209600 # 14 days
  sqs_managed_sse_enabled   = true
}

resource "aws_sqs_queue" "emails" {
  name                       = "${var.name}-emails"
  visibility_timeout_seconds = 6 * local.worker_timeout
  message_retention_seconds  = 345600 # 4 days
  receive_wait_time_seconds  = 20
  sqs_managed_sse_enabled    = true

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.emails_dlq.arn
    maxReceiveCount     = 5
  })
}

resource "aws_lambda_event_source_mapping" "emails" {
  event_source_arn                   = aws_sqs_queue.emails.arn
  function_name                      = aws_lambda_function.worker.arn
  batch_size                         = 10
  maximum_batching_window_in_seconds = 0
  function_response_types            = ["ReportBatchItemFailures"]
}

# Daily audit purge (app.db.maintenance) via EventBridge Scheduler.
resource "aws_scheduler_schedule" "purge" {
  name                = "${var.name}-audit-purge"
  schedule_expression = var.purge_schedule

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.worker.arn
    role_arn = aws_iam_role.scheduler.arn
    input    = jsonencode({ job = "purge" })

    retry_policy {
      maximum_retry_attempts = 2
    }
  }
}
