# Command line

[← README](../README.md)

The [agent skill](agent-skill.md) runs these commands for you. This page is for using Revly without an agent, in scripts, or to look up an option.

## Install
| You have | Command |
|---|---|
| [uv](https://docs.astral.sh/uv/) | Run without installing: `uvx revly --help`<br>or install once: `uv tool install revly` |
| pipx | `pipx install revly` |
| Python 3.11+ and pip | `python -m pip install revly` |

> [!NOTE]
> `uvx revly` keeps using the version it fetched first. `uvx revly@latest` fetches the newest one, `uvx revly@1.0.0` runs exactly that one.

## A review by hand
The [`examples/`](../examples) folder of the repository has three small documents to try it with: clone the repository, or use documents of your own.

**1. Build and check round 1**

```
revly build --id sample --title "Sample review" --source examples/release-notes.md examples/plants.yaml examples/welcome.txt --out review/sample-round-1.html
revly verify review/sample-round-1.html --source examples/release-notes.md examples/plants.yaml examples/welcome.txt
```

**2. Review.** Open `review/sample-round-1.html`, give some feedback, click **Submit feedback** and save both files (`sample-feedback-round-1.json` and `.md`) into `review/`.

**3. Apply and answer.** Change the documents and write `review/sample-responses-round-1.yaml` ([format](file-formats.md#responses)).

**4. Build round 2** against the revision the reviewer saw:

```
revly build --id sample --title "Sample review" --round 2 --source examples/release-notes.md examples/plants.yaml examples/welcome.txt --out review/sample-round-2.html --base-ref <git revision of round 1> --feedback review/sample-feedback-round-1.json --responses review/sample-responses-round-1.yaml --strict
```

> [!TIP]
> Without git, keep a copy of the round 1 files in a folder and use `--base-dir <folder>` instead of `--base-ref`.

## Commands
| Command | What it does |
|---|---|
| `revly build` | Builds the page of a round ([options](#revly-build)) |
| `revly verify <page> --source <files>` | Checks that the page holds every value, comment and text block of the sources, and that no entry key is used twice |
| `revly edited <feedback.json> --out-dir <dir>` | Writes out the documents with the reviewer's edited text; a Word document as Markdown, `<name>.docx.md`; two documents of the same name by their file ids |
| `revly from-md <feedback.md> --sha <source sha>` | Rebuilds the JSON export from the Markdown export when only that was saved; it never replaces an existing JSON file. The sha is in the page's meta data (`<script id="meta">`) |
| `revly skill show` · `path` · `install` | Shows the agent skill, prints its folder, or installs it ([agent skill](agent-skill.md)) |

`revly <command> --help` lists every option.

## `revly build`
**Every round**

| Option | Meaning |
|---|---|
| `--id <id>` | Review id: names the feedback files and the browser storage |
| `--title <text>` | Title of the page |
| `--source <files>` | The documents: `.yaml`, `.yml`, `.md`, `.docx` or any other text in UTF-8. Patterns such as `docs/*.md` work in every shell |
| `--out <page.html>` | The page, by convention `<dir>/<id>-round-<n>.html` |

**Round 2 and later**

| Option | Meaning |
|---|---|
| `--round <n>` | The round number |
| `--base-ref <revision>` | The git revision holding the documents the previous round showed |
| `--base-dir <folder>` | A folder holding those documents, instead of `--base-ref`. Documents of the same name keep their folders in it, as below the folder the sources share |
| `--feedback <files>` | The feedback of the previous round. Further files (another export, a saved draft) add the entries the first one lacks |
| `--responses <file>` | The author's answers to that feedback |
| `--strict` | Exit with 1 when the build lists a `PROBLEM`, such as feedback without an answer |

The build lists feedback without an answer, and answers or notes for entries that do not exist (`PROBLEM`), and changes without a reason (`NOTE`).

**YAML data**

| Option | Meaning |
|---|---|
| `--badges <fields>` | Short fields shown as badges on the head of an entry, e.g. `status priority` |
| `--links <fields>` | Fields that point to the id of another entry; the page lists the reverse links under each target |
| `--key-fields <fields>` | Fields that name an item without an id, in order. Default: `name title label key`, then the item's first short value |
| `--title-fields <fields>` | Fields that give an entry its title, in order. Default: `title name label heading summary text description`, then the first attribute that reads as text |

**Any round**

| Option | Meaning |
|---|---|
| `--notes <file>` | The author's notes per entry ([format](file-formats.md#notes)) |
