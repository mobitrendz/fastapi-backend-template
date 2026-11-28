---
icon: lucide/hand-helping
---

# Contributing

We welcome contributions! Whether you're reporting a bug, proposing a feature, or improving documentation, your help is appreciated.

## 🛠 Development Workflow
This project uses **uv** for dependency management and **Docker** for tests (Testcontainers).

1. **Fork & clone** the repository.
2. **Install dependencies**: `uv sync`
3. **Install Git hooks**: `uv run prek install`
4. **Configure**: `cp .env.example .env`

## ✅ Quality Gates
The same checks run locally (Prek hooks) and in CI:

| Check | Command |
| :--- | :--- |
| All hooks (Ruff, Mypy, Bandit, uv lock, docs build) | `uv run prek run --all-files` |
| Tests + coverage (≥ 90%, real PostgreSQL + migrations) | `uv run pytest` |
| Migrations match models | `uv run alembic check` |
| API contract | `uv run python scripts/export-openapi.py openapi.json` (commit the result) |

## 🤖 AI-Assisted Contributions
AI assistants (Gemini CLI, Google Antigravity, Claude Code, …) are welcome. Point them at [`AGENTS.md`](https://github.com/mobitrendz/fastapi-backend-template/blob/master/AGENTS.md), and review and test AI-generated changes like any other code.

## 🔀 Pull Requests
1. Branch from `develop` with a descriptive name (`feature/…`, `fix/…`).
2. Keep PRs focused; include tests and update `docs/` and `release-notes.md`.
3. Use clear commit messages (Conventional Commits such as `feat:`, `fix:`, `docs:` are preferred).
4. Open the PR against `develop` and complete the PR template checklist.

## 🚀 Promoting Releases
Changes are promoted with pull requests: `develop` → `stage` → `master`, using **Create a merge commit**.

Each promotion adds a merge commit to the target branch only. After a push to `master`, the **Sync develop with master** workflow merges it back into `develop` once **Test Coverage** has finished.

`stage` can show as behind `master` until the next `develop` → `stage` promotion. This is expected: its branch rules require pull requests, and a `master` → `stage` pull request would only add another merge commit.

## 🔐 Security Issues
Please do **not** open public issues for vulnerabilities; follow [SECURITY.md](https://github.com/mobitrendz/fastapi-backend-template/blob/master/SECURITY.md).
