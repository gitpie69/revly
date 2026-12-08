# Changelog

All notable changes to Revly. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-08

### Added
- `revly build`: one self-contained HTML review page per round for YAML, Markdown and plain-text documents. Verdicts, comments, notes per YAML attribute, general notes, a draft kept in the browser, draft files, and an export as JSON and Markdown.
- **Edit text** on Markdown and text blocks; the export carries every edited document in full.
- Rounds 2 and later: changes since the previous round (word diff, new, removed, unchanged), the earlier feedback with the author's responses, moved entries, feedback on removed entries, checks for missing responses and reasons (`--strict`).
- Markdown and text blocks are matched between rounds by their text.
- `--badges`, `--links`, `--key-fields` and `--title-fields` for YAML data; `--notes` for the author's notes.
- `revly verify`, `revly edited`, `revly from-md`.
- An agent skill in the open Agent Skills format for Claude Code, OpenAI Codex and GitHub Copilot, and `revly skill install`.

[0.1.0]: https://github.com/gitpie69/revly/releases/tag/v0.1.0
