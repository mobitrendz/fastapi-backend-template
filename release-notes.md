# Release Notes

## [Unreleased]

### Breaking changes
- `GET /api/v1/admin/dashboard/logs` is now paginated with `page`/`size` (size at most 100) and returns `items`, `total`, `page`, `size` and `pages` instead of `data` and `count`; `limit` is gone. The new `q` parameter searches message, path and user ID.

### Added
- System log entries include `request_id`, to match an error to the application logs.
- **AWS free-tier deployment** (Lambda + CloudFront + S3, with Neon for Postgres): Terraform in `infra/aws`, the `deploy-aws.yml` (migrate, then deploy) and `infra.yml` workflows, and `scripts/build-lambda-zip.sh`. `deploy-aws.yml` deploys only from `v*.*.*` tags on `master`. See Deployment and ADR 0005.
- Opt-in settings for serverless hosting: `DEFER_RESPONSE_UNTIL_COMPLETE` (finish the audit row and background tasks before the response completes), `ORIGIN_VERIFY_SECRET` (accept only CloudFront traffic and use `CloudFront-Viewer-Address` as the client IP) and `EMAIL_QUEUE_URL` (queue emails in SQS for the `app.aws.worker` function).

### Fixed
- Terraform: the first `terraform apply` no longer fails with "The statement id (FunctionURLAllowPublicAccess) provided already exists". The AWS provider (now `~> 6.74`) adds the public Function URL permissions itself. On existing deployments, `removed` blocks drop the old permission resources from the state and keep them in AWS.
- Docs: the AWS setup shows how to print `public_url` with `terraform output`, and troubleshooting covers the permission error.

### Security
- Upgraded dependencies with known CVEs: Starlette 1.10 (with FastAPI 0.165 and fastapi-pagination 0.16), PyJWT 2.15.1, python-multipart 0.0.34, urllib3 2.8.0, anyio, idna, certifi, dnspython, Mako and pydantic-settings.
- Docker runtime image now runs `apt-get upgrade` so Debian security fixes (e.g. libzstd1 CVE-2026-124851) apply without waiting for a new base tag.
- CI: the pip-audit job exports a hashed requirements file; pip-audit 2.10 rejects `--disable-pip` without hashes.

### Changed
- Docs: expanded the AWS first-time setup on the Deployment page into a step-by-step guide for readers new to AWS and Terraform, with troubleshooting and removal steps.
- Docs: updated the README, Introduction, Tech Stack and Development pages for the AWS deployment, and corrected the README test count.
- Docs: the AWS cost alert step now asks for your minimum budget instead of requiring a zero spend budget.
- Docs: added AWS CLI and Terraform install steps for macOS (Apple Silicon and Intel), Windows, Linux and other systems, with PowerShell versions of the setup commands.
- Endpoints send email through `app.core.email.queue_email` (`BackgroundTasks` by default, SQS when `EMAIL_QUEUE_URL` is set).
- Docs: added Claude Code setup, project instructions, commands and secret protection to the AI-Driven Development page.
- Docs: updated the Project Structure tree on the Introduction page (added missing root files, clarified descriptions, reordered entries, removed the gitignored `site/`).

## [0.3.0] - 2026-11-27

Enterprise hardening release. Frontend clients should regenerate their API client from `openapi.json`; see **Breaking changes**.

### Fixed
- `GET /api/v1/users`, `/todos` and `/activities` without a trailing slash were answered by a catch-all welcome route.
- Every email crashed: the compiled templates were never committed (`build/` was git-ignored).
- Password recovery had no endpoint to consume the reset token.
- ADMIN users could create SUPER and ADMIN accounts through `POST /users/`.
- `/test-email/` was unauthenticated (an open mail relay).
- The timing-attack dummy hash used different Argon2 parameters than real hashes.
- Alembic printed the database URL, including the password.
- Deleting a user who owned todos failed with a 500 (no `ON DELETE CASCADE`).
- Changing an email to one already in use returned 500; emails are now case-insensitive and unique.
- Explicit `null` on required PATCH fields, and huge `page`/`skip` values, returned 500 (found by Schemathesis).
- SMTP sending blocked the event loop; email is now sent in background tasks.
- Rate limiting saw the proxy IP instead of the client (proxy headers are now trusted from Traefik only).
- The `prestart` job never seeded the super user (`initial_data` had no entry point).
- The initial migration's downgrade left the `userrole` enum behind.
- The new-account email template printed the user's password.

