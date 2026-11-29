# FastAPI Enterprise Backend Template

<a href="https://github.com/mobitrendz/fastapi-backend-template/actions/workflows/docker-compose-test.yml" target="_blank"><img src="https://github.com/mobitrendz/fastapi-backend-template/actions/workflows/docker-compose-test.yml/badge.svg?branch=develop" alt="Docker Validation"></a>
<a href="https://github.com/mobitrendz/fastapi-backend-template/actions/workflows/test-fastapi-backend-template.yml" target="_blank"><img src="https://github.com/mobitrendz/fastapi-backend-template/actions/workflows/test-fastapi-backend-template.yml/badge.svg?branch=develop" alt="Backend Code Quality"></a>
<a href="https://github.com/mobitrendz/fastapi-backend-template/actions/workflows/contract-integrity.yml" target="_blank"><img src="https://github.com/mobitrendz/fastapi-backend-template/actions/workflows/contract-integrity.yml/badge.svg?branch=develop" alt="Contract Integrity"></a>
<a href="https://github.com/mobitrendz/fastapi-backend-template/actions/workflows/test-coverage.yml" target="_blank"><img src="coverage.svg" alt="Coverage"></a>

An enterprise-grade, async FastAPI template under active development. It provides a modular foundation with role-based access control, structured observability, audit logging, and automated quality gates, ready to be paired with the companion React and Expo frontends.

> [!IMPORTANT]
> This project is in **Active Development (Beta)**. New features and fixes land frequently. It follows enterprise conventions, but evaluate it thoroughly before using it in critical production environments.

