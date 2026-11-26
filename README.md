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

- **Async-first stack**: FastAPI + SQLModel on PostgreSQL 18 with the `psycopg` 3 driver and async sessions.
- **Role-Based Access Control**: `SUPER`, `ADMIN` and `USER` roles enforced through reusable FastAPI dependencies.
- **Authentication**: OAuth2 password flow with JWT (HS256), Argon2 password hashing, public signup, password recovery by email, and password history.
- **Audit & Error Logging**: Middleware records every request as a user activity, and a global exception handler saves unhandled errors (with stack traces) to a `system_log` table that SUPER users can browse.
- **Observability**: Structured logging with **Structlog**, Prometheus metrics at `/metrics`, and optional **Sentry** error tracking.
- **API Standards**: Uniform pagination (`fastapi-pagination`), standardized error response models, and **rate limiting** on auth endpoints (SlowAPI).
- **Dashboards**: Statistics endpoints for SUPER users and for admins.
- **Transactional Email**: MJML email templates (new account, password reset, test email), captured locally by MailCatcher.
- **Full-Stack Orchestration**: Docker Compose with PostgreSQL, a migration/seed `prestart` container, **Traefik** reverse proxy, and dev-only pgAdmin and MailCatcher.
- **Quality Gates**: Ruff, Mypy (strict), Bandit, Pytest with coverage, property-based tests (Hypothesis), and an OpenAPI contract drift check, all run in CI and in local Git hooks via **Prek**.
- **AI-Assisted Development**: Repository guidance for **Google Antigravity** and **Gemini CLI** (see [GEMINI.md](GEMINI.md) and the [AI Development guide](docs/ai-development.md)).

---

## 🏗️ Architecture

The template follows a **Layered Modular Architecture**:

1. **API Layer (`app/api`)**: Versioned routers (`/api/v1`) handling request validation, auth dependencies, and OpenAPI docs.
2. **Service Layer (`app/services`)**: Business logic that orchestrates several CRUD operations (e.g. dashboard aggregation).
3. **CRUD Layer (`app/crud`)**: Atomic, reusable database operations.
4. **Model Layer (`app/models`)**: SQLModel definitions used both as DB tables and as API DTOs.
5. **Core Layer (`app/core`)**: Configuration, security, logging, and rate limiting.

```text
app/
├── api/
│   ├── deps.py              # Auth & RBAC dependencies (CurrentUser, AllowSuper, ...)
│   └── v1/
│       ├── router.py        # Mounts all v1 routers
│       └── endpoints/       # login, users, todos, activities, dashboard, admin_dashboard, welcome
├── core/                    # config.py, security.py, logger.py, limiter.py
├── crud/                    # user, todo, activity, system_log
├── db/                      # database.py (async engine/session), initial_data.py (seeding)
├── email-templates/         # MJML sources
├── middleware/              # activity_logger.py
├── models/                  # SQLModel tables & schemas
├── services/                # dashboard, admin_dashboard
└── main.py                  # App factory, middleware, exception handling, /health
alembic/                     # Migration environment & versions
scripts/prestart.sh          # Runs migrations and seeds the super user
tests/                       # Pytest suite (api, crud, core, db, middleware)
traefik/                     # Traefik dynamic config (base & local)
docs/                        # Zensical documentation source
```

See [docs/architecture.md](docs/architecture.md) for a deeper walkthrough.

---

## 🛠️ Tech Stack

