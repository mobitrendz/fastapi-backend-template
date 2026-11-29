---
icon: lucide/ship
---

# Deployment

## 🐳 Compose Architecture

The base `docker-compose.yaml` is **production-shaped**: no source mounts, no published database port, no admin UIs, and no Traefik dashboard.

| Service | Image | Role |
| :--- | :--- | :--- |
| **traefik** | `traefik:v3.6` | Reverse proxy (JSON access logs, backend health checks on `/health/ready`). |
| **db** | `postgres:18` | Primary database (internal network only). |
| **prestart** | app image | One-off job: `alembic upgrade head` + seed SUPER user, then exits. |
| **backend** | app image | Uvicorn, non-root (uid 10001), CPU/memory limits, health check. |

`docker-compose.override.yml` (loaded automatically by `docker compose up`) adds the development pieces: hot reload, DB port `5432`, pgAdmin, Mailpit and the Traefik dashboard.

```bash
# Production-style
docker compose -f docker-compose.yaml up -d --build

# Local development
docker compose up -d --build
```

## ✅ Production Checklist

| Setting | Why |
| :--- | :--- |
| `ENVIRONMENT=production` | Enables strict checks: the app **refuses to start** with `changethis` secrets or a `SECRET_KEY` shorter than 32 characters, and adds HSTS. |
| `SECRET_KEY` | `openssl rand -hex 32`. Rotating it signs every user out. |
| `ALLOWED_HOSTS` | Enables `TrustedHostMiddleware`, e.g. `api.example.com`. |
| `BACKEND_CORS_ORIGINS`, `FRONTEND_HOST` | The real frontend origin(s). |
| `RATE_LIMIT_STORAGE_URI=redis://…` | Shares rate limits across workers and replicas (memory is per process). |
| `FORWARDED_ALLOW_IPS` | Proxy addresses Uvicorn trusts for `X-Forwarded-For`. The Compose stack sets `*` because only Traefik can reach the API. |
| `WEB_CONCURRENCY` | Uvicorn worker count (default 2). |
| `SENTRY_DSN`, `OTEL_EXPORTER_OTLP_ENDPOINT` | Error tracking and tracing. |
| `POSTGRES_SSLMODE=verify-full` | For managed databases. |
| Update the Traefik `Host()` rule | `traefik/dynamic.yml` uses the `.test` domain. |

### TLS
Terminate TLS at Traefik (or your cloud load balancer). With Traefik, add an HTTPS entrypoint and an ACME resolver to the `traefik` command, for example:

```yaml
- "--entrypoints.websecure.address=:443"
- "--entrypoints.web.http.redirections.entrypoint.to=websecure"
- "--certificatesresolvers.le.acme.tlschallenge=true"
- "--certificatesresolvers.le.acme.email=ops@example.com"
- "--certificatesresolvers.le.acme.storage=/letsencrypt/acme.json"
```

Then add `tls: {certResolver: le}` and `entryPoints: [websecure]` to the router in `traefik/dynamic.yml`, publish port `443`, and mount a volume for `/letsencrypt`.

## 🏗️ Image

The multi-stage `Dockerfile`:

- installs locked dependencies with a pinned `uv` (no dev tools in the runtime image)
- runs as an unprivileged `app` user
- defines a `HEALTHCHECK` on `/health/live` and OCI labels
- starts Uvicorn with `--proxy-headers` and no `Server` header.

**Migrations are not run on container start.** Run the `prestart` job once per release (Compose does this automatically; on Kubernetes use a Job or Helm hook), so scaling to N replicas never races on schema changes.

```bash
docker build -t fastapi-backend:local .
```

## 🚀 Releases (GHCR)

Pushing a tag `vX.Y.Z` triggers `.github/workflows/release.yml`. It:

1. builds the image with BuildKit cache
2. pushes it to `ghcr.io/<owner>/<repo>` tagged `X.Y.Z`, `X.Y` and the commit SHA
3. attaches an **SBOM** and **max-mode provenance**, plus a GitHub build attestation
4. signs the image with **cosign** (keyless, via GitHub OIDC).

Verify a published image:

