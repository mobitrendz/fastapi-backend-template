# --- Deployment ----------------------------------------------------------------
variable "name" {
  description = "Prefix for every AWS resource name."
  type        = string
  default     = "fastapi-template"
}

variable "region" {
  description = "AWS region for Lambda, SQS and S3 (CloudFront is global)."
  type        = string
  default     = "us-east-1"
}

variable "public_url" {
  description = "Public HTTPS URL of the app (the CloudFront URL from the first apply, no trailing slash). Used for FRONTEND_HOST and email links."
  type        = string
  default     = ""
}

variable "lambda_adapter_layer_version" {
  description = "Version of the public AWS Lambda Web Adapter arm64 layer (see https://github.com/awslabs/aws-lambda-web-adapter)."
  type        = number
  default     = 27
}

variable "lambda_memory_mb" {
  description = "Memory (and proportional CPU) for both functions. 400,000 GB-seconds per month are free."
  type        = number
  default     = 1024
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention for both functions."
  type        = number
  default     = 14
}

variable "purge_schedule" {
  description = "EventBridge Scheduler expression (UTC) for the audit purge job."
  type        = string
  default     = "cron(0 3 * * ? *)"
}

# --- GitHub Actions (OIDC) ---------------------------------------------------------
variable "github_owner" {
  description = "GitHub user or organization that owns both repositories."
  type        = string
  default     = "mobitrendz"
}

variable "backend_repo" {
  description = "Backend repository name."
  type        = string
  default     = "fastapi-backend-template"
}

variable "frontend_repo" {
  description = "Frontend repository name."
  type        = string
  default     = "react-frontend-template"
}

variable "github_environment" {
  description = "GitHub environment the deploy jobs run in; only these jobs can assume the deploy roles."
  type        = string
  default     = "production"
}

variable "create_github_oidc_provider" {
  description = "Create the GitHub OIDC identity provider. Set to false if the account already has one."
  type        = bool
  default     = true
}

# --- Application settings (app/core/config.py) -----------------------------------
variable "project_name" {
  type    = string
  default = "FastAPI Backend Template"
}

variable "stack_name" {
  type    = string
  default = "fastapi-backend-template"
}

variable "secret_key" {
  description = "JWT signing key, at least 32 characters (openssl rand -hex 32)."
  type        = string
  sensitive   = true
}

variable "super_user_name" {
  type    = string
  default = "Admin"
}

variable "super_user_email" {
  type = string
}

variable "super_user_password" {
  type      = string
  sensitive = true
}

# --- Database (Neon) ---------------------------------------------------------------
variable "postgres_server" {
  description = "Neon host. Use the direct endpoint, not the -pooler one."
  type        = string
}

variable "postgres_port" {
  type    = number
  default = 5432
}

variable "postgres_db" {
  type = string
}

variable "postgres_user" {
  type = string
}

variable "postgres_password" {
  type      = string
  sensitive = true
}

variable "postgres_sslmode" {
  description = "verify-full checks Neon's certificate against the CA bundle below; require only encrypts."
  type        = string
  default     = "verify-full"
}

variable "postgres_ssl_root_cert" {
  description = "CA bundle on the Lambda python3.12 runtime (Amazon Linux 2023)."
  type        = string
  default     = "/etc/pki/tls/certs/ca-bundle.crt"
}

# --- Email (optional) --------------------------------------------------------------
variable "smtp_host" {
  description = "SMTP host, e.g. email-smtp.<region>.amazonaws.com (SES) or smtp.gmail.com. Empty disables email."
  type        = string
  default     = ""
}

variable "smtp_port" {
  type    = number
  default = 587
}

variable "smtp_user" {
  type    = string
  default = ""
}

variable "smtp_password" {
  type      = string
  default   = ""
  sensitive = true
}

variable "smtp_tls" {
  description = "STARTTLS (port 587)."
  type        = bool
  default     = true
}

variable "emails_from_email" {
  description = "Sender address. With SES it must be a verified identity."
  type        = string
  default     = ""
}

variable "audit_retention_days" {
  type    = number
  default = 90
}
