"""Tests of the command line: build, rounds from git, verify, edited, from-md and the skill."""
import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from revly import __version__
from revly.core import main
from revly.skill import PLACES, source

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
HAVE_GIT = shutil.which("git") is not None


def run(*args) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = main([str(a) for a in args])
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
    return code, out.getvalue()


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd, check=True,
                   capture_output=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=cwd, capture_output=True, text=True).stdout.strip() \
        if args[0] == "commit" else None


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_version(self):
        self.assertEqual(run("--version"), (0, f"revly {__version__}\n"))

    def test_build_and_verify_the_examples(self):
        src = sorted(EXAMPLES.glob("*.*"))
        page = self.tmp / "sample-round-1.html"
        code, out = run("build", "--id", "sample", "--title", "Sample", "--source", *src, "--out", page)
        self.assertEqual(code, 0, out)
        html = page.read_text("utf-8")
        self.assertIn("Revly · review easily", html)
        self.assertIn('"generator": "revly ' + __version__, html)
        code, out = run("verify", page, "--source", *src)
        self.assertEqual(code, 0, out)
        self.assertIn("0 problems", out)

    def test_verify_finds_a_missing_paragraph(self):
        doc = self.tmp / "a.txt"
        doc.write_text("One.\n", encoding="utf-8")
        page = self.tmp / "p.html"
        self.assertEqual(run("build", "--id", "a", "--title", "A", "--source", doc, "--out", page)[0], 0)
        doc.write_text("One.\n\nTwo is new.\n", encoding="utf-8")
        code, out = run("verify", page, "--source", doc)
        self.assertEqual(code, 1)
        self.assertIn("MISSING text", out)

    def test_round_two_needs_a_base(self):
        doc = self.tmp / "a.txt"
        doc.write_text("One.\n", encoding="utf-8")
        code, _ = run("build", "--id", "a", "--title", "A", "--round", "2", "--source", doc, "--out", self.tmp / "p.html")
        self.assertEqual(code, 2)

    def test_round_two_from_a_folder_reports_missing_responses(self):
        base = self.tmp / "base"
        base.mkdir()
        (base / "a.txt").write_text("One.\n\nTwo.\n", encoding="utf-8")
        doc = self.tmp / "a.txt"
        doc.write_text("One.\n\nTwo, better.\n", encoding="utf-8")
        fb = self.tmp / "a-feedback-round-1.json"
        fb.write_text(json.dumps({"format": "review-feedback/2", "round": 1, "general": [{"id": "g1", "text": "hm"}],
                                  "entries": [{"entry": "a:two", "verdict": "change", "comment": "better", "attrs": []}]}),
                      encoding="utf-8")
        args = ["build", "--id", "a", "--title", "A", "--round", "2", "--source", doc, "--out", self.tmp / "p2.html",
                "--base-dir", base, "--feedback", fb, "--strict"]
        code, out = run(*args)
        self.assertEqual(code, 1)
        self.assertIn("PROBLEM: no response for entry a:two", out)
        self.assertIn("PROBLEM: no response for general note g1", out)
        resp = self.tmp / "resp.json"
        resp.write_text(json.dumps({"entries": {"a:two": {"outcome": "applied", "text": "done"}},
                                    "general": {"g1": {"outcome": "noted", "text": "ok"}}}), encoding="utf-8")
        code, out = run(*args, "--responses", resp)
        self.assertEqual(code, 0, out)
        self.assertIn("done", (self.tmp / "p2.html").read_text("utf-8"))

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_round_two_from_git(self):
        repo = self.tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        doc = repo / "notes.md"
        doc.write_text("# Notes\n\nFirst.\n\nSecond.\n", encoding="utf-8")
        git(repo, "add", ".")
        rev = git(repo, "commit", "-q", "-m", "round 1")
        doc.write_text("# Notes\n\nFirst.\n\nInserted.\n\nSecond.\n", encoding="utf-8")
        page = repo / "r" / "n-round-2.html"
        code, out = run("build", "--id", "n", "--title", "N", "--round", "2", "--source", doc, "--out", page,
                        "--base-ref", rev)
        self.assertEqual(code, 0, out)
        html = page.read_text("utf-8")
        self.assertIn('data-entry="notes:inserted"', html)
        self.assertIn('data-chg="new"', html)
        self.assertEqual(html.count('data-chg="same"'), 3)  # the heading and the two old paragraphs

    def test_edited_writes_the_documents(self):
        fb = self.tmp / "fb.json"
        fb.write_text(json.dumps({"documents": [{"file": "t", "name": "t.txt", "text": "New text.\n", "edits": 1}]}),
                      encoding="utf-8")
        code, out = run("edited", fb, "--out-dir", self.tmp / "out")
        self.assertEqual(code, 0)
        self.assertEqual((self.tmp / "out" / "t.txt").read_text("utf-8"), "New text.\n")

    def test_from_md_writes_json(self):
        md = self.tmp / "s-feedback-round-1.md"
        md.write_text("# S: feedback, round 1\n\nSubmitted: 2026-01-01T00:00:00Z | source: abc\n\n## General feedback\n\n"
                      "(none)\n\n## Entries\n\n### A  [OK]\n\nEntry: `a` | f.yaml > A\n", encoding="utf-8")
        code, _ = run("from-md", md, "--sha", "abcdef")
        self.assertEqual(code, 0)
        d = json.loads(md.with_suffix(".json").read_text("utf-8"))
        self.assertEqual(d["entries"][0]["entry"], "a")
        self.assertEqual(d["counts"]["ok"], 1)


class Skill(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_the_skill_has_name_and_description(self):
        text = (source() / "SKILL.md").read_text("utf-8")
        self.assertTrue(text.startswith("---\nname: revly\ndescription: "))
        head = text.split("---")[1]
        self.assertLess(len(head), 1024)

    def test_install_for_each_agent_into_a_project(self):
        code, out = run("skill", "install", "--agent", "claude", "codex", "copilot", "--dir", self.tmp)
        self.assertEqual(code, 0, out)
        for project, _ in PLACES.values():
            self.assertTrue((self.tmp / project / "revly" / "SKILL.md").is_file(), project)
        code, out = run("skill", "install", "--agent", "codex", "--dir", self.tmp)
        self.assertIn("up to date", out)

    def test_a_folder_that_is_not_a_skill_is_left_alone(self):
        (self.tmp / ".agents" / "skills" / "revly").mkdir(parents=True)
        code, out = run("skill", "install", "--agent", "codex", "--dir", self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("left unchanged", out)

    def test_dry_run_copies_nothing(self):
        code, out = run("skill", "install", "--agent", "claude", "--dir", self.tmp, "--dry-run")
        self.assertEqual(code, 0)
        self.assertFalse((self.tmp / ".claude").exists())


if __name__ == "__main__":
    unittest.main()
