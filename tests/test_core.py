"""Tests of the document model, the rendering and the round logic."""
import unittest
from types import SimpleNamespace as NS

from revly.core import Model, Renderer, draft_entries, parse_feedback_md, split_blocks

OLD = """- id: x
  en: one two three
  facts:
    - {id: f1, en: a}
    - {id: f2, en: b}
- id: y
  en: keep
"""
NEW = """- id: x
  en: one 2 three
  facts:
    - {id: f1, en: a}
    - {id: f3, en: c}
- id: y
  en: keep
"""


def opts(round_=2, **kw):
    return NS(round=round_, title="t", id="t", **kw)


def yaml_model(text, name="a.yaml"):
    return Model({"a": (name, text)})


class YamlRounds(unittest.TestCase):
    def setUp(self):
        self.m, self.b = yaml_model(NEW), yaml_model(OLD)

    def test_status_and_removed(self):
        r = Renderer(opts(), self.m, self.b, None, None, None)
        st = {k: r.status(self.m.index[k]) for k in ("x", "f1", "f3", "y")}
        self.assertEqual(st, {"x": "changed", "f1": "same", "f3": "new", "y": "same"})
        self.assertEqual(r.removed_keys, {"f2"})
        page = r.page("sha")
        self.assertIn("<del>two</del>", page)
        self.assertIn("<ins>2</ins>", page)
        self.assertIn('data-chg="removed"', page)

    def test_moved_entry_is_compared_with_its_old_key(self):
        r = Renderer(opts(), self.m, self.b, None, {"moved": {"f2": "f3"}}, None)
        self.assertEqual(r.status(self.m.index["f3"]), "changed")
        self.assertFalse(r.removed_keys)

    def test_feedback_and_response_follow_a_moved_entry(self):
        fb = {"entries": [{"key": "f2", "verdict": "change", "comment": "split it", "attrs": []}]}
        resp = {"moved": {"f2": "f3"}, "entries": {"f2": {"outcome": "applied", "text": "done here"}}}
        r = Renderer(opts(), self.m, self.b, fb, resp, None)
        self.assertTrue(r.unreviewed(self.m.index["f1"]))
        self.assertFalse(r.unreviewed(self.m.index["f3"]))
        pg = r.page("sha")
        self.assertIn("done here", pg)
        self.assertIn("split it", pg)
        self.assertIn('data-unrev="1"', pg)

    def test_a_key_that_moved_away_is_not_compared_with_its_new_owner(self):
        m5 = yaml_model("- id: x\n  en: one 2 three\n  facts:\n    - {id: f1, en: a}\n    - {id: f2, en: z}\n")
        r = Renderer(opts(), m5, self.b, None, {"moved": {"f2": "f9"}}, None)
        self.assertEqual(r.status(m5.index["f2"]), "new")

    def test_feedback_on_a_removed_entry(self):
        fb = {"entries": [{"key": "gone-ok", "title": "old", "verdict": "ok", "comment": "", "attrs": []},
                          {"key": "gone-c", "title": "old fact", "verdict": "change", "comment": "where did it go", "attrs": []}]}
        resp = {"entries": {"gone-c": {"see": "x", "outcome": "noted", "text": "it is in x"}}}
        r = Renderer(opts(), self.m, self.b, fb, resp, None)
        self.assertEqual(set(r.gone), {"gone-ok", "gone-c"})
        self.assertEqual(r.gone_on, {"x": ["gone-c"]})
        pg = r.page("sha")
        self.assertIn("where did it go", pg)
        self.assertIn("it is in x", pg)
        self.assertIn("on the removed entry &quot;old fact&quot;", pg)

    def test_feedback_on_a_file_from_a_draft(self):
        draft = {"format": "review-draft/1", "state": {"entries": {
            "file:a": {"verdict": "question", "comment": "first and last name", "attrs": {}},
            "x": {"verdict": "ok", "comment": "", "attrs": {}}}}}
        self.assertEqual([x["key"] for x in draft_entries(draft)], ["file:a", "x"])
        fb = {"entries": [{"key": "x", "verdict": "ok", "comment": "", "attrs": []}]}
        fb["entries"] += [x for x in draft_entries(draft) if x["key"] != "x"]
        resp = {"entries": {"file:a": {"outcome": "applied", "text": "split into first and last"}}}
        pg = Renderer(opts(), self.m, self.b, fb, resp, None).page("sha")
        self.assertIn("first and last name", pg)
        self.assertIn("split into first and last", pg)


