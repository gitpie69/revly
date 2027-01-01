"""Tests of what people really hand to the commands: no git, other scripts, values as written, damaged files, typos."""
import json
import os
import subprocess
import time
import unittest
from unittest import mock

from test_robustness import HAVE_GIT, Base, run

from revly.core import Model, slug


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd, check=True, capture_output=True)


class Case(Base):
    def one_line(self, needle: str, *args):
        """The command ends with exit code 1 or 2 and a message, never with a traceback."""
        code, out, err = run(*args)
        self.assertIn(code, (1, 2), out + err)
        self.assertIn(needle, err)

    def round_two(self, old: str, new: str, feedback: dict, responses: str, name="d.yaml", extra=()):
        self.write(f"base/{name}", old)
        fb = {"format": "review-feedback/2", "review": "t", "round": 1, "general": [], "entries": [], **feedback}
        page = self.tmp / "t-round-2.html"
        code, out, err = run("build", "--id", "t", "--title", "T", "--round", 2, "--source", self.write(name, new), "--out", page,
                             "--base-dir", self.tmp / "base", "--feedback", self.write("fb.json", json.dumps(fb)),
                             "--responses", self.write("r.yaml", responses), "--strict", *extra)
        return code, out + err, page.read_text("utf-8") if page.exists() else ""


class Git(Case):
    def test_without_git_everything_but_base_ref_works(self):
        doc = self.write("d.md", "One.\n")
        with mock.patch.dict(os.environ, {"PATH": str(self.tmp)}):
            self.assertIn("One.", self.build(doc))
            self.one_line("git was not found", "build", "--id", "t", "--title", "T", "--round", 2, "--source", doc,
                          "--out", self.tmp / "p.html", "--base-ref", "HEAD")

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_a_repository_in_a_folder_with_other_letters(self):
        root = self.tmp / "Gärten 花园"
        doc = self.write("Gärten 花园/übersicht.md", "One.\n")
        git(root, "init", "-q")
        git(root, "add", ".")
        git(root, "commit", "-qm", "one")
        page = root / "review" / "p.html"
        code, out, err = run("build", "--id", "t", "--title", "T", "--source", doc, "--out", page)
        self.assertEqual(code, 0, out + err)
        self.assertIn("<code>review</code>", page.read_text("utf-8"))
        doc.write_text("One.\n\nTwo.\n", "utf-8")
        code, out, err = run("build", "--id", "t", "--title", "T", "--round", 2, "--source", doc, "--out", page, "--base-ref", "HEAD")
        self.assertEqual((code, err), (0, ""))
        html = page.read_text("utf-8")
        self.assertEqual((html.count('data-chg="new"'), html.count('data-chg="same"')), (1, 1))


class Keys(Case):
    def test_letters_of_other_scripts_stay_in_keys(self):
        self.assertEqual([slug(x) for x in ("Über uns!", "Сад и огород", "花园 计划", "a_b--c", "...")],
                         ["uber-uns", "сад-и-огород", "花园-计划", "a-b-c", ""])
        old = Model({"d": ("d.yaml", "花园:\n  大: {a: 1}\n菜园:\n  小: {a: 2}\n")})
        self.assertIn("d:花园", old.index)
        self.assertIn("d:菜园", old.index)

    def test_numbers_as_ids_match_in_responses_and_notes(self):
        fb = {"entries": [{"entry": "1", "verdict": "change", "comment": "x", "attrs": []},
                          {"entry": "007", "verdict": "change", "comment": "y", "attrs": []}]}
        doc = "- id: 1\n  t: a\n- id: 007\n  t: b\n"
        code, out, html = self.round_two(doc, doc, fb, "entries:\n  1: {outcome: applied, text: done}\n  007: {outcome: noted, text: 5}\n",
                                         extra=("--notes", self.write("n.yaml", "1: my note\n")))
        self.assertEqual(code, 0, out)
        self.assertIn("my note", html)
        self.assertNotIn("PROBLEM", out)

    def test_a_note_for_an_unknown_entry_is_reported(self):
        code, out, err = run("build", "--id", "t", "--title", "T", "--source", self.write("d.md", "One.\n"), "--out", self.tmp / "p.html",
                             "--notes", self.write("n.yaml", "nobody: hm\n"))
        self.assertEqual(code, 0, err)
        self.assertIn("PROBLEM: note for unknown entry nobody", out)


