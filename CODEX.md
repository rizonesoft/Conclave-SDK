# CODEX.md

This file configures OpenAI Codex for this repository. Shared working rules live in `AGENTS.md`.

- Codex skills are isolated in `.codex/skills/` and `.codex/rules/`.
- Antigravity customizations in `.agents/` and `GEMINI.md`, and Claude Code customizations in `.claude/` and `CLAUDE.md`, belong to those respective agents and are ignored by Codex.
- See `AGENTS.md` for architecture, validation, and formatting rules.

## Role

Codex writes when the operator starts a Codex campaign. Use the installed process-plan skills and shared campaign guard. Gemini 4 Neon independently reviews Codex work. Codex also reviews work written by Claude Code and Antigravity.
