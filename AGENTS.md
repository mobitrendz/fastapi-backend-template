# AGENTS.md: rules for AI coding assistants

These rules apply to every AI assistant working in this repository (Gemini CLI, Google Antigravity, Claude Code, Codex, Copilot, …) and to humans. When they conflict with general defaults, they take precedence.

## Stack
- **Python 3.12+**, **FastAPI**, **SQLModel** (async SQLAlchemy + `psycopg` 3), **PostgreSQL 18**, **Alembic**
- **uv** for dependencies (`uv add`, `uv sync`; never `pip install`)
- Docker Compose + Traefik; Prek hooks (Ruff, Mypy strict, Bandit)

## Architecture (see `docs/architecture.md`)
| Layer | Path | Rule |
| :--- | :--- | :--- |
| API | `app/api` | Thin handlers. Register routers in `app/api/v1/router.py`. Use `Annotated` dependencies (`SessionDependency`, `CurrentUser`, `AllowSuper`, …). |
| Service | `app/services` | Business logic and **authorization policy** (`app/services/users.py`; see the ToDo exception under CRUD). Raise `app.core.exceptions.AppError` subclasses, **never `HTTPException`**. |
| CRUD | `app/crud` | Atomic DB operations. No authorization, no HTTP. Exception: ToDo visibility is filtered by one query helper in `app/crud/todo.py` ([ADR 0004](docs/adr/0004-rbac-policy-in-service-layer.md)). |
| Models | `app/models` | SQLModel tables and DTOs. Register new tables in `app/models/__init__.py`. |
| Core | `app/core` | Config, security, exceptions, email, logging, telemetry. |

## Mandatory conventions
- **Async everywhere**: `AsyncSession`; never block the event loop. Blocking work (SMTP, CPU-heavy tasks) goes in `BackgroundTasks` or a worker.
- **Schema changes only via Alembic**: `uv run alembic revision --autogenerate -m "…"`, review the script, and make `downgrade()` work (drop enum types too). Never call `create_all()`. `alembic check` must pass.
- **Primary keys** `uuid.UUID` (v4). **Timestamps** `DateTime(timezone=True)` with `datetime.now(UTC)`; include `created_at` and `updated_at`.
- **DTOs**: separate `Create` / `Update` / `Public` models; never return table models with secrets (`hashed_password`, `token_version`, lockout fields). In `Update` models, use `reject_explicit_null` for NOT NULL columns. Request models with client text inherit `TextInputModel`; text query parameters use `reject_unsupported_text` (`app/models/validators.py`).
- **Lists are paginated**: use `app.models.pagination.Page` (bounded `page`/`size`) or bounded `skip`/`limit`.
- **Errors**: RFC 9457 Problem Details via `app/core/exceptions.py`. Keep `detail` a human-readable string.
- **Security**: hash with `app.core.security.hash_password`; create tokens only with the helpers in `app/core/security.py` (typed tokens with `token_version`); add rate limits (`@limiter.limit`) to unauthenticated endpoints; never log secrets or tokens.
- **Emails**: MJML in `app/email-templates/src`, rebuilt with `scripts/build-email-templates.sh`; commit the `build/` output.
- **Settings**: add new settings to `app/core/config.py` **and** `.env.example` with a comment.

## Definition of done
1. `uv run prek run --all-files` passes (Ruff, Mypy, Bandit, lockfile, docs build).
2. `uv run pytest` passes with coverage ≥ 90%. Add tests next to the feature (`tests/api/test_<feature>.py`), using the `make_user` / `auth_headers` fixtures. For anything touching permissions, extend the role matrix tests.
3. If routes or schemas changed: `uv run python scripts/export-openapi.py openapi.json` and commit it (the frontend client is generated from it).
4. Update the relevant page in `docs/`, and add an ADR in `docs/adr/` for significant decisions.
5. Add a line to `release-notes.md`.