class Values(Case):
    def test_plain_values_show_as_written(self):
        doc = self.write("d.yaml", "- id: a\n  zip: 01234\n  start: 12:30\n  version: 1.10\n  on_sale: yes\n  day: 2026-13-45\n  n: {off: 1_000}\n")
        html = self.build(doc)
        for x in ("01234", "12:30", "1.10", "yes", "1_000"):
            self.assertIn(f"<code>{x}</code>", html)
        self.assertIn("2026-13-45", html)
        self.assertIn("<dt>off</dt>", html)
        self.assertEqual(run("verify", self.tmp / "t-round-1.html", "--source", doc)[0], 0)

    def test_a_value_written_differently_is_a_change(self):
        code, out, html = self.round_two("- {id: a, v: 1}\n- {id: b, v: 1.1}\n", "- {id: a, v: 1.0}\n- {id: b, v: 1.10}\n", {}, "{}")
        self.assertEqual(html.count('data-chg="changed"'), 2, out)

    def test_quoting_a_value_is_a_change(self):
        old = "- {id: a, v: 1.10}\n- {id: b, v: [no, x]}\n- {id: c, v: {w: 01234}}\n- {id: d, v: 1}\n- {id: e, v: 1.10, l: [yes]}\n- {id: f, v: 2024-01-05}\n"
        new = '- {id: a, v: "1.10"}\n- {id: b, v: ["no", x]}\n- {id: c, v: {w: "01234"}}\n- {id: d, v: "1"}\n- {id: e, v: 1.10, l: [yes]}\n- {id: f, v: "2024-01-05"}\n'
        code, out, html = self.round_two(old, new, {}, "{}")
        self.assertEqual((html.count('data-chg="changed"'), html.count('data-chg="same"')), (5, 1), out)
        self.assertIn("<del><code>1.10</code></del> <ins><code>&quot;1.10&quot;</code></ins>", html)
        self.assertIn('<span class="chip del">no</span><span class="chip ins">&quot;no&quot;</span><span class="chip">x</span>', html)
        self.assertEqual(run("verify", self.tmp / "t-round-2.html", "--source", self.tmp / "d.yaml")[0], 0)

    def test_long_lists_build_fast(self):
        words = [f"word{i}" for i in range(3000)]
        text = lambda w: "- id: a\n  v:\n" + "".join(f"    - {x}\n" for x in w)
        start = time.perf_counter()
        code, out, html = self.round_two(text(words), text(["new", *words[1:]]), {}, "{}")
        self.assertEqual((html.count('class="chip ins"'), html.count('class="chip del"')), (1, 1), out)
        self.assertLess(time.perf_counter() - start, 15)  # every item against every other takes about 25 s

    def test_lines_of_a_text_are_no_comments(self):
        m = Model({"d": ("d.yaml", "- id: a\n  script: |\n    run\n    # not a comment\n- id: b\n  # a comment\n  t: x\n")})
        self.assertEqual(m.index["b"].notes, [])
        self.assertEqual([a.notes for a in m.index["b"].attrs], [[], ["a comment"]])
        self.assertEqual(m.index["a"].l2, 4)

    def test_verify_accepts_empty_files_and_long_headings(self):
        docs = [self.write("empty.yaml", ""), self.write("only.yaml", "# nothing yet\n"), self.write("empty.md", ""),
                self.write("long.md", "# " + "many words " * 30 + "\n\nText.\n")]
        self.build(*docs)
        code, out, _ = run("verify", self.tmp / "t-round-1.html", "--source", *docs)
        self.assertEqual(code, 0, out)

    def test_underlined_headings(self):
        m = Model({"d": ("d.md", "Garden\n======\n\nBeds and\npaths\n---\n\nText.\n\n---\n")})
        self.assertEqual([(e.kind, e.title) for e in m.files[0].walk()][1:],
                         [("section", "Garden"), ("section", "Beds and paths"), ("entry", "Text."), ("entry", "Horizontal rule")])

    def test_a_line_below_a_quote_or_a_comment_is_no_underline(self):
        m = Model({"d": ("d.md", "> A quote\n---\n\nText.\n\n<!-- note\n---\n-->\n\n> Two\n===\n\nIntro:\n> three\n---\n")})
        self.assertNotIn("section", [e.kind for e in m.files[0].walk()])


