# File formats

[← README](../README.md)

| File | Written by | Read by |
|---|---|---|
| `<id>-feedback-round-N.json` and `.md` | The review page (**Submit feedback**) | The author, and `revly build --feedback` |
| `<id>-responses-round-N.yaml` | The author | `revly build --responses` |
| Notes (`--notes`) | The author | `revly build --notes` |

## Feedback
The JSON export, format `review-feedback/2`:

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

| Field | Content |
|---|---|
| `entries` | One per entry with feedback: `verdict`, `comment`, `attrs` (notes per YAML attribute), `edited` (the reviewer's wording; empty when the text was removed) |
| `general` | Notes not tied to an entry; `near` names the entry the reviewer was at |
| `documents` | Every document with edited text, in full. For a Word document, `name` is `<name>.docx.md` and `text` is Markdown |
| `source_sha` | Identifies the revision the reviewer saw |

The Markdown export (`.md`) holds the same content in readable form, each comment quoted with `> `; `revly from-md` turns it back into JSON.

## Responses
YAML or JSON, one answer per point:

```yaml
entries:
  tomato: {outcome: applied, text: "Sowing moved to February."}
  welcome:we-are-starting-a-shared-garden: {outcome: applied, text: "Your wording taken over."}
general:
  g1: {outcome: partly, text: "Two paragraphs merged; the list stays."}
moved:
  old-key: new-key
```

| Outcome | The page shows | Use it when |
|---|---|---|
| `applied` | Applied | Done as asked |
| `partly` | Partly applied | Done in part; the text says what not |
| `declined` | Not applied | Not done; the text says why |
| `question` | Question for you | Unclear; the text asks back |
| `noted` | Noted | Nothing to change |
| `side-effect` | Side effect | A change that follows from another one |

> [!IMPORTANT]
> Every comment, attribute note, edit and verdict other than a plain OK needs an answer. Every change nobody asked for needs a reason: an answer on the entry or on a container above it. The build lists what is missing.

Keys are those of the round the feedback was given on. Another outcome than these stops the build.

## Entry keys
| Document | Key | Example |
|---|---|---|
| YAML item with an `id` | The `id` | `tomato` |
| YAML item without one | `<file>:<parent>/<group>/<name>`, with an index when there is no name | `plants:garden/beds/north` |
| Markdown, text and Word | `<file>:<first words>`, in lower case and without accents; letters of other scripts stay | `welcome:we-are-starting-a-shared-garden` |
| A whole file | `file:<file>` | `file:plants` |

- Keep keys stable between rounds. A renamed or moved entry goes into `moved: {old: new}`; otherwise it shows as removed and new.
- Give new YAML items an `id`, so that index keys do not shift.

> [!NOTE]
> **Removed entries.** Feedback on an entry the last page showed as removed has no entry in the next round. A plain OK accepts the removal; anything else needs an answer with `see: <key of an entry of the new page>`, where the page shows it.

## Notes
YAML or JSON, `{<entry key>: "text"}`. Each note is shown on its entry as the author's note.
