# Revly

**Revly: review easily.**

Revly turns a set of documents into one self-contained HTML page for reviewing them offline. The reviewer opens the page in a browser, works through the documents entry by entry and exports their feedback. The author applies it, answers every point and builds the next round, which shows what changed and the answers. It works for YAML data files, Markdown documents and plain text, and it comes with an agent skill, so an AI coding agent (Claude Code, OpenAI Codex, GitHub Copilot) can run the review rounds for you.

- **No server, no account.** The page is one HTML file. Feedback stays in the browser until it is exported.
- **Feedback per entry:** a verdict (OK, Change, Delete, Question) and a comment; a note per YAML attribute; **Edit text** for the exact wording of a paragraph, list item, heading or table row; general notes not tied to an entry.
- **Your wording comes back whole.** The export carries every edited document in full, not only the changed parts.
- **Rounds.** Round 2 and later show the changes since the round before (word diff, new, removed and unchanged entries), the reviewer's earlier feedback with the author's response, and fresh feedback boxes. Paragraphs are matched between rounds by their text, so an inserted paragraph shifts nothing.
- **Checks.** The build reports feedback without a response and changes without a reason; `verify` checks that the page shows every value, comment and text block of the sources.

Revly is an independent open-source project. It is not affiliated with, endorsed by or connected to any other product, service or company named Revly.

