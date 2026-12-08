"""The Revly agent skill: show it, or install it where an AI coding agent looks for skills.

The skill is one folder with a SKILL.md in the open Agent Skills format. Claude Code, OpenAI Codex and
GitHub Copilot read the same folder; only the place differs:

    agent     project (--dir, default: the current folder)   user (--user)
    claude    .claude/skills/revly                            ~/.claude/skills/revly
    codex     .agents/skills/revly                            ~/.agents/skills/revly
    copilot   .github/skills/revly                            ~/.copilot/skills/revly

Copilot also reads .claude/skills and .agents/skills, so one copy there serves it too.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

NAME = "revly"
PLACES = {
    "claude": (".claude/skills", ".claude/skills"),
    "codex": (".agents/skills", ".agents/skills"),
    "copilot": (".github/skills", ".copilot/skills"),
}


def source() -> Path:
    """The bundled skill folder: package data in an installed wheel, skills/revly in a source checkout."""
    here = Path(__file__).resolve().parent
    for p in (here / "skill", here.parent.parent / "skills" / NAME):
        if (p / "SKILL.md").is_file():
            return p
    raise SystemExit("revly: the agent skill is missing from this installation")


def target(agent: str, user: bool, base: Path) -> Path:
    project, home = PLACES[agent]
    return (Path.home() / home if user else base / project) / NAME


def add_parser(sp) -> None:
    p = sp.add_parser("skill", help="show or install the agent skill (Claude Code, Codex, GitHub Copilot)")
    s = p.add_subparsers(dest="skill_cmd", required=True)
    s.add_parser("show", help="print the skill's SKILL.md")
    s.add_parser("path", help="print the folder of the bundled skill")
    i = s.add_parser("install", help="copy the skill where an agent looks for skills")
    i.add_argument("--agent", nargs="+", required=True, choices=sorted(PLACES), help="one or more agents")
    i.add_argument("--user", action="store_true", help="install for the user (home folder), not for one project")
    i.add_argument("--dir", default=".", help="the project folder (default: the current folder)")
    i.add_argument("--force", action="store_true", help="also replace a folder of that name that is not a skill (a skill folder is always updated)")
    i.add_argument("--dry-run", action="store_true", help="only show what would be copied")


def same_tree(a: Path, b: Path) -> bool:
    files = lambda r: {p.relative_to(r).as_posix(): p.read_bytes() for p in r.rglob("*") if p.is_file()}
    return files(a) == files(b)


def run(a) -> int:
    src = source()
    if a.skill_cmd == "path":
        print(src)
        return 0
    if a.skill_cmd == "show":
        sys.stdout.write((src / "SKILL.md").read_text("utf-8"))
        return 0
    base = Path(a.dir).resolve()
    status = 0
    done: set[Path] = set()
    for agent in a.agent:
        dst = target(agent, a.user, base)
        if dst in done:
            continue
        done.add(dst)
        if dst.is_dir() and same_tree(src, dst):
            print(f"{agent}: {dst} is up to date")
            continue
        if dst.exists() and not a.force and not (dst / "SKILL.md").is_file():
            print(f"{agent}: {dst} exists and is not a skill folder: left unchanged")
            status = 1
            continue
        if a.dry_run:
            print(f"{agent}: would copy {src} to {dst}")
            continue
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
        print(f"{agent}: installed {dst}")
    return status
