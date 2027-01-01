# Revly

**Revly: review easily**

Review documents with your AI coding agent the way an editor would: entry by entry, in your browser, with your own wording kept exactly.

Ask the agent for a review. It builds one offline page from your files, where you click a verdict, write a comment or rewrite any paragraph. You hand back the feedback, and the agent applies it and answers every point. The next round shows what changed and the answer to each point.

<img alt="Demo of one review round: a verdict on a paragraph, a line rewritten with Edit text, a question, Submit feedback; then round 2 with the changes highlighted and an answer to both points" src="docs/images/demo.gif">

## Is it for you?
Revly fits if you write or maintain **Markdown, YAML, plain-text or Word documents with an AI agent** (Claude Code, OpenAI Codex or GitHub Copilot): specs, guides, release notes, articles, data files. It helps when a chat is too loose for a careful review and you want to:
- give feedback on every paragraph, list item or YAML entry, not one long message;
- write the exact wording you want and get it back unchanged;
- see in the next round what changed, and check that nothing was skipped.

It is not a tool for editing together in real time, for Google Docs, or for code review.

## How it works
```mermaid
flowchart LR
    A["You ask your agent:<br/>#quot;Let me review document.md#quot;"] --> B["Agent builds<br/>the review page"]
    B --> C["You review in the browser:<br/>verdicts, comments, your wording"]
    C --> D["Agent applies the feedback<br/>and answers every point"]
    D --> E["Next round: changes<br/>and answers highlighted"]
    E --> C
    classDef you fill:#dbeafe,stroke:#2563eb,color:#0b2a6b
    classDef agent fill:#dcfce7,stroke:#16a34a,color:#0b3d1c
    class A,C you
    class B,D,E agent
```
<sub>Blue: you. Green: your agent.</sub>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/next-round-dark.png">
  <img alt="Round 2: the changes highlighted, under each the earlier feedback and the agent's answer" src="docs/images/next-round-light.png">
</picture>

## Quick start
Paste this into your agent (Claude Code, Codex or Copilot):

```text
Install the Revly review skill in this project, as described in
https://github.com/gitpie69/revly/blob/v1.0.0/docs/agent-skill.md#for-agents-installing-revly
```

Then ask it: *"Let me review document.md with Revly."* Some agents only see a new skill after a restart.

The agent tells you where the page is. Open it, review, click **Submit feedback** and save both files where the agent said. Then tell the agent, and it takes it from there.

**Or install it yourself**, with [uv](https://docs.astral.sh/uv/) in your project folder:

```
uvx revly skill install --agent claude
```

Use `codex` or `copilot` for the other agents. Without uv, `pip install revly` works with Python 3.11 or newer; see [Install it yourself](docs/agent-skill.md#install-it-yourself).

## What you get
- **One offline HTML file.** No server, no account, no upload. Your notes stay in the browser until you export them.
- **Markdown, YAML, text and Word.** Every heading, paragraph, list item, table row and YAML item is an entry you can judge. Word documents (`.docx`) show their text.
- **Your wording, kept whole.** **Edit text** rewrites any paragraph, list item or heading of a Markdown, text or Word file, and the export carries the whole edited document.
- **Rounds you can trust.** Word-level changes, your earlier feedback with the answer under it, and a check that every point got an answer.

## Documentation
| Page | What it covers |
|---|---|
| [Agent skill](docs/agent-skill.md) | Installing the skill, by your agent or yourself; where each agent looks; updating |
| [Review page](docs/review-page.md) | Every button, filter and key on the page; saving drafts; limits |
| [Command line](docs/command-line.md) | Using Revly without an agent: every command and option |
| [File formats](docs/file-formats.md) | Feedback, responses, notes and entry keys |

## Questions and problems
Ask, suggest or report in the [issues](https://github.com/gitpie69/revly/issues/new/choose). It also helps to hear what you use Revly for.

## License
[MIT](LICENSE). Contributions: [`CONTRIBUTING.md`](CONTRIBUTING.md) · Security: [`SECURITY.md`](SECURITY.md) · Changes: [`CHANGELOG.md`](CHANGELOG.md)

Revly is an independent open-source project. It is not affiliated with, endorsed by or connected to any other product, service or company named Revly.
