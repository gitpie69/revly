# Agent skill

[← README](../README.md)

The Revly skill teaches your AI coding agent to run a review: build the page, read your feedback, apply it, answer every point and build the next round. One skill folder works in **Claude Code**, **OpenAI Codex** and **GitHub Copilot**.

## Install it with your agent
Paste this into your agent. It installs the skill with whatever your machine has.

```text
Install the Revly review skill in this project, as described in
https://github.com/gitpie69/revly/blob/v1.0.0/docs/agent-skill.md#for-agents-installing-revly
```

## Install it yourself
**With [uv](https://docs.astral.sh/uv/)** (recommended: it brings its own Python and installs nothing for good)

```
uvx revly skill install --agent claude
```

**With pipx or pip** (Python 3.11 or newer)

```
pipx install revly
revly skill install --agent claude
```

`python -m pip install revly` works instead of `pipx install revly`.

> [!TIP]
> Use `--agent codex` or `--agent copilot` for the other agents, or name several: `--agent claude codex copilot`. Add `--user` to install the skill for all your projects.

## Where it goes
| Agent | `--agent` | In the project | For your user (`--user`) |
|---|---|---|---|
| Claude Code | `claude` | `.claude/skills/revly` | `~/.claude/skills/revly` |
| OpenAI Codex | `codex` | `.agents/skills/revly` | `~/.agents/skills/revly` |
| GitHub Copilot | `copilot` | `.github/skills/revly` | `~/.copilot/skills/revly` |

| Option | Effect |
|---|---|
| `--dir <folder>` | Install into another project folder than the current one |
| `--dry-run` | Only show what would be copied |
| `--force` | Replace a folder of that name that is not a skill |

> [!NOTE]
> Copilot also reads `.claude/skills` and `.agents/skills`, so one copy there serves it as well. No command at hand? Copy the folder [`skills/revly`](../skills/revly) of this repository to one of these places.

## Use it
| You say | Your agent |
|---|---|
| *"Let me review document.md with Revly."* | Agrees the files, a review id and a folder with you, builds the page, checks it and tells you where it is |
| *"The feedback is in review/."* | Reads it, takes over your edited text, applies the rest, answers every point and builds the next round |
| *"Thanks, that's it."* | Ends the review |

## Update
Get the newest release, then install the skill again. A skill folder that differs from the release is replaced; one that is already the same is reported as up to date.

| You use | Commands |
|---|---|
| uv | `uvx revly@latest skill install --agent claude` |
| pipx | `pipx upgrade revly`, then `revly skill install --agent claude` |
| pip | `python -m pip install --upgrade revly`, then `revly skill install --agent claude` |

## For agents: installing Revly
These steps are for an AI coding agent that the user has asked to install Revly.

1. Find out which agent you are: `claude` (Claude Code), `codex` (OpenAI Codex) or `copilot` (GitHub Copilot).
2. If `uv` is on the PATH, run this in the project folder:
   ```
   uvx revly skill install --agent <agent>
   ```
3. Otherwise check for Python 3.11 or newer. Install Revly, then the skill:
   ```
   pipx install revly
   revly skill install --agent <agent>
   ```
   Without pipx, use `python -m pip install revly`, in a virtual environment if the system Python refuses.
4. Neither uv nor Python 3.11? Tell the user and suggest installing uv (https://docs.astral.sh/uv/getting-started/installation/), which brings its own Python.
5. Tell the user what you installed and where. If your agent loads skills only at start, ask them to restart it. Then offer to start a review.