| Category | Key Dependencies | Purpose |
| :--- | :--- | :--- |
| **Core Framework** | `FastAPI`, `SQLModel`, `Pydantic Settings` | Async API development with unified data models and validated configuration. |
| **Data Persistence** | `PostgreSQL 18`, `Alembic`, `psycopg[binary]` | Database engine, schema migrations, and the modern PostgreSQL driver. |
| **Security** | `pwdlib[argon2]`, `PyJWT`, `Bandit` | Password hashing, token authentication, and security linting. |
| **Observability** | `Structlog`, `prometheus-fastapi-instrumentator`, `Sentry`, `Rich` | Structured logs, metrics, error tracking, and readable console output. |
| **Resilience** | `Tenacity`, `SlowAPI` | Retries for transient failures and request rate limiting. |
| **Email** | `emails`, `Jinja2`, MJML | Templated transactional email. |
| **Testing** | `Pytest`, `pytest-asyncio`, `Testcontainers`, `Hypothesis`, `HTTPX` | Async integration tests, isolated infrastructure, and property-based testing. |
| **Profiling** | `py-spy`, `Scalene` | CPU and memory profiling. |
| **Developer Experience** | `uv`, `Ruff`, `Mypy`, `Prek`, `Zensical`, `debugpy` | Dependency management, lint/format, type checking, Git hooks, docs, and debugging. |
| **Infrastructure** | Docker Compose, Traefik v3, pgAdmin, MailCatcher | Local orchestration, routing, DB admin, and email capture. |

---

## 🔌 API Overview

All versioned routes live under `API_V1_STR` (default `/api/v1`). Interactive docs are at `/docs` (Swagger UI) and `/redoc`.

| Area | Prefix | Highlights | Access |
| :--- | :--- | :--- | :--- |
| **Login** | `/login` | `POST /access-token`, `POST /signup`, `POST /password-recovery/{email}`, `GET /current-user` | Public / Authenticated |
| **Users** | `/users` | List, create, get by ID/email, update, delete, `PATCH /password`, `GET /me/password-history` | Role-dependent |
| **ToDos** | `/todos` | Full CRUD, scoped to the owner | Any role |
| **Activities** | `/activities` | `GET /me` (own activity), `GET /` (all, paginated) | Authenticated / SUPER |
| **Dashboard** | `/dashboard` | `GET /stats` | SUPER |
| **Admin Dashboard** | `/admin/dashboard` | `GET /stats`, `GET /logs` (system logs), `GET /error-test` | SUPER / ADMIN (logs & error-test: SUPER) |
| **Welcome** | `/` | Welcome message, `GET /checkDBConnection`, `GET /getEnvironment` | Public |

Non-versioned routes: `GET /health`, `GET /metrics` (Prometheus), and `POST /test-email/`.

Rate limits apply to `access-token` and `signup` (5/minute) and `password-recovery` (3/minute). They are turned off automatically under pytest.