## Contents
1. [Install](#1-install)
2. [Quick start](#2-quick-start)
3. [The review page](#3-the-review-page)
4. [Commands](#4-commands)
5. [File formats](#5-file-formats)
6. [Agent skill](#6-agent-skill)
7. [Limits](#7-limits)
8. [Development](#8-development)

## 1 Install
Revly needs Python 3.11 or newer. With [uv](https://docs.astral.sh/uv/), run it straight from a release tag without installing:

```
uvx --from git+https://github.com/gitpie69/revly@v0.1.0 revly --help
```

Or install the command once:

```
uv tool install git+https://github.com/gitpie69/revly@v0.1.0
pipx install git+https://github.com/gitpie69/revly@v0.1.0     # the same with pipx
```

Revly is not on PyPI. Always give the `git+https://...` address: `uvx revly` without it would look up a package of that name on PyPI, which is not this one.

## 2 Quick start
The [`examples/`](examples) folder has three small documents.

```
revly build --id sample --title "Sample review" --source examples/release-notes.md examples/plants.yaml examples/welcome.txt --out review/sample-round-1.html
revly verify review/sample-round-1.html --source examples/release-notes.md examples/plants.yaml examples/welcome.txt
```

Open `review/sample-round-1.html` in a browser, give some feedback and click **Submit feedback**. Save both files, `sample-feedback-round-1.json` and `sample-feedback-round-1.md`, into `review/`.

Then the author applies the feedback, writes `review/sample-responses-round-1.yaml` ([section 5](#5-file-formats)) and builds round 2 against the revision the reviewer saw:

```
revly build --id sample --title "Sample review" --round 2 --source examples/release-notes.md examples/plants.yaml examples/welcome.txt \
  --out review/sample-round-2.html --base-ref <git revision of round 1> \
  --feedback review/sample-feedback-round-1.json --responses review/sample-responses-round-1.yaml --strict
```

Without git, keep a copy of the round 1 files in a folder and use `--base-dir <folder>` instead of `--base-ref`.

## 3 The review page
- **Entries.** YAML: every item with all its attributes and the comments written in the file. Markdown: a section per heading, an entry per paragraph, list item, table row, code block and front matter. Text: an entry per paragraph.
- **Per entry:** verdict buttons, **Comment**, **Edit text** (text documents), **Source** (the lines as they are in the file), **OK below** (marks every entry under a container that has no verdict yet). The pencil at the end of a YAML attribute row adds a note for that attribute only.
- **General feedback** (button bottom right, key `g`): notes not tied to an entry.
- **Saving.** Everything is saved in the browser as you type. **Save draft file** makes a copy you can keep or load in another browser (**Load draft file**). **Submit feedback** downloads the files the author reads, or writes them into a folder where the browser allows it.
- **Navigation.** The list on the left, search, filters (not reviewed yet, with comment, a verdict, edited, and in round 2 and later: changed in this round, my earlier feedback, not reviewed in the round before), keys `j`/`k` next or previous entry, `n` next entry still to review, `c` comment, `o` OK, `e` edit text.
- **Theme.** Light or dark, following the system setting.

## 4 Commands
| Command | What it does |
|---|---|
| `revly build` | Builds the page of a round. Required: `--id` (names the feedback files and the browser storage), `--title`, `--source <files>`, `--out <page.html>`. Round 2 and later: `--round N`, `--base-ref <git revision>` or `--base-dir <folder>`, `--feedback <json> [more files]`, `--responses <file>`. Optional: `--notes <file>` (the author's notes per entry), `--badges <fields>` (short YAML fields shown on the entry heads), `--links <fields>` (YAML fields that point to another entry's id: the page lists the reverse links under the target), `--key-fields <fields>` and `--title-fields <fields>` (which YAML fields name and title an item; by default common names such as `name` and `title`, then the item's first short value or first text), `--strict` (exit 1 when feedback has no response). |
| `revly verify <page> --source <files>` | Checks that the page holds every value, comment and text block of the sources and that no entry key is used twice. |
| `revly edited <feedback.json> --out-dir <dir>` | Writes the documents with the reviewer's edited text. |
| `revly from-md <feedback.md> --sha <source sha>` | Rebuilds the JSON export from the Markdown export when only that was saved. The sha is in the page's meta data (`<script id="meta">`). |
| `revly skill show`, `path`, `install` | Shows the agent skill or installs it ([section 6](#6-agent-skill)). |

`revly <command> --help` lists every option. A later feedback file given to `--feedback` (another export or a saved draft) adds the entries the first one lacks, which recovers feedback an export left out.

## 5 File formats
**Feedback** (`<id>-feedback-round-N.json`, written by the page; format `review-feedback/2`):

```json
{
 "format": "review-feedback/2", "review": "sample", "title": "Sample review", "round": 1,
 "submitted": "2026-01-01T10:00:00.000Z", "source_sha": "<sha-256 of the sources>",
 "counts": {"entries_with_feedback": 2, "general_notes": 1, "ok": 1, "change": 1, "delete": 0, "question": 0},
 "general": [{"id": "g1", "text": "Shorter, please.", "written": "...", "near": "<entry>"}],
 "entries": [
  {"entry": "tomato", "file": "plants", "title": "Tomato", "path": ["plants.yaml", "Tomato"],
   "verdict": "change", "comment": "", "attrs": [{"name": "sow", "note": "February", "value": "March"}]},
  {"entry": "welcome:we-are-starting-a-shared-garden", "file": "welcome", "title": "...", "path": ["..."],
   "verdict": null, "comment": "", "attrs": [], "edited": "the reviewer's wording of this block"}
 ],
 "documents": [{"file": "welcome", "name": "welcome.txt", "text": "the whole document with every edit", "edits": 1}]
}
```

The Markdown export (`.md`) holds the same content in readable form; `from-md` reads it back.

**Responses** (`--responses`, YAML or JSON, written by the author):

```yaml
entries:
  tomato: {outcome: applied, text: "Sowing moved to February."}
  welcome:we-are-starting-a-shared-garden: {outcome: applied, text: "Your wording taken over."}
general:
  g1: {outcome: partly, text: "Two paragraphs merged; the list stays."}
moved:
  old-key: new-key
```

- Outcomes: `applied`, `partly`, `declined`, `question`, `noted`, `side-effect`.
- Keys are those of the round the feedback was given on. Every comment, attribute note, edit and verdict other than a plain OK needs a response; a plain OK needs none.
- Every change nobody asked for needs a reason: a response on the entry or on a container above it. The build lists the missing ones (`NOTE`).
- **Entry keys.** A YAML item's `id` is its key; items without one get `<parent>/<group>/<name>` or an index. Keep keys stable between rounds. A renamed or moved entry goes into `moved: {old: new}`; otherwise it shows as removed and new. Give new items an `id` so that index keys do not shift.
- **Removed entries.** Feedback on an entry the last page showed as removed has no entry in the next round. A plain OK accepts the removal. Anything else needs a response with `see: <key of an entry of the new page>`, where the page shows it.

**Notes** (`--notes`, YAML or JSON): `{<entry key>: "text"}`, shown on the entry as the author's note.

## 6 Agent skill
Revly ships a skill in the open Agent Skills format ([`skills/revly/SKILL.md`](skills/revly/SKILL.md)): it tells an AI coding agent how to run a review round with Revly, from building the page to answering the feedback. Claude Code, OpenAI Codex and GitHub Copilot read the same skill folder; they look for it in different places.

```
revly skill install --agent claude codex copilot          # into the current project
revly skill install --agent claude --user                 # for your user, all projects
```

| Agent | Project (`--dir`, default: the current folder) | User (`--user`) |
|---|---|---|
| Claude Code | `.claude/skills/revly` | `~/.claude/skills/revly` |
| OpenAI Codex | `.agents/skills/revly` | `~/.agents/skills/revly` |
| GitHub Copilot | `.github/skills/revly` | `~/.copilot/skills/revly` |

Copilot also reads `.claude/skills` and `.agents/skills`, so one copy there serves it as well. Without the command, copy the folder `skills/revly` to one of these places. Restart the agent after installing. Then ask it, for example: "Let me review docs/guide.md with Revly."

## 7 Limits
- One reviewer per page and browser. Feedback lives in the browser's local storage until it is exported or saved as a draft file.
- **Edit text** works on text documents (Markdown and plain text), not on YAML values; comment on those instead.
- Markdown is split into blocks by a simple reader: nested structures inside list items stay in their item, HTML blocks count as paragraphs.
- The page is meant for local use. It contains the full text of the documents: do not publish it where others can read it, unless the documents are public anyway.

## 8 Development
```
uv run python -m unittest discover -s tests -v
```

CI runs the tests on Linux and Windows with Python 3.11 and a current version, and scans the repository for secrets with gitleaks. Changes: [`CONTRIBUTING.md`](CONTRIBUTING.md). Security: [`SECURITY.md`](SECURITY.md). Release history: [`CHANGELOG.md`](CHANGELOG.md).

## License
[MIT](LICENSE)