### Added
- Refresh tokens (`POST /login/refresh-token`), logout everywhere (`POST /login/logout`), password reset (`POST /login/reset-password`).
- Token revocation via `token_version`; typed tokens (`typ`) with `iss`, `aud` and `jti` claims.
- Account lockout, password reuse prevention (history), transparent Argon2 rehash.
- `GET/PATCH /users/me`; `GET /users?email=` filter; todo pagination (`skip`, `limit`; `count` is now the total).
- RFC 9457 Problem Details for all errors (`application/problem+json`).
- `/health/live` and `/health/ready` probes; request IDs (`X-Request-ID`); security headers; optional `TrustedHostMiddleware`; GZip.
- OpenTelemetry tracing (opt-in), JSON logs for all loggers, configurable `LOG_LEVEL` and Sentry sampling.
- Settings validation: the app refuses to start with placeholder secrets in staging or production.
- Audit retention job (`python -m app.db.maintenance`), DB pool and statement-timeout settings.
- CI: Python 3.12 and 3.13 matrix, Schemathesis fuzzing, production-stack smoke test, pip-audit, TruffleHog, CodeQL, Trivy, signed GHCR releases with SBOM and provenance, Dependabot.
- Docs: operations runbook, ADRs, `AGENTS.md`; CODEOWNERS, PR and issue templates.

### Changed
- Service layer owns business rules and RBAC policy; CRUD no longer raises HTTP errors.
- Tests rewritten by feature (178 tests, about 97% branch coverage) and run against real Alembic migrations with `alembic check`.
- Docker: non-root user, pinned `uv`, Debian trixie base, `HEALTHCHECK`, no migrations on container start. The base Compose file is production-shaped; dev tooling lives in the override.
- MailCatcher replaced by Mailpit (UI on port 8025); Traefik dashboard is local-only at `http://traefik.fastapi-template.test`.
- `pwdlib` replaced by `argon2-cffi` (used directly).

### Fixed (unsupported text characters)
- Unpaired surrogates (such as `\ud800`) in JSON request bodies crashed requests; they are now rejected with `422`. NUL is also rejected in password and token fields.
- Text containing a NUL character (`\u0000`) in user or ToDo fields, the `?email=` and `?level=` filters or the login username returned 500; it is now rejected as a client error. Requests with `%00` in the path were missing from the audit trail; they are now recorded with the character escaped.

### Maintenance
- Removed the unused `tenacity` dependency; documented `DB_POOL_RECYCLE_SECONDS` and `EMAILS_FROM_NAME` in `.env.example`; fixed `mypy .` errors in the tests and Ruff hook failures; recorded the ToDo visibility exception in `AGENTS.md`.

### Documentation
- Brought the README and Zensical docs in line with the code: corrected the coverage threshold, release checklist, type-check and Scalene commands, HSTS scope and rate limits; removed the unused Tenacity from the tech stack; updated the site version and URL.

### Breaking changes
- Removed: `GET /api/v1/`, `/api/v1/{user_name}`, `/getEnvironment`, `/checkDBConnection`, `/login/secure-data`, `POST /test-email/`.
- Moved: `POST /test-email/` → `POST /api/v1/admin/dashboard/test-email` (SUPER only).
- `GET /users/byID/{id}` → `GET /users/{id}`; `GET /users/byEmail/{email}` → `GET /users/?email=`.
- `POST /login/password-recovery/{email}` → `POST /login/password-recovery` with `{"email": ...}`.
- `POST /users/`, `/todos/` and `/login/signup` return `201`; duplicate emails return `409`.
- Changing a password signs out all sessions; clients must log in again.
- Error bodies gained `type`, `title`, `status` and `instance` (`detail` is unchanged).
- Requires `alembic upgrade head` (new migration `79688bc4b3cc`). Existing emails are lower-cased; the migration fails if two accounts differ only by letter case.

## [0.2.0] - 2026-05-07

### Added
- **Traefik Integration**: Implemented Traefik as the reverse proxy for all services, providing routing via `.test` domains.
  - API: `http://api.fastapi-template.test`
  - pgAdmin: `http://pgadmin.fastapi-template.test`
  - Mailcatcher: `http://mail.fastapi-template.test`
  - Traefik Dashboard: `http://traefik.fastapi-template.test:8080`
- **Signup Endpoint**: Added a new public registration endpoint `POST /api/v1/login/signup` for new users.
- **Improved Test Coverage**: Achieved 100% test coverage with additional integration and edge-case tests.
- **CI/CD Updates**: Updated all GitHub Actions workflows to Node.js 24 runtime compatibility.

### Changed
- **Development Environment**: Standardized local service access to use custom `.test` domains through Traefik instead of direct IP/localhost ports.
- **Linting & Tooling**:
  - Enabled `pre-commit` hooks via `prek` (requires manual `prek install` after update).
  - Temporarily disabled `bandit` due to Python 3.12 incompatibility.
  - Updated all GitHub Action workflows to use modern versions: `actions/checkout@v6`, `actions/setup-python@v6`, `astral-sh/setup-uv@v8.0.0`.

### Fixed
- Fixed linting errors (`ruff`, `S105`/`S106` warnings) in test files.
- Corrected CI/CD YAML syntax error in workflow configurations.
- Fixed `test_recover_password_existing_user` failure by ensuring test environment integrity.

---
## [0.1.0] - 2026-04-20
- Initial release of the FastAPI Backend Template.
- Core architecture (FastAPI, SQLModel, PostgreSQL, Alembic).
- Basic Auth (JWT).
- Docker Compose orchestration.