class YamlComments(unittest.TestCase):
    def test_comments_go_to_the_file_the_entry_and_the_attribute(self):
        c = yaml_model("# head\n\n- id: x\n  # about en\n  en: hi  # trailing\n  tags: [a, b]\n")
        self.assertEqual(c.files[0].notes, ["head"])
        en = next(a for a in c.index["x"].attrs if a.name == "en")
        self.assertEqual((en.notes, en.inl), (["about en"], ["trailing"]))

    def test_a_changed_comment_is_a_change(self):
        c1, c2 = yaml_model("- id: x\n  # one\n  en: a\n"), yaml_model("- id: x\n  # two\n  en: a\n")
        r = Renderer(opts(), c2, c1, None, None, None)
        self.assertEqual(r.status(c2.index["x"]), "changed")
        self.assertIn("<del>one</del>", r.page("sha"))

    def test_title_from_a_mapping_of_texts(self):
        m = yaml_model("- id: x\n  title: {en: Hello, de: Hallo}\n")
        self.assertEqual(m.index["x"].title, "Hello")

    def test_titles_and_keys_without_title_fields(self):
        m = yaml_model("- id: x\n  kind: note\n  body: Some longer text\n- year: 2024\n  body: Other text\n")
        self.assertEqual(m.index["x"].title, "Some longer text")
        self.assertIn("file:a/2024", m.index)

    def test_key_and_title_fields(self):
        text = "- skill: C\n  years: 5\n"
        self.assertIn("file:a/c", yaml_model(text).index)
        m = Model({"a": ("a.yaml", text)}, key_fields=["years"], title_fields=["years"])
        self.assertEqual(m.index["file:a/5"].title, "5")


class YamlOptions(unittest.TestCase):
    def test_links_are_listed_under_their_target(self):
        m = yaml_model("- id: p1\n  en: project\n- id: x\n  en: fact\n  projects: [p1]\n  details:\n    - {id: d1, en: more}\n")
        r = Renderer(opts(1, links=["projects"]), m, None, None, None, None)
        self.assertEqual([e.key for _, e in r.backlinks["p1"]], ["x"])
        pg = r.page("sha")
        self.assertIn('class="backlinks"', pg)
        self.assertIn("and its 1 sub-entry", pg)
        self.assertIn('href="#x"', pg)

    def test_badges(self):
        m = yaml_model("- id: x\n  name: A\n  status: draft\n")
        self.assertIn('data-badge="status">status draft<', Renderer(opts(1, badges=["status"]), m, None, None, None, None).page("s"))
        self.assertNotIn("data-badge", Renderer(opts(1), m, None, None, None, None).page("s"))


MD = """---
title: T
---

# Guide

Intro paragraph
over two lines.

## Steps

- first item
- second item
  continued

| A | B |
|---|---|
| 1 | 2 |

```sh
run it
```
"""


class Markdown(unittest.TestCase):
    def test_blocks(self):
        kinds = [k for k, *_ in split_blocks(MD.split("\n"), True)]
        self.assertEqual(kinds, ["front", "heading", "para", "heading", "item", "item", "table-head", "row", "code"])

    def test_sections_and_entries(self):
        m = Model({"g": ("guide.md", MD)})
        guide = m.index["g:guide"]
        self.assertEqual(guide.kind, "section")
        steps = m.index["g:steps"]
        self.assertIs(steps.parent, guide)
        texts = [c.text for c in steps.children()]
        self.assertIn("- second item\n  continued", texts)
        self.assertIn("```sh\nrun it\n```", texts)
        self.assertEqual(m.index["g:intro-paragraph-over-two-lines"].t1, 7)

    def test_plain_text_paragraphs(self):
        kinds = split_blocks("a\nb\n\n\nc\n".split("\n"), False)
        self.assertEqual(kinds, [("para", 1, 2, 0), ("para", 5, 5, 0)])

    def test_same_text_twice_gets_two_keys(self):
        m = Model({"t": ("t.txt", "Same.\n\nSame.\n")})
        self.assertEqual(sorted(k for k in m.index if k != "file:t"), ["t:same", "t:same-2"])

    def test_page_offers_edit_text_on_text_blocks_only(self):
        m = Model({"t": ("t.txt", "Hello.\n"), "a": ("a.yaml", "- id: x\n  en: a\n")})
        pg = Renderer(opts(1), m, None, None, None, None).page("s")
        self.assertIn('data-entry="t:hello" data-file="t"', pg)
        self.assertEqual(pg.split("<script")[0].count('data-text="1"'), 1)
        self.assertIn('"files": {"t": "t.txt", "a": "a.yaml"}', pg)