The committed [openapi.json](openapi.json) is the API contract. CI fails if it drifts from the generated schema (see [CI/CD](#-cicd)).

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

Available dependencies: `CurrentUser`, `AllowSuper`, `AllowAdmin`, `AllowUser`, `AllowAdminAndUser`, `AllowSuperOrAdmin`, `AllowAnyRole`, `AllowTodo`.

See [docs/user-management.md](docs/user-management.md) and [SECURITY.md](SECURITY.md) for details and vulnerability reporting.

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

Optional: `SENTRY_DSN` enables Sentry, and `FRONTEND_HOST` / `BACKEND_CORS_ORIGINS` configure the frontend integration. All variables are described in the <a href="https://mobitrendz.github.io/fastapi-backend-template/development/#environment-configuration" target="_blank">Environment Configuration</a> docs.

### 3. Map the Local Domains
Traefik routes services through `.test` domains. Add this line to `/etc/hosts`:
```text
127.0.0.1 traefik.fastapi-template.test api.fastapi-template.test pgadmin.fastapi-template.test mail.fastapi-template.test
```

### 4. Launch the Stack
```bash
docker compose up --build
```

This starts PostgreSQL, then runs the `prestart` container (`alembic upgrade head` plus seeding the super user), then starts the API with hot reload. Traefik, pgAdmin, and MailCatcher start alongside them.

To run the base stack without the dev overrides (no hot reload, pgAdmin, or MailCatcher):
```bash
docker compose -f docker-compose.yaml up --build
```

### 5. Access the Services

| Service | Traefik URL | Direct URL |
| :--- | :--- | :--- |
| API docs (Swagger) | http://api.fastapi-template.test/docs | http://localhost:8000/docs |
| Health check | http://api.fastapi-template.test/health | http://localhost:8000/health |
| Prometheus metrics | http://api.fastapi-template.test/metrics | http://localhost:8000/metrics |
| pgAdmin | http://pgadmin.fastapi-template.test | http://localhost:5050 |
| MailCatcher | http://mail.fastapi-template.test | http://localhost:1080 |
| Traefik dashboard | http://traefik.fastapi-template.test:8080 | http://localhost:8080 |

Log in to pgAdmin with `PGADMIN_EMAIL` / `PGADMIN_PASSWORD`. Log in to the API with `SUPER_USER_EMAIL` / `SUPER_USER_PASSWORD`.

---

## 💻 Hybrid Setup (Native API + Docker Services)

For faster iteration, you can run the infrastructure in Docker and the API natively:

1. **Start the supporting services**:
   ```bash
   docker compose up -d db pgadmin mailcatcher
   ```
2. **Point `.env` at localhost**:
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
   The super user is seeded automatically when the app starts.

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
uv run mypy .
```

### Security Analysis (Bandit)
```bash
uv run bandit -c pyproject.toml -r app
```

### Tests
```bash
uv run pytest
```
Coverage reporting (`--cov=app`) is on by default. Integration tests use the PostgreSQL settings from your environment, so make sure the `db` service is running.

### Updating the API Contract
After changing routes or schemas, regenerate and commit `openapi.json`:
```bash
uv run python -c "import json; from app.main import app; print(json.dumps(app.openapi(), indent=2, sort_keys=True))" > openapi.json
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

Review autogenerated scripts before committing them. In Docker, migrations run automatically through the `prestart` service.

---

## 🚦 CI/CD

GitHub Actions workflows in [.github/workflows](.github/workflows):

| Workflow | What it checks |
| :--- | :--- |
| **Backend Code Quality** | Runs all pre-commit hooks (Ruff, Mypy, Bandit, ...) and the Pytest suite |
| **Test Coverage** | Runs tests with a 90% minimum coverage threshold and updates `coverage.svg` |
| **Docker Validation** | Builds the Docker image and runs the test suite inside the Compose stack |
| **Contract Integrity** | Fails if the generated OpenAPI schema differs from the committed `openapi.json` |
| **Documentation** | Builds the Zensical site and deploys it to GitHub Pages (on `master`) |

Quality workflows run on pushes to `master`, `stage`, and `develop`, and on pull requests.

Deployment guidance is in [docs/deployment.md](docs/deployment.md).

---

## 📚 Documentation (Zensical)

The docs are built with **Zensical**, a Rust-powered static site generator. Sources live in [docs/](docs/).

- **Live site**: [https://mobitrendz.github.io/fastapi-backend-template/](https://mobitrendz.github.io/fastapi-backend-template/)
- **Serve locally**: `uv run zensical serve` (http://localhost:3000)
- **Build**: `uv run zensical build`

Guides: [Architecture](docs/architecture.md) · [Tech Stack](docs/tech-stack.md) · [Development](docs/development.md) · [User Management](docs/user-management.md) · [Deployment](docs/deployment.md) · [AI Development](docs/ai-development.md)

---

## 🔗 Related Projects

- **[React Frontend Template](https://github.com/mobitrendz/react-frontend-template)**: React 19, Vite, and Tailwind CSS, pre-configured to consume this API and its standardized error formats.
- **[Expo Mobile App Template](https://github.com/mobitrendz/expo-mobile-template)**: A companion mobile client built with Expo.

---

## 🤝 Contributing
Contributions are welcome. See the [Contributing Guide](CONTRIBUTING.md) for details. For bugs or feature requests, please open an issue on GitHub. Report security issues as described in [SECURITY.md](SECURITY.md).

## 📝 Release Notes
See [release-notes.md](release-notes.md) for the change history.

## ⚖️ License
Licensed under the [MIT License](LICENSE).

## 💡 Inspiration
Inspired by the official <a href="https://github.com/fastapi/full-stack-fastapi-template" target="_blank">full-stack-fastapi-template</a>. This template builds on its ideas with a modern toolchain, stronger observability, audit logging, granular RBAC, and AI-assisted developer workflows.