```bash
cosign verify ghcr.io/<owner>/<repo>:0.3.0 \
  --certificate-identity-regexp 'https://github.com/<owner>/<repo>/' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
gh attestation verify oci://ghcr.io/<owner>/<repo>:0.3.0 --owner <owner>
```

Deploying the image (ECS, Kubernetes, Fly.io, a VM with Compose, and so on) is environment-specific. Run the image's `/app/scripts/prestart.sh` as a one-off job first, then roll out the API.

## ☁️ AWS Free Tier (Lambda + CloudFront + Neon)

A public demo deployment that costs **$0** at demo traffic, even on an AWS account older than 12 months. It uses only Always Free services. AWS has no always-free PostgreSQL, so the database stays on Neon's free plan, which also runs on AWS. The reasoning is in [ADR 0005](adr/0005-serverless-free-tier-deployment.md).

```mermaid
flowchart LR
    B[Browser] --> CF[CloudFront]
    CF -- "default" --> S3[(S3: React SPA)]
    CF -- "/api/*, /health*, /docs<br/>+ X-Origin-Verify" --> API[Lambda api<br/>Web Adapter + Uvicorn]
    API --> DB[(Neon Postgres)]
    API -- queue_email --> Q[SQS emails + DLQ]
    Q --> W[Lambda worker]
    EB[EventBridge Scheduler<br/>daily] -- "job: purge" --> W
    W --> DB
    W --> SMTP[SMTP: SES or Gmail]
```

