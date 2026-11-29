output "public_url" {
  description = "App URL (SPA + API). Put it in public_url and apply again after the first apply."
  value       = local.public_url
}

output "frontend_bucket" {
  description = "GitHub variable AWS_FRONTEND_BUCKET (frontend repo)."
  value       = aws_s3_bucket.frontend.bucket
}

output "cloudfront_distribution_id" {
  description = "GitHub variable AWS_CLOUDFRONT_DISTRIBUTION_ID (frontend repo)."
  value       = aws_cloudfront_distribution.app.id
}

output "api_function_name" {
  description = "GitHub variable AWS_API_FUNCTION (backend repo)."
  value       = aws_lambda_function.api.function_name
}

output "worker_function_name" {
  description = "GitHub variable AWS_WORKER_FUNCTION (backend repo)."
  value       = aws_lambda_function.worker.function_name
}

output "deploy_role_backend_arn" {
  description = "GitHub variable AWS_DEPLOY_ROLE_ARN (backend repo)."
  value       = aws_iam_role.deploy_backend.arn
}

output "deploy_role_frontend_arn" {
  description = "GitHub variable AWS_DEPLOY_ROLE_ARN (frontend repo)."
  value       = aws_iam_role.deploy_frontend.arn
}

output "email_dlq_url" {
  description = "Emails that failed 5 times end up here."
  value       = aws_sqs_queue.emails_dlq.url
}