class TextRounds(unittest.TestCase):
    def test_an_inserted_paragraph_shifts_nothing(self):
        old = Model({"t": ("t.txt", "One.\n\nTwo.\n\nThree.\n")})
        new = Model({"t": ("t.txt", "One.\n\nNew one.\n\nTwo.\n\nThree, changed.\n")})
        r = Renderer(opts(), new, old, None, None, None)
        st = {k: r.status(e) for k, e in new.index.items() if e.kind != "file"}
        self.assertEqual(st, {"t:one": "same", "t:new-one": "new", "t:two": "same", "t:three-changed": "changed"})
        self.assertEqual(r.old_key("t:three-changed"), "t:three")
        self.assertFalse(r.removed_keys)

    def test_a_removed_paragraph(self):
        old = Model({"t": ("t.txt", "One.\n\nTwo.\n")})
        new = Model({"t": ("t.txt", "One.\n")})
        r = Renderer(opts(), new, old, None, None, None)
        self.assertEqual(r.removed_keys, {"t:two"})

    def test_feedback_with_edited_text_asks_for_a_response(self):
        old = Model({"t": ("t.txt", "One.\n")})
        new = Model({"t": ("t.txt", "Uno.\n")})
        fb = {"entries": [{"key": "t:one", "verdict": None, "comment": "", "attrs": [], "edited": "Uno."}]}
        pg = Renderer(opts(), new, old, fb, {"entries": {"t:one": {"outcome": "applied", "text": "taken over"}}}, None).page("s")
        self.assertIn("Your wording:", pg)
        self.assertIn("taken over", pg)


FEEDBACK_MD = """# Sample: feedback, round 1

Submitted: 2026-01-01T10:00:00.000Z | source: abcdef012345

Entries with feedback: 2 | OK 0 | Change 1 | Delete 0 | Question 0 | general notes 1

## General feedback

1. [g1] Shorter,
   please.

## Entries

### Tomato  [Change]

Entry: `tomato` | plants.yaml > Tomato

Sow earlier.

- Attribute `sow`: February
  Current value: March

### Hello

Entry: `t:hello` | t.txt > Hello

Edited text:
~~~~~~~~~
Hello,
~~~~~~~~
world.
~~~~~~~~~

## Edited documents

### t.txt (`t`)

~~~~~~~~~
Hello,
~~~~~~~~
world.
~~~~~~~~~
"""


class FromMarkdown(unittest.TestCase):
    def test_round_trip_of_the_markdown_export(self):
        d = parse_feedback_md(FEEDBACK_MD, "abcdef0123456789", "sample-feedback-round-1")
        self.assertEqual(d["review"], "sample")
        self.assertEqual(d["round"], 1)
        self.assertEqual(d["general"], [{"id": "g1", "text": "Shorter,\nplease."}])
        tomato, hello = d["entries"]
        self.assertEqual((tomato["entry"], tomato["verdict"], tomato["comment"]), ("tomato", "change", "Sow earlier."))
        self.assertEqual(tomato["attrs"], [{"name": "sow", "note": "February"}])
        self.assertEqual(hello["edited"], "Hello,\n~~~~~~~~\nworld.")
        self.assertEqual(hello["comment"], "")
        self.assertEqual(d["documents"], [{"file": "t", "name": "t.txt", "text": "Hello,\n~~~~~~~~\nworld."}])

    def test_wrong_sha_is_refused(self):
        with self.assertRaises(SystemExit):
            parse_feedback_md(FEEDBACK_MD, "999", "x")


if __name__ == "__main__":
    unittest.main()
