---
icon: lucide/brain-circuit
---

# AI-Driven Development

This project is built to work with AI coding assistants, including **Gemini CLI**, **Google Antigravity**, **Claude Code**, **Codex** and **GitHub Copilot**. They all follow one rule set, `AGENTS.md`, so the guidance does not depend on the tool you choose.

## 🤖 Using an Assistant

Assistants are useful for implementation and tests, code review, and keeping documentation current. Review and test their changes like any other code.

### Example: Gemini CLI

```bash
# Start an interactive session
gemini

# Run tool calls in a sandbox
gemini --sandbox

# Example directive
> "Add a new CRUD endpoint for 'Products' following the existing user pattern"
```

## 🧠 Architectural Mandates (`AGENTS.md`)
`AGENTS.md` in the project root holds the rules every AI assistant (and every human) follows: layering, migrations, DTOs, error handling, security conventions and the definition of done. `GEMINI.md` imports it for Gemini CLI; many other assistants read `AGENTS.md` directly.

## ✅ Definition of Done

Before accepting a change, check that:

1. `uv run prek run --all-files` and `uv run pytest` pass (coverage ≥ 90%).
2. `openapi.json` is regenerated if routes or schemas changed.
3. `docs/` and `release-notes.md` are updated, with an ADR for significant decisions.
