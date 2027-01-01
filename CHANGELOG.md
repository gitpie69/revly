# Changelog

All notable changes to Revly. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow [Semantic Versioning](https://semver.org/).

## [1.0.1] - 2027-01-02

### Changed
- The package names its author. The program is the same as in 1.0.0.

## [1.0.0] - 2027-01-02

The first release on [PyPI](https://pypi.org/project/revly/). From here on, the commands and their options, the feedback format (`review-feedback/2`) and the keys of YAML items with an `id` stay stable within 1.x. Finish a running review with the version it was started with: some keys and the place of drafts in the browser changed.

### Added
- Installs from PyPI: `uvx revly`, `pipx install revly` or `pip install revly`. The address of the repository is no longer needed.
- A short demo in the README, and forms for questions and bug reports.
- `--source` takes patterns such as `*.md` on Windows too.
- Markdown headings underlined with `===` or `---`.

### Changed
- The agent skill and the documentation name the short commands. After the update, install the skill again: `uvx revly@latest skill install --agent <agent>`.
- YAML numbers, dates and truth values show as they are written (`1.10`, `01234`, `12:30`, `yes`), not as a program reads them.
- Keys keep the letters of every script (`花园`, `сад`). Until now they were dropped, and such entries got numbers as keys.
- Wrong input stops with one line that names the file: an unknown outcome, a file that is no feedback file, a missing `--base-dir`, a page that would overwrite a document.

### Fixed
- **Drafts no longer mix.** The browser kept a draft under the review id and round only, so a page of another project with the same id took it over. A draft now belongs to its documents. When the documents change, the page offers the earlier draft. Feedback on entries that are gone, and edits of texts that have changed since, move to the general feedback instead of being lost or undoing the change.
- Revly works without git, and in git repositories under folders with letters such as `ü` on Windows.
- A text emptied with **Edit text** counts as feedback and needs an answer.
- Ids that are numbers (`id: 1`) match in responses and notes.
- Items and attributes called `constructor` or `toString` no longer stop the page.
- `revly verify` accepts empty YAML files and very long headings.
- `revly from-md` refuses other files and never replaces an existing export.
- Lines that start with `#` inside a YAML text block are no longer taken for comments.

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

[1.0.1]: https://github.com/gitpie69/revly/releases/tag/v1.0.1
[1.0.0]: https://github.com/gitpie69/revly/releases/tag/v1.0.0
[0.1.0]: https://github.com/gitpie69/revly/releases/tag/v0.1.0