**📚 Full documentation:** [mobitrendz.github.io/fastapi-backend-template](https://mobitrendz.github.io/fastapi-backend-template/)

---

## 📑 Table of Contents

- [Key Features](#-key-features)
- [Architecture](#️-architecture)
- [Tech Stack](#️-tech-stack)
- [API Overview](#-api-overview)
- [Security & RBAC](#️-security--rbac)
- [Prerequisites](#-prerequisites)
- [Getting Started (Docker)](#-getting-started-docker)
- [Hybrid Setup (Native API + Docker Services)](#-hybrid-setup-native-api--docker-services)
- [Development Workflow](#️-development-workflow)
- [Database Migrations](#️-database-migrations-alembic)
- [CI/CD](#-cicd)
- [Documentation](#-documentation-zensical)
- [Related Projects](#-related-projects)

---

## 🌟 Key Features

- **Async-first stack**: FastAPI + SQLModel on PostgreSQL 18 with the `psycopg` 3 driver, pooled async sessions and statement timeouts.
- **Role-Based Access Control**: `SUPER`, `ADMIN` and `USER` roles; one policy module (`app/services/users.py`) covered by a full role-by-role test matrix.
- **Authentication**: OAuth2 password flow, short-lived access tokens plus refresh tokens, logout everywhere, and token revocation via `token_version`. Tokens are typed and carry `iss`/`aud`/`jti` claims. Argon2 hashing with transparent rehash.
- **Account Security**: lockout after repeated failures, password reuse prevention (history), single-use password-reset tokens, timing-safe login, case-insensitive unique emails, rate limits on auth endpoints.
- **Consistent Errors**: RFC 9457 Problem Details (`application/problem+json`) for every error; unhandled errors are hidden from clients and stored with stack trace and request ID.
- **Audit Trail**: pure-ASGI middleware records each API request as a user activity after the response is sent; probes and docs are skipped; a retention job prunes old rows.
- **Observability**: JSON logs for all loggers with `request_id` / `user_id` / `trace_id`, Prometheus `/metrics`, opt-in **OpenTelemetry** tracing and **Sentry**, and `/health/live` + `/health/ready` probes.
- **Hardened HTTP**: request IDs, security headers (CSP, HSTS, nosniff, frame denial), optional trusted-host checks, GZip, proxy-aware client IPs.
- **Transactional Email**: MJML templates (compiled HTML committed, autoescaped) sent via background tasks (or an SQS queue on AWS); Mailpit locally.
- **Production-shaped Containers**: non-root image with a health check; migrations run as a separate `prestart` job; Traefik with health-checked routing; dev tooling isolated in the Compose override.
- **Quality & Supply Chain**: Ruff, strict Mypy, Bandit, 246 tests (about 98% branch coverage) against real migrations, Schemathesis API fuzzing, an OpenAPI contract check, pip-audit, TruffleHog, CodeQL, Trivy, Dependabot, and signed GHCR images with SBOM and provenance.
- **Optional AWS Free-Tier Deployment**: Terraform for Lambda, CloudFront, S3 and SQS, with Neon for PostgreSQL and a GitHub Actions deploy that migrates first. See [AWS Free Tier](docs/deployment.md#️-aws-free-tier-lambda--cloudfront--neon).
- **AI-Assisted Development**: one rule set for all assistants in [AGENTS.md](AGENTS.md) (imported by [GEMINI.md](GEMINI.md)); see the [AI Development guide](docs/ai-development.md).

---

## 🏗️ Architecture

The template follows a **Layered Modular Architecture**:

1. **API Layer (`app/api`)**: Versioned routers (`/api/v1`) handling request validation, auth dependencies, and OpenAPI docs.
2. **Service Layer (`app/services`)**: Business logic and authorization policy: authentication flows, user-management RBAC and dashboard aggregation.
3. **CRUD Layer (`app/crud`)**: Atomic, reusable database operations.
4. **Model Layer (`app/models`)**: SQLModel definitions used both as DB tables and as API DTOs.
5. **Core Layer (`app/core`)**: Configuration, security, error format, email, logging, telemetry, and rate limiting.

```text
app/
├── api/
│   ├── deps.py              # Auth & RBAC dependencies (CurrentUser, AllowSuper, ...)
│   ├── health.py            # /health, /health/live, /health/ready
│   └── v1/
│       ├── router.py        # Mounts all v1 routers
│       └── endpoints/       # login, users, todos, activities, dashboard, admin_dashboard
├── aws/                     # worker.py: Lambda worker for queued emails and the audit purge
├── core/                    # config, security, exceptions, email, logger, telemetry, limiter
├── crud/                    # user, todo, activity, system_log (no HTTP; only ToDo visibility rules)
├── db/                      # database.py, initial_data.py (seed), maintenance.py (retention)
├── email-templates/         # MJML sources (src/) and compiled HTML (build/)
├── middleware/              # request_context, activity_logger; cloudfront_origin, complete_after_app (AWS) (pure ASGI)
├── models/                  # SQLModel tables & DTOs, pagination
├── services/                # auth, users (RBAC policy), dashboards
└── main.py                  # create_app(): middleware, error handlers, routers, telemetry
alembic/                     # Migration environment & versions
infra/aws/                   # Terraform for the AWS free-tier deployment
scripts/                     # prestart.sh, build-email-templates.sh, export-openapi.py, build-lambda-zip.sh, lambda/run.sh
tests/                       # api/, aws/, core/, db/, middleware/ (Testcontainers + real migrations)
traefik/                     # dynamic.yml (prod routes), dynamic.local.yml (dev routes)
docs/                        # Zensical docs, operations runbook, ADRs
```

See [docs/architecture.md](docs/architecture.md) for a deeper walkthrough.

---

## 🛠️ Tech Stack

| Category | Key Dependencies | Purpose |
| :--- | :--- | :--- |
| **Core Framework** | `FastAPI`, `SQLModel`, `Pydantic Settings`, `fastapi-pagination` | Async API development with unified data models and validated configuration. |
| **Data Persistence** | `PostgreSQL 18`, `Alembic`, `psycopg[binary]` | Database engine, schema migrations, and the modern PostgreSQL driver. |
| **Security** | `argon2-cffi`, `PyJWT`, `SlowAPI`, `Bandit` | Password hashing, typed JWTs, rate limiting, and security linting. |
| **Observability** | `Structlog`, `prometheus-fastapi-instrumentator`, `OpenTelemetry`, `Sentry` | Structured logs, metrics, distributed tracing, and error tracking. |
| **Email** | `emails`, `Jinja2`, MJML | Templated transactional email. |
| **AWS (optional)** | Lambda + Lambda Web Adapter, CloudFront, S3, SQS (`boto3`), EventBridge Scheduler, Terraform, Neon | Free-tier deployment of the API and the React app. |
| **Testing** | `Pytest`, `pytest-asyncio`, `Testcontainers`, `Hypothesis`, `HTTPX`, Schemathesis | Async integration tests on real PostgreSQL, property-based tests, and API fuzzing. |
| **Profiling** | `py-spy`, `Scalene` | CPU and memory profiling. |
| **Developer Experience** | `uv`, `Ruff`, `Mypy`, `Prek`, `Zensical`, `debugpy` | Dependency management, lint/format, type checking, Git hooks, docs, and debugging. |
| **Infrastructure** | Docker Compose, Traefik v3.6, pgAdmin, Mailpit | Orchestration, routing, DB admin, and email capture. |

---

## 🔌 API Overview

All versioned routes live under `API_V1_STR` (default `/api/v1`). Interactive docs are at `/docs` (Swagger UI) and `/redoc`.

| Area | Prefix | Endpoints | Access |
| :--- | :--- | :--- | :--- |
| **Login** | `/login` | `POST /access-token`, `POST /refresh-token`, `POST /logout`, `GET /current-user`, `POST /signup`, `POST /password-recovery`, `POST /reset-password` | Public / Authenticated |
| **Users** | `/users` | `GET /` (paginated, `?email=`), `POST /`, `GET\|PATCH /me`, `GET /me/password-history`, `PATCH /password`, `GET\|PATCH\|DELETE /{id}` | Role-dependent |
| **ToDos** | `/todos` | `GET /` (`skip`, `limit`), `POST /`, `GET\|PATCH\|DELETE /{id}` | Any role (scoped by owner) |
| **Activities** | `/activities` | `GET /me`, `GET /` (paginated) | Authenticated / SUPER |
| **Dashboard** | `/dashboard` | `GET /stats` | SUPER |
| **Admin Dashboard** | `/admin/dashboard` | `GET /stats`, `GET /logs`, `GET /error-test`, `POST /test-email` | SUPER / ADMIN (`stats` only) |

Outside the versioned API: `GET /health` (alias of `/health/live`), `GET /health/ready`, `GET /metrics`.

**Errors** use RFC 9457 Problem Details: `{"type", "title", "status", "detail", "instance"}`. For `422` responses, `detail` is the list of field errors.

**Rate limits**: `access-token` and `signup` 5/min, `reset-password` 5/min, `password-recovery` 3/min, `refresh-token` 30/min. They are disabled under pytest. Use `RATE_LIMIT_STORAGE_URI=redis://…` to share limits across workers.

The committed [openapi.json](openapi.json) is the API contract (the React template generates its client from it). CI fails if it drifts; see [CI/CD](#-cicd).

---

## 🛡️ Security & RBAC

Access control uses FastAPI dependencies defined in [app/api/deps.py](app/api/deps.py).

### User Roles
- **SUPER**: Full system access, including activities, system logs, and the SUPER dashboard. The first SUPER user is seeded from `SUPER_USER_*` in `.env`.
- **ADMIN**: Can manage regular users (create, view, update, deactivate, delete) and view admin dashboard stats. Cannot view SUPER users, manage other admins, or change roles.
- **USER**: Can manage their own profile, password, and ToDo lists.

### Usage in Routes
```python
from app.api.deps import AllowAdmin, AllowSuper, AllowSuperOrAdmin, CurrentUser

@router.get("/admin-only")
async def secure_route(current_user: AllowSuperOrAdmin):
    return {"message": f"Hello, {current_user.role}!"}
```

Available dependencies: `CurrentUser`, `AllowSuper`, `AllowAdmin`, `AllowUser`, `AllowAdminAndUser`, `AllowSuperOrAdmin`, `AllowAnyRole`. Route dependencies are a coarse filter; fine-grained rules (who may view or manage whom) live in [app/services/users.py](app/services/users.py).

See [docs/user-management.md](docs/user-management.md) for the permission matrix, token lifecycle, lockout and password-reset flow.

Report vulnerabilities as described in [SECURITY.md](SECURITY.md).

---

## 📋 Prerequisites

### 📦 uv
- **macOS/Linux**:
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
- **Windows**:
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```
- More info: <a href="https://docs.astral.sh/uv/getting-started/installation/" target="_blank">uv Installation Guide</a>

The project targets **Python 3.12** (see `.python-version`). uv installs it automatically if needed.

### 🐳 Docker & Docker Compose
- **Desktop (macOS/Windows/Linux)**: <a href="https://docs.docker.com/get-docker/" target="_blank">Install Docker Desktop</a>
- **Linux (Engine only)**: <a href="https://docs.docker.com/engine/install/" target="_blank">Install Docker Engine</a>

---

## 🏁 Getting Started (Docker)

### 1. Clone the Repository
```bash
git clone git@github.com:mobitrendz/fastapi-backend-template.git
cd fastapi-backend-template
```

### 2. Configure the Environment
```bash
cp .env.example .env
```

At minimum, change these values in `.env`:
- `SECRET_KEY`: generate one with `openssl rand -hex 32`
- `POSTGRES_PASSWORD`
- `SUPER_USER_EMAIL` / `SUPER_USER_PASSWORD`: the initial SUPER account
- `PGADMIN_PASSWORD`

Optional: `SENTRY_DSN` enables Sentry, `OTEL_EXPORTER_OTLP_ENDPOINT` enables tracing, and `FRONTEND_HOST` / `BACKEND_CORS_ORIGINS` configure the frontend integration. With `ENVIRONMENT=staging` or `production`, the app **refuses to start** while placeholder secrets remain. All variables are described in the <a href="https://mobitrendz.github.io/fastapi-backend-template/development/#environment-configuration" target="_blank">Environment Configuration</a> docs.

### 3. Map the Local Domains
Traefik routes services through `.test` domains. Add this line to `/etc/hosts`:
```text
127.0.0.1 traefik.fastapi-template.test api.fastapi-template.test pgadmin.fastapi-template.test mail.fastapi-template.test
```

### 4. Launch the Stack
```bash
docker compose up --build
```

This starts PostgreSQL, then runs the `prestart` container (`alembic upgrade head` plus seeding the super user), then starts the API with hot reload. Traefik, pgAdmin, and Mailpit start alongside them.

To run the production-shaped base stack (no hot reload, no published DB port, no pgAdmin, Mailpit or Traefik dashboard):
```bash
docker compose -f docker-compose.yaml up --build
```

### 5. Access the Services

| Service | Traefik URL | Direct URL |
| :--- | :--- | :--- |
| API docs (Swagger) | http://api.fastapi-template.test/docs | http://localhost:8000/docs |
| Health (live / ready) | http://api.fastapi-template.test/health/ready | http://localhost:8000/health/ready |
| Prometheus metrics | http://api.fastapi-template.test/metrics | http://localhost:8000/metrics |
| pgAdmin | http://pgadmin.fastapi-template.test | http://localhost:5050 |
| Mailpit | http://mail.fastapi-template.test | http://localhost:8025 |
| Traefik dashboard | http://traefik.fastapi-template.test | – |

Log in to pgAdmin with `PGADMIN_EMAIL` / `PGADMIN_PASSWORD`. Log in to the API with `SUPER_USER_EMAIL` / `SUPER_USER_PASSWORD`.

---

## 💻 Hybrid Setup (Native API + Docker Services)

For faster iteration, you can run the infrastructure in Docker and the API natively:

1. **Start the supporting services**:
   ```bash
   docker compose up -d db pgadmin mailpit
   ```
2. **Check that `.env` points at localhost** (the defaults in `.env.example`):
   ```dotenv
   POSTGRES_SERVER="localhost"
   SMTP_HOST="localhost"
   ```
3. **Install dependencies, migrate, and run**:
   ```bash
   uv sync                          # installs app + dev dependencies into .venv
   uv run alembic upgrade head      # apply migrations
   uv run fastapi dev --host 0.0.0.0  # hot-reload server on :8000
   ```
   With `ENVIRONMENT=local`, the super user is seeded automatically when the app starts.

A VS Code debug configuration is included in [.vscode/launch.json](.vscode/launch.json).

---

## 🛠️ Development Workflow

### Git Hooks (Prek)
Install the hooks once after cloning:
```bash
uv run prek install
uv run prek run --all-files   # run every hook manually
```
On each commit, the hooks run whitespace/YAML checks, Ruff (lint + format), Mypy, Bandit, a `uv lock` sync, and a Zensical docs build.

### Linting & Formatting (Ruff)
```bash
uv run ruff check .          # lint
uv run ruff check --fix .    # auto-fix
uv run ruff format .         # format
```

### Static Type Checking (Mypy)
```bash
uv run mypy app
```

### Security Analysis (Bandit)
```bash
uv run bandit -c pyproject.toml -r app
```

### Tests
```bash
uv run pytest
```
Docker must be running. The suite starts PostgreSQL 18 with Testcontainers, builds the schema by running **every Alembic migration**, fails on model/migration drift (`alembic check`), and enforces ≥ 90% branch coverage. Tests are grouped by feature under `tests/api`, `tests/aws`, `tests/core`, `tests/db` and `tests/middleware`.

### Updating the API Contract
After changing routes or schemas, regenerate and commit `openapi.json`:
```bash
uv run python scripts/export-openapi.py openapi.json
```

---

## 🗄️ Database Migrations (Alembic)

All schema changes must go through Alembic migrations. Make sure the `db` service is running first.

```bash
# Generate a migration after editing models in app/models/
uv run alembic revision --autogenerate -m "description of changes"

# Apply all pending migrations
uv run alembic upgrade head

# Roll back the last migration
uv run alembic downgrade -1
```

Review autogenerated scripts before committing them, including a working `downgrade()`. Check that models and migrations agree with `uv run alembic check`. In Docker, migrations run once per deploy through the `prestart` job, never on API container start.

---

## 🚦 CI/CD

GitHub Actions workflows in [.github/workflows](.github/workflows):

| Workflow | What it checks |
| :--- | :--- |
| **Backend Code Quality** | All Prek hooks (Ruff, Mypy, Bandit, lockfile, docs build); tests on Python 3.12 and 3.13 |
| **Test Coverage** | Branch coverage ≥ 90%; updates `coverage.svg` |
| **Docker Validation** | Tests inside the image; production-stack smoke test (non-root, Traefik, login); Schemathesis fuzzing for 5xx errors |
| **Contract Integrity** | Committed `openapi.json` matches the code |
| **Security** | pip-audit (dependencies), TruffleHog (secrets), CodeQL (code), Trivy (image); also weekly |
| **Release Image** | On `v*` tags: GHCR image with SBOM and provenance, cosign-signed |
| **Documentation** | Builds and deploys the Zensical site (on `master`) |
| **Deploy to AWS** | On `v*.*.*` tags on `master` (pushed or run manually): migrates Neon, updates both Lambda functions, smoke test |
| **Infrastructure** | For `infra/` changes: `terraform fmt` and `validate`, Trivy misconfiguration scan |

Dependabot keeps Python, GitHub Actions and Docker dependencies up to date. See [docs/deployment.md](docs/deployment.md) for the production checklist, TLS and releases, and [docs/operations.md](docs/operations.md) for backups, retention and incident handling.

---

## 📚 Documentation (Zensical)

The docs are built with **Zensical**, a Rust-powered static site generator. Sources live in [docs/](docs/).

- **Live site**: [https://mobitrendz.github.io/fastapi-backend-template/](https://mobitrendz.github.io/fastapi-backend-template/)
- **Serve locally**: `uv run zensical serve` (http://localhost:3000)
- **Build**: `uv run zensical build`

Guides: [Architecture](docs/architecture.md) · [Tech Stack](docs/tech-stack.md) · [Development](docs/development.md) · [User Management](docs/user-management.md) · [Deployment](docs/deployment.md) · [Operations](docs/operations.md) · [Decisions (ADRs)](docs/adr/index.md) · [AI Development](docs/ai-development.md)

---

## 🔗 Related Projects

- **[React Frontend Template](https://github.com/mobitrendz/react-frontend-template)**: React 19, Vite, and Tailwind CSS, pre-configured to consume this API and its standardized error formats.
- **[Expo Mobile App Template](https://github.com/mobitrendz/expo-mobile-template)**: A companion mobile client built with Expo.

---

## 🤝 Contributing
Contributions are welcome. See the [Contributing Guide](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md) for the project rules. For bugs or feature requests, please open an issue on GitHub. Report security issues as described in [SECURITY.md](SECURITY.md).

## 📝 Release Notes
See [release-notes.md](release-notes.md) for the change history.

## ⚖️ License
Licensed under the [MIT License](LICENSE).

## 💡 Inspiration
Inspired by the official <a href="https://github.com/fastapi/full-stack-fastapi-template" target="_blank">full-stack-fastapi-template</a>. This template builds on its ideas with a modern toolchain, stronger observability, audit logging, granular RBAC, and AI-assisted developer workflows.
