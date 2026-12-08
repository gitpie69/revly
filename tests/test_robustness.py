"""Tests of hostile or unusual input: escaping, encodings, YAML corners, duplicate names, errors without tracebacks."""
import contextlib
import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from revly.core import Model, doc_text, main, parse_feedback_md

HAVE_GIT = shutil.which("git") is not None


def run(*args) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main([str(a) for a in args])
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
            err.write(str(e.code))
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write(self, name: str, text: str, encoding="utf-8") -> Path:
        p = self.tmp / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding=encoding, newline="\n")
        return p

    def build(self, *sources, rid="t", extra=()) -> str:
        page = self.tmp / f"{rid}-round-1.html"
        code, out, err = run("build", "--id", rid, "--title", "T", "--source", *sources, "--out", page, *extra)
        self.assertEqual(code, 0, out + err)
        return page.read_text("utf-8")


class Page(Base):
    def test_document_text_cannot_end_the_inline_data(self):
        doc = self.write("d.md", "Use `<!--` to open a comment and write <script> tags.\n\nAlso </script> and <!-- here.\n")
        html = self.build(doc)
        for sid in ("meta", "raw"):
            body = re.search(r'<script type="application/json" id="' + sid + r'">(.*?)</script>', html, re.S).group(1)
            self.assertNotIn("<", body)
            json.loads(body)
        self.assertEqual(html.count("<script"), 3)  # meta, raw and the page script; nothing from the document

    def test_keys_with_percent_signs_are_encoded_in_links(self):
        doc = self.write("p.yaml", '- id: "50%-off"\n  title: Half price\n')
        html = self.build(doc)
        self.assertIn('href="#50%25-off"', html)
        self.assertIn('data-entry="50%-off"', html)


class Encodings(Base):
    def test_a_byte_order_mark_is_not_text(self):
        self.assertEqual(doc_text("a.md", "﻿# Title\n".encode("utf-8")), "# Title\n")
        m = Model({"a": ("a.md", doc_text("a.md", "﻿# Title\n\n## Part\n\nText.\n".encode("utf-8")))})
        self.assertEqual(m.index["a:title"].kind, "section")
        self.assertEqual(m.index["a:part"].parent.key, "a:title")
        y = Model({"b": ("b.yaml", doc_text("b.yaml", "﻿# Header.\n\n- id: a\n  title: A\n".encode("utf-8")))})
        self.assertIn("Header.", y.index["file:b"].notes)


class Yaml(Base):
    def test_trailing_comments_inside_values_that_span_lines(self):
        doc = self.write("c.yaml", "items:\n  - id: a\n    title: First\n    opts:   # about opts\n      depth: 0   # why zero\n"
                                   "    tags:\n      - x   # about x\n      - y\n")
        html = self.build(doc)
        for c in ("about opts", "why zero", "about x"):
            self.assertIn(c, html)
        code, out, _ = run("verify", self.tmp / "t-round-1.html", "--source", doc)
        self.assertEqual(code, 0, out)

    def test_verify_takes_keys_as_written(self):
        doc = self.write("ci.yaml", "name: ci\non: [push]\nyes: 1\n")
        self.build(doc)
        code, out, _ = run("verify", self.tmp / "t-round-1.html", "--source", doc)
        self.assertEqual(code, 0, out)

    def test_invalid_and_multi_document_yaml_give_one_line(self):
        for name, text in (("bad.yaml", "a: [1, 2\nb: 3\n"), ("multi.yaml", "a: 1\n---\nb: 2\n")):
            doc = self.write(name, text)
            code, _, err = run("build", "--id", "x", "--title", "X", "--source", doc, "--out", self.tmp / "x.html")
            self.assertEqual(code, 1)
            self.assertIn(f"revly: {name}: not valid YAML", err)
            self.assertNotIn("Traceback", err)


class Files(Base):
    def test_missing_files_and_folders_give_one_line(self):
        for src in (self.tmp / "missing.md", self.tmp):
            code, _, err = run("build", "--id", "x", "--title", "X", "--source", src, "--out", self.tmp / "x.html")
            self.assertEqual(code, 1, src)
            self.assertTrue(err.startswith("revly: "), err)

    def test_edited_keeps_documents_of_the_same_name_apart(self):
        fb = self.write("fb.json", json.dumps({"documents": [
            {"file": "a-notes", "name": "notes.md", "text": "A\n", "edits": 1},
            {"file": "b-notes", "name": "notes.md", "text": "B\n", "edits": 1}]}))
        self.assertEqual(run("edited", fb, "--out-dir", self.tmp / "out")[0], 0)
        self.assertEqual((self.tmp / "out" / "a-notes.md").read_text("utf-8"), "A\n")
        self.assertEqual((self.tmp / "out" / "b-notes.md").read_text("utf-8"), "B\n")

    def test_base_dir_keeps_the_folders_of_documents_of_the_same_name(self):
        a, b = self.write("a/notes.md", "Alpha one.\n"), self.write("b/notes.md", "Beta one two three.\n")
        self.write("base/a/notes.md", "Alpha one.\n")
        self.write("base/b/notes.md", "Beta one two four.\n")
        page = self.tmp / "n-round-2.html"
        code, out, err = run("build", "--id", "n", "--title", "N", "--round", "2", "--source", a, b, "--out", page,
                             "--base-dir", self.tmp / "base")
        self.assertEqual(code, 0, out + err)
        html = page.read_text("utf-8")
        self.assertEqual(html.count('data-chg="changed"'), 1)
        self.assertNotIn('data-chg="new"', html)


class Feedback(Base):
    def test_from_md_reads_quoted_comments_with_heading_lines(self):
        md = ("# T: feedback, round 1\n\nSubmitted: 2026-01-01T00:00:00Z | source: abc\n\n## General feedback\n\n(none)\n\n"
              "## Entries\n\n### First  [Change]\n\nEntry: `a` | f.md > First\n\n> Please:\n>\n> ## not a section\n> ### nor an entry\n\n"
              "### Second  [OK]\n\nEntry: `b` | f.md > Second\n")
        d = parse_feedback_md(md, "abcdef", "t-feedback-round-1")
        self.assertEqual([x["entry"] for x in d["entries"]], ["a", "b"])
        self.assertEqual(d["entries"][0]["comment"], "Please:\n\n## not a section\n### nor an entry")
        self.assertEqual(d["entries"][0]["verdict"], "change")


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class Git(Base):
    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=self.tmp,
                       check=True, capture_output=True)

    def test_a_document_added_since_the_base_is_new_and_options_are_not_revisions(self):
        self.git("init", "-q")
        old = self.write("old.md", "Old.\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "r1")
        new = self.write("new.md", "New.\n")
        page = self.tmp / "g-round-2.html"
        code, out, err = run("build", "--id", "g", "--title", "G", "--round", "2", "--source", old, new, "--out", page,
                             "--base-ref", "HEAD")
        self.assertEqual(code, 0, out + err)
        self.assertIn('data-chg="new"', page.read_text("utf-8"))
        code, _, err = run("build", "--id", "g", "--title", "G", "--round", "2", "--source", old, "--out", page,
                           "--base-ref=--output=x")
        self.assertEqual(code, 1)
        self.assertIn("is not a git revision", err)
        code, _, err = run("build", "--id", "g", "--title", "G", "--round", "2", "--source", old, "--out", page,
                           "--base-ref", "no-such-branch")
        self.assertEqual(code, 1)
        self.assertIn("not found", err)


if __name__ == "__main__":
    unittest.main()
