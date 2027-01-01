# The review page

[← README](../README.md)

One HTML file per round. Open it in any current browser; it needs no network and no server.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/review-page-dark.png">
  <img alt="A review page in round 1" src="images/review-page-light.png">
</picture>

## What counts as an entry
| Document | Entries |
|---|---|
| Markdown | A section per heading, and each paragraph, list item, table row, code block and the front matter |
| YAML | Every item, with all its attributes and the comments written in the file |
| Text | Every paragraph |
| Word (`.docx`) | As in Markdown: a section per heading, and each paragraph, list item and table row ([Word documents](#word-documents)) |

## Giving feedback
| Control | What it does |
|---|---|
| **OK** · **Change** · **Delete** · **Question** | Your verdict on the entry. Click it again to take it back |
| **Comment** | A comment on the entry |
| **Edit text** | Opens the lines of a Markdown, text or Word entry: type the wording you want. **Back to the original** drops the edit |
| **Source** | Shows the lines as they are in the file; for a Word document, its text as Revly reads it |
| **OK below** | Marks every entry below this one that has no verdict yet as OK |
| ✎ at the end of a YAML attribute row | A note on that attribute only |
| **General feedback** (bottom right) | Notes that belong to no single entry |

> [!TIP]
> Your wording comes back whole: the export carries every edited document in full, so the author can take it over word for word.

## The next rounds
Round 2 and later show at a glance what happened to your feedback:
- a summary of what changed since the round before;
- removed words struck through, new words highlighted, unchanged entries dimmed;
- under every entry you gave feedback on: your feedback and the author's answer;
- three more filters: **Changed in this round**, **My earlier feedback**, **Not reviewed in round N**.

Paragraphs are matched between rounds by their text, so an inserted paragraph shifts nothing.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/next-round-dark.png">
  <img alt="Round 2 with the filter Changed in this round" src="images/next-round-light.png">
</picture>

## Saving and sending
| | |
|---|---|
| **Automatic** | Everything is saved in the browser as you type. The draft belongs to this review, this round and these documents |
| **Save draft file** | A copy to keep, or to open in another browser with **Load draft file** |
| **Submit feedback** | Downloads the two files for the author, `<id>-feedback-round-N.json` and `.md`, or writes them into a folder where the browser allows it |

When a page is built again from changed documents, it starts empty and offers the earlier draft of the same review id and round, until you load it or choose **Start without it**. Load it, and your feedback is back. Points on entries that are gone are in the general feedback, and so are your edits of texts that have changed since: the page never puts an old wording into a changed text. Verdicts and comments stay on their entries, so look again at the texts that have changed.

## Keys
| Key | Action |
|---|---|
| <kbd>j</kbd> / <kbd>k</kbd> | Next / previous entry |
| <kbd>n</kbd> | Next entry still to review |
| <kbd>o</kbd> | OK |
| <kbd>c</kbd> | Comment |
| <kbd>e</kbd> | Edit text |
| <kbd>g</kbd> | General feedback (<kbd>Esc</kbd> closes it) |

## Finding your way
- **On the left:** the files and their sections, each file with a count of the entries you have reviewed.
- **At the top:** search, and the filters **Not reviewed yet**, **With comment**, one per verdict, and **Edited**.
- **Theme:** light or dark, following your system setting.

## Word documents
Revly reads the text of a `.docx` file with Python alone; Word is not needed.

| Shown | Not shown |
|---|---|
| Headings (by their style or outline level), paragraphs, list items, tables (the paragraphs of a cell joined by ` / `) | Headers, footers, footnotes, endnotes, comments, text boxes, images |

- **Tracked changes** show as accepted: inserted text is there, deleted text is not.
- **Formatting** (bold, italic, links) shows as plain text. List levels show flat, each item as its own entry.
- **Revly never writes a Word file.** Edited text comes back as Markdown, in `<name>.docx.md`; your agent carries the changes into the Word document.

> [!NOTE]
> Old Word documents (`.doc`, Word 97 to 2003) can't be read. Save them as `.docx` first: in Word with **File** › **Save As** › **Word Document**, or in LibreOffice. A password-protected document needs its password removed.

## Limits
- One reviewer per page and browser. Feedback stays in the browser's local storage until it is exported or saved as a draft file.
- **Edit text** works on Markdown, plain text and Word text, not on YAML values; comment on those instead.
- YAML: one document per file, without tags of other programs (`!Ref`, `!!python/name`).
- Edited documents come back with Unix line ends.
- Markdown is split by a simple reader: nested structures inside a list item stay in that item, and HTML blocks count as paragraphs.

> [!WARNING]
> The page contains the full text of your documents. Keep it local, and don't publish it where others can read it unless the documents are public anyway.
