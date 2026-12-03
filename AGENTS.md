# Agent Instructions

This repository is a minimal Python test environment managed with `uv`.

- Use `uv run` for project commands and `uv add` for dependencies.
- Keep virtual environments, caches, and secrets untracked.
- Prefer the standard library unless a dependency is required by the task.
- Before handoff, inspect `git diff --check` and run relevant checks when available.
- Before deciding whether a change fits the project (a new feature, a scope expansion, an outside request, or a contested design), read [`VISION.md`](VISION.md).