| Piece | Free allowance (per month) |
| :--- | :--- |
| Lambda (both functions) | 1M requests, 400,000 GB-seconds |
| CloudFront | 1 TB transfer, 10M requests (or the $0 flat-rate Free plan) |
| SQS | 1M requests. The idle queue poller uses about 650,000 of them. |
| EventBridge Scheduler, CloudWatch Logs | Free tier (logs are kept `log_retention_days`, 14 by default) |
| S3 | A few MB for the SPA build (a cent at most; covered by the CloudFront Free plan's S3 credit) |
| Neon | Free plan |

There is no VPC, NAT gateway, load balancer, RDS or ElastiCache, and nothing else that bills by the hour.

### What runs where

- **`api`** runs `app.main:app`, and **`worker`** runs `app.aws.worker:app`. Both come from the same zip (`scripts/build-lambda-zip.sh`, Python 3.12, arm64), behind the [AWS Lambda Web Adapter](https://github.com/awslabs/aws-lambda-web-adapter) layer.
- **One domain.** CloudFront sends `/api/*`, `/health*`, `/docs`, `/redoc` and `/openapi.json` to the API and everything else to the SPA, so Swagger UI is at `<public_url>/docs`.
- **Only CloudFront can call the API.** CloudFront adds a secret `X-Origin-Verify` header, and `CloudFrontOriginMiddleware` rejects requests without it with `403`. It also takes the client IP from `CloudFront-Viewer-Address`, so rate limits and the audit trail see the real viewer.
- **No post-response work is lost.** Lambda freezes as soon as a response is complete, so `DEFER_RESPONSE_UNTIL_COMPLETE=true` holds the response until the audit row is written.
- **Emails go through SQS.** The worker sends them. Failed messages are retried 5 times, then kept in the dead-letter queue for 14 days.
- **Migrations run in CI.** `.github/workflows/deploy-aws.yml` runs `scripts/prestart.sh` against Neon before it updates the functions. Schema changes must stay compatible with the running version ([ADR 0003](adr/0003-migrations-as-a-deploy-job.md)).

### First-time setup

1. **Neon:** create a project (or reuse an existing one). Copy the **direct** connection details: in the Neon dashboard, turn **Connection pooling** off so the host has no `-pooler`.
2. **Terraform** (≥ 1.10, with AWS credentials for your account):
    ```bash
    cd infra/aws
    cp terraform.tfvars.example terraform.tfvars   # fill in secrets and Neon details
    terraform init
    terraform apply
    ```
    Copy the `public_url` output (`https://dxxxx.cloudfront.net`) into `public_url` in `terraform.tfvars` and run `terraform apply` again. The first apply cannot know the URL yet, and `FRONTEND_HOST` and email links need it. If the account already has a GitHub OIDC provider, set `create_github_oidc_provider = false`.
3. **Backend repository:** create a GitHub environment named `production` and add these values:

    | Kind | Name | Value |
    | :--- | :--- | :--- |
    | Variable | `PUBLIC_URL` | `public_url` output |
    | Variable | `AWS_REGION` | Terraform `region` |
    | Variable | `AWS_DEPLOY_ROLE_ARN` | `deploy_role_backend_arn` output |
    | Variable | `AWS_API_FUNCTION`, `AWS_WORKER_FUNCTION` | `api_function_name`, `worker_function_name` outputs |
    | Variable | `POSTGRES_SERVER`, `POSTGRES_DB`, `POSTGRES_USER` | Neon direct endpoint |
    | Variable | `SUPER_USER_EMAIL` (optional: `SUPER_USER_NAME`, `PROJECT_NAME`, `STACK_NAME`) | Same values as in `terraform.tfvars` |
    | Secret | `SECRET_KEY`, `SUPER_USER_PASSWORD`, `POSTGRES_PASSWORD` | Same values as in `terraform.tfvars` |

4. **Frontend repository:** add its `production` environment variables (see the frontend's "Deploying the App" docs).
5. **Deploy:** push a `v*.*.*` tag, or run **Deploy to AWS** manually, in both repositories. The backend deploys only from a version tag on a commit in `master`: a manual run must select such a tag, not a branch. The backend job migrates and seeds Neon, uploads the zip to both functions, then checks `GET <public_url>/health/ready`.

### Email (optional)

Leave `smtp_host` empty to disable email. The app still works, but password-reset emails are skipped. To send email:

- **Amazon SES:** costs $0.10 per 1,000 emails. New SES accounts are in the *sandbox*: verify the sender and every recipient address, which is fine for a demo. Create SMTP credentials and use `smtp_host = "email-smtp.<region>.amazonaws.com"`, port 587.
- **Gmail:** free. Use `smtp.gmail.com`, port 587, and an app password.

### Limits to know before a demo

- **Cold starts:** the first request after a quiet period starts a new Lambda instance, and Neon's free compute also resumes from suspend. Open the app a minute before you present it.
- **Rate limits:** limits like `5/minute` on login are counted per Lambda instance (`memory://`), not globally.
- **Package size:** the zip must stay under 50 MB for a direct upload. The build script checks this.
- **Secrets:** they live in the Lambda environment and in Terraform's local `terraform.tfstate` (gitignored). Keep that file private.

### Manual catch-up and rollback

With the production `POSTGRES_*` (direct endpoint) and the other required settings exported:

```bash
uv run alembic current          # what the database is on
uv run alembic upgrade head     # apply pending migrations
uv run alembic downgrade -1     # roll back one revision
```

To roll back the code, run **Deploy to AWS** on the previous tag. The workflow runs as it exists in that tag.

## 🔄 CI Workflows

| Workflow | Purpose |
| :--- | :--- |
| `test-fastapi-backend-template.yml` | Prek hooks (Ruff, Mypy, Bandit, uv lock, docs build); tests on Python 3.12 and 3.13 |
| `test-coverage.yml` | Coverage (≥ 90%, branch-aware) and badge |
| `docker-compose-test.yml` | Tests inside the image; production stack smoke test (non-root, Traefik routing, login); Schemathesis fuzzing for 5xx errors |
| `contract-integrity.yml` | Committed `openapi.json` matches the code |
| `security.yml` | pip-audit, TruffleHog, CodeQL, Trivy (also weekly) |
| `release.yml` | Signed image with SBOM and provenance on tags |
| `docs.yml` | Builds and publishes this site |
| `deploy-aws.yml` | Migrates Neon and deploys both Lambda functions (version tags on `master`, pushed or run manually; see AWS Free Tier) |
| `infra.yml` | `terraform fmt`/`validate` and a Trivy misconfiguration scan for `infra/aws` |

Dependabot (`.github/dependabot.yml`) keeps Python, Actions and Docker dependencies current.

## 💾 Data

The database lives in the `postgres_data` volume. See [Operations](operations.md) for backups, retention and key rotation.
