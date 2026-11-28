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

Dependabot (`.github/dependabot.yml`) keeps Python, Actions and Docker dependencies current.

## 💾 Data

The database lives in the `postgres_data` volume. See [Operations](operations.md) for backups, retention and key rotation.
