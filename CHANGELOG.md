# Changelog

All notable changes to Revly. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2027-01-02

The first release on [PyPI](https://pypi.org/project/revly/). The commands, the entry keys and the feedback format (`review-feedback/2`) are stable: within 1.x, a newer Revly reads the files of an older one, and your scripts keep working.

### Added
- Installs from PyPI: `uvx revly`, `pipx install revly` or `pip install revly`. The address of the repository is no longer needed.
- A short demo in the README, and forms for questions and bug reports.

### Changed
- The agent skill and the documentation name the short commands. After the update, install the skill again: `uvx revly@latest skill install --agent <agent>`.

## [0.1.0] - 2026-12-09

### Added
- `revly build`: one self-contained HTML review page per round for YAML, Markdown and plain-text documents. Verdicts, comments, notes per YAML attribute, general notes, a draft kept in the browser, draft files, and an export as JSON and Markdown.
- **Edit text** on Markdown and text blocks; the export carries every edited document in full.
- Word documents (`.docx`), read with the standard library: headings, paragraphs, list items and tables as Markdown text; tracked changes as accepted. Edited text comes back as Markdown (`<name>.docx.md`); Revly never writes a Word file. An old `.doc` file stops the build with the way to convert it.
- Rounds 2 and later: changes since the previous round (word diff, new, removed, unchanged), the earlier feedback with the author's responses, moved entries, feedback on removed entries, checks for missing responses and reasons (`--strict`).
- Markdown and text blocks are matched between rounds by their text.
- `--badges`, `--links`, `--key-fields` and `--title-fields` for YAML data; `--notes` for the author's notes.
- `revly verify`, `revly edited`, `revly from-md`.
- An agent skill in the open Agent Skills format for Claude Code, OpenAI Codex and GitHub Copilot, and `revly skill install`.

[1.0.0]: https://github.com/gitpie69/revly/releases/tag/v1.0.0
[0.1.0]: https://github.com/gitpie69/revly/releases/tag/v0.1.0
