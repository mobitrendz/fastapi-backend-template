## Summary
<!-- What does this change and why? Link the issue. -->

## Checklist
- [ ] `uv run prek run --all-files` passes
- [ ] `uv run pytest` passes (tests added/updated for the change)
- [ ] Migration added for model changes, with a working `downgrade()`
- [ ] `openapi.json` regenerated if routes/schemas changed (`scripts/export-openapi.py`)
- [ ] Docs (`docs/`) and `release-notes.md` updated
- [ ] No secrets, tokens or personal data in code, logs or fixtures
