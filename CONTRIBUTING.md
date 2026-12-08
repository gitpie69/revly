# Contributing

Thank you for your interest in Revly.

## Scope
Revly builds offline review pages for documents and processes the feedback. Changes that keep it small, local and dependency-light are welcome: better document formats, page usability, clearer exports, fixes. Hosted services, accounts and network features are out of scope.

## How to propose a change
1. Open an issue first for anything larger than a fix, so we can agree on the approach.
2. Fork, create a branch, make the change with tests (`tests/`, standard-library `unittest`).
3. Run the tests: `uv run python -m unittest discover -s tests -v`.
4. Update the documentation in `docs/` when behaviour or options change (the README only when what Revly is or how to start changes), and add a line under "Unreleased" in `CHANGELOG.md`.
5. Open a pull request. Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat: ...`, `fix: ...`, `docs: ...`).

## Rules
- No secrets, personal data or real documents in code, tests or examples; use neutral sample data.
- The page must keep working offline as one file: no external scripts, fonts or styles.