class Damaged(Case):
    def test_an_emptied_text_needs_an_answer(self):
        fb = {"entries": [{"entry": "d:one", "verdict": None, "comment": "", "attrs": [], "edited": ""}]}
        code, out, html = self.round_two("One.\n\nTwo.\n", "One.\n\nTwo.\n", fb, "{}", name="d.md")
        self.assertEqual(code, 1)
        self.assertIn("no response for entry d:one", out)
        self.assertIn("(text removed)", html)

    def test_responses(self):
        for text, needle in (('entries: {a: done as asked}', "{outcome: ..., text: ...}"), ("entries: [a]", "must be a mapping"),
                             ("entries: {a: {outcome: aplied}}", "aplied"), ("- a\n", "must be a mapping")):
            with self.subTest(text):
                code, out, _ = self.round_two("- id: a\n", "- id: a\n", {}, text)
                self.assertEqual(code, 1)
                self.assertIn(needle, out)

    def test_feedback_files(self):
        doc = self.write("d.md", "One.\n")
        self.write("base/d.md", "One.\n")
        bad = [self.write("list.json", "[1]"), self.write("other.json", '{"hello": 1}'), self.write("text.json", "no json"),
               self.write("utf16.json", "{}", "utf-16"), self.write("odd.json", '{"format": "review-feedback/2", "entries": [1]}')]
        for f in bad:
            with self.subTest(f.name):
                self.one_line(f.name, "build", "--id", "t", "--title", "T", "--round", 2, "--source", doc, "--out", self.tmp / "p.html",
                              "--base-dir", self.tmp / "base", "--feedback", f)
        for f in (bad[0], bad[2], bad[3]):
            self.one_line(f.name, "edited", f, "--out-dir", self.tmp / "e")
        code, out, _ = self.round_two("- id: a\n", "- id: a\n", {"review": "other", "round": 4}, "{}")
        self.assertIn("belongs to the review other", out)
        self.assertIn("is from round 4", out)

    def test_from_md_never_replaces_an_export(self):
        md = self.write("f.md", "# T: feedback, round 1\n\nSubmitted: 2026-01-01T10:00:00Z | source: abc\n")
        js = self.write("f.json", "{}")
        self.one_line("exists already", "from-md", md, "--sha", "abc")
        self.one_line("exists already", "from-md", md, "--sha", "abc", "--out", js)
        self.assertEqual(js.read_text("utf-8"), "{}")
        self.one_line("is not a feedback file", "from-md", self.write("g.md", "# Notes\n"), "--sha", "abc")
        self.assertFalse((self.tmp / "g.json").exists())


class Typos(Case):
    def test_build_refuses_what_cannot_be_meant(self):
        doc = self.write("d.md", "One.\n")
        args = ["build", "--id", "t", "--title", "T", "--source", doc, "--out"]
        self.one_line("would overwrite", *args, doc)
        self.assertEqual(doc.read_text("utf-8"), "One.\n")
        self.one_line("counts from 1", *args, self.tmp / "p.html", "--round", 0)
        self.one_line("is not a folder", *args, self.tmp / "p.html", "--round", 2, "--base-dir", self.tmp / "nowhere")
        self.one_line("is a folder", "build", "--id", "t", "--title", "T", "--out", self.tmp / "p.html", "--source", self.tmp)
        self.one_line("no file matches", "build", "--id", "t", "--title", "T", "--out", self.tmp / "p.html", "--source", self.tmp / "*.txt")

    def test_patterns_work_without_a_shell(self):
        self.write("a.md", "One.\n")
        self.write("b.md", "Two.\n")
        html = self.build(self.tmp / "*.md")
        self.assertIn("One.", html)
        self.assertIn("Two.", html)


if __name__ == "__main__":
    unittest.main()
