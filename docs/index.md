---
icon: lucide/home
---

# Introduction

Welcome to the **FastAPI Backend Template** documentation. This project is a production-ready foundation for scalable web applications leveraging **FastAPI**, **SQLModel**, and **Alembic**.

## 🔗 Related Projects

*   **React Frontend Template**: A companion frontend built with React, Vite, and Tailwind CSS.
    - [GitHub Repository](https://github.com/mobitrendz/react-frontend-template)
*   **Expo Mobile App Template**: A companion mobile client built with Expo.
    - [GitHub Repository](https://github.com/mobitrendz/expo-mobile-template)

## 🌟 Key Features

*   **Python 3.12+ Runtime**: Leverages the latest interpreter performance enhancements.
*   **Modular Architecture**: Clean separation of API, Services, CRUD, and Models.
*   **Authentication**: OAuth2 password flow with Argon2 password hashing, typed JWT access and refresh tokens, and revocation.
*   **Authorization**: Granular **RBAC** (Super User, Admin, User) with one policy module for user management.
*   **Account Security**: Lockout, password history and single-use password reset, rate limits and security headers.
*   **Consistent Errors**: RFC 9457 Problem Details for every error.
*   **Application Features**: ToDo lists, a per-request audit trail, system error logs and role-specific dashboards.
*   **Observability**: Structured JSON logging with request IDs, Prometheus metrics, health probes, and opt-in OpenTelemetry tracing and Sentry.
*   **Contract-First Workflow**: Committed OpenAPI schema with drift detection in CI.
*   **Local Reverse Proxy**: Traefik routes local services through stable `.test` domains.
*   **Email Testing**: Integrated **Mailpit** for capturing and inspecting outgoing emails locally.
*   **Automated Quality**: Fast linting, formatting, and type-checking powered by **Ruff**, **Mypy**, and **Prek**.
*   **Modern Tooling**: Powered by [uv](https://astral.sh) for dependency management.
*   **AI-Assisted Development**: One rule set (`AGENTS.md`) for all AI coding assistants.

## 📁 Project Structure

```text
fastapi-backend-template/
├── .github/                       # CI workflows, Dependabot, issue & PR templates
├── .vscode/                       # Debugging env configuration (launch.json)
├── app/                           # Main Application Logic
│   ├── api/                       # API entry points: auth/RBAC deps.py, health.py
│   │   └── v1/                    # API Versioning
│   │       ├── endpoints/         # Individual route handlers (e.g., users.py)
│   │       └── router.py          # Main router merging all v1 endpoints
│   ├── core/                      # Config, security (JWT), errors, email, logging, telemetry
│   ├── crud/                      # Reusable database CRUD operations
│   ├── db/                        # Engine/session, seed data, retention job
│   ├── email-templates/           # MJML sources (src/) and compiled HTML (build/)
│   ├── models/                    # SQLModels, Tables, and DTOs (Data Transfer Objects)
│   ├── middleware/                # Request context (request ID, headers) & activity log
│   ├── services/                  # Business logic and RBAC policy (auth, users, dashboards)
│   └── main.py                    # FastAPI application initialization
├── alembic/                       # Database migrations and environment setup
├── docs/                          # Zensical documentation source (Markdown)
├── site/                          # Generated Zensical static documentation
├── scripts/                       # Prestart job, email template build, OpenAPI export
├── traefik/                       # Traefik file-provider route configuration
├── tests/                         # Pytest suite: api/, core/, db/, middleware/
├── .env.example                   # Template for environment variables
├── .pre-commit-config.yaml        # Prek/Pre-commit hook configuration
├── alembic.ini                    # Alembic configuration
├── docker-compose.ci.yml          # Runs the test suite inside the image (CI)
├── docker-compose.override.yml    # Container Orchestration Manifest for dev env
├── docker-compose.yaml            # Production-shaped base stack
├── Dockerfile                     # Multi-stage, non-root Production Build
├── AGENTS.md                      # Rules for AI coding assistants (GEMINI.md points here)
├── openapi.json                   # Committed API contract
├── release-notes.md               # Change history
├── pyproject.toml                 # Dependency management (uv)
├── uv.lock                        # Deterministic dependency lock file
├── zensical.toml                  # Zensical documentation configuration
└── README.md                      # Project documentation
```


## 🤖 AI-Driven Development

The repository ships an `AGENTS.md` with the architectural rules for AI coding assistants (Gemini CLI, Google Antigravity, Claude Code and others), so AI-made changes follow the same standards as human ones.

## 🚀 Quick Start

### 1. Prerequisites
Ensure you have the following installed:
- **Python 3.12+**
- **[uv](https://astral.sh)**: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- **[Docker & Docker Compose](https://docs.docker.com/get-docker/)**

### 2. Setup
```bash
# Clone the repository
git clone git@github.com:mobitrendz/fastapi-backend-template.git
cd fastapi-backend-template

# Sync dependencies
uv sync

# Install Prek hooks
uv run prek install

# Activate virtual environment
source .venv/bin/activate

# Create .env from example
cp .env.example .env
```

Before starting the stack, replace the `changethis` values in `.env`. See [Environment Configuration](development.md#environment-configuration).

### 3. Run with Docker
```bash
# Deploy local development stack
docker compose up --build
```
This automatically runs migrations and seeds the initial data via the `prestart` service.

Access the API at http://localhost:8000/docs or, after adding the local hosts entries, at http://api.fastapi-template.test/docs.

### 4. Quality Assurance
Ensure the system is stable by running the test suite:
```bash
# Run all tests
uv run pytest

# Run tests with coverage report
uv run pytest --cov=app --cov-report=term-missing
```

## 📚 Documentation Sections

- [**Tech Stack**](tech-stack.md): Detailed overview of the project's technology stack.
- [**Architecture**](architecture.md): Understand the modular design and data flow.
- [**AI-Driven Development**](ai-development.md): Guide for optimizing development with AI tools.
- [**User Management**](user-management.md): Roles, permissions, tokens and account security.
- [**Development**](development.md): Guide for local setup, testing, and observability.
- [**Deployment**](deployment.md): Production builds, Docker, and CI/CD pipelines.
- [**Operations**](operations.md): Health checks, backups, retention and incident handling.
- [**Decisions (ADRs)**](adr/index.md): Why the main design choices were made.
- [**Contributing**](contributing.md): Guidelines for contributing to the project.

## 🚀 Release Checklist for Developers

Before merging changes to `master`, ensure you have completed this checklist:

1.  **Quality Hooks**: Run `uv run prek run --all-files` (Ruff, Mypy, Bandit, lockfile, docs build).
2.  **Tests & Coverage**: Run `uv run pytest`. Coverage must remain at or above 90%.
3.  **Migrations**: Add an Alembic migration for any model change; `uv run alembic check` must pass.
4.  **Contract Integrity**: Run `uv run python scripts/export-openapi.py openapi.json` and commit any schema changes. This keeps the frontend in sync.
5.  **Documentation**: Update the Zensical documentation and `release-notes.md` for new features or breaking changes.
