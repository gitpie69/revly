#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Revly: review easily.

Builds one self-contained HTML page from a set of documents (YAML data files, Markdown documents, plain text).
The reviewer works through it offline: a verdict (OK, Change, Delete, Question) and a comment per entry, a note
per YAML attribute, the wording they want for a text block ("Edit text"), and general feedback not tied to an
entry. Feedback is kept in the browser and exported as JSON and Markdown; edited text comes back as whole
documents. The next round shows what changed since the round before (word diff, new and removed entries), the
author's response to every piece of feedback, and fresh feedback boxes.

Entries per format:
  YAML      every item with all its attributes and the file's comments. An item's `id` is its key; items
            without one get <parent>/<group>/<name> or an index. Keys must stay stable between rounds: a renamed
            or moved item is named in the responses (`moved: {old: new}`), otherwise it shows as removed and new.
  Markdown  a section per heading; an entry per paragraph, list item, table row, code block and front matter.
  Text      an entry per paragraph (blocks separated by blank lines).
  Word      .docx: the body as Markdown text, one entry per heading, paragraph, list item or table row. Headers,
            footers, footnotes, comments, text boxes and images are left out; tracked changes show as accepted.
            Edited text comes back as Markdown (<name>.docx.md); Revly never writes a Word file. Old .doc files
            must be saved as .docx first.
  Entries of Markdown and text documents are matched between rounds by their text, so an inserted or deleted
  paragraph moves nothing; `moved` in the responses overrules a match.

Usage:
    revly build --id <review-id> --title "<title>" --round 1 --source <files> --out <dir>/<review-id>-round-1.html
    revly build --id <review-id> --title "<title>" --round 2 --source <files> --out <dir>/<review-id>-round-2.html \
        --base-ref <git revision of round 1> --feedback <dir>/<review-id>-feedback-round-1.json \
        --responses <dir>/<review-id>-responses-round-1.yaml [--strict]
    revly verify <page.html> --source <files>     # the page holds every value, comment and text block
    revly edited <feedback.json> --out-dir <dir>   # write the documents with the reviewer's edited text
    revly from-md <feedback.md> --sha <source sha> [--out <feedback.json>]   # JSON export lost: rebuild it
    revly skill install --agent claude|codex|copilot [--user]   # install the agent skill

Files the author writes (YAML or JSON):
  responses  entries: {<key>: {outcome: applied|partly|declined|question|noted|side-effect, text: ...}},
             general: {<note id>: {outcome, text}}, moved: {<old key>: <new key>}; on feedback for an entry the
             page showed as removed: see: <key of an entry of the new page>. Keys are those of the round the
             feedback was given on.
  notes      {<entry key>: "text"}: an author's note shown on an entry (round 1: anomalies, remarks).
"""
from __future__ import annotations

import argparse
import bisect
import datetime as dt
import difflib
import glob
import hashlib
import os
import html
import json
import re
import subprocess
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

from . import __version__
from .word import WordError, docx_blocks

yaml = None  # PyYAML, imported on first use
YamlLoader = None  # its safe loader, which keeps numbers, dates and truth values as they are written


class Written(str):
    """A plain YAML value that reads differently once parsed (1.10, 01234, 12:30, yes): kept as it is written."""
    value: object = None


def need_yaml():
    global yaml, YamlLoader
    if yaml is None:
        try:
            import yaml as module
        except ImportError:
            raise SystemExit("revly: YAML documents need PyYAML (pip install pyyaml)")

        class Loader(module.SafeLoader):
            pass

        def scalar(loader, node):
            try:
                v = module.SafeLoader.yaml_constructors[node.tag](loader, node)
            except ValueError:  # looks like a date or a number and is none (2026-13-45)
                v = node.value
            if fmt(norm(v)) == node.value:
                return v
            w = Written(node.value)
            w.value = v
            return w
        for tag in ("int", "float", "bool", "timestamp"):
            Loader.add_constructor("tag:yaml.org,2002:" + tag, scalar)
        yaml, YamlLoader = module, Loader
    return yaml


def load_yaml(text: str):
    return need_yaml().load(text, YamlLoader)


ASSETS = Path(__file__).resolve().parent / "assets"
FORMATS = {".yaml": "yaml", ".yml": "yaml", ".md": "markdown", ".markdown": "markdown", ".docx": "word"}
NAMEKEYS = ("name", "title", "label", "key")
TITLEKEYS = ("title", "name", "label", "heading", "summary", "text", "description")
MISSING = object()
OUTCOMES = {"applied": "Applied", "partly": "Partly applied", "declined": "Not applied", "question": "Question for you",
            "noted": "Noted", "side-effect": "Side effect"}
MONO_BLOCKS = ("code", "row", "table-head", "front")
LONG_TITLE = 160  # a longer title is cut in the head of its entry


def fmt_of(name: str) -> str:
    return FORMATS.get(Path(name).suffix.lower(), "text")


def is_word(name: str) -> bool:
    """A Word document: read as Markdown text, never written."""
    return Path(name).suffix.lower() == ".docx"


# ---------------------------------------------------------------- model
def norm(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return Written(v.isoformat())
    if isinstance(v, dict):
        return {fmt(norm(k)): norm(x) for k, x in v.items()}
    if isinstance(v, list):
        return [norm(x) for x in v]
    return v


def fmt(v) -> str:
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    return str(v)


def is_flag(v) -> bool:
    return isinstance(v, bool) or (isinstance(v, Written) and isinstance(v.value, bool))


def identity(v) -> str:
    """The same for values that are equal and written alike: 1, 1.0, true and "1" are four values, 1.10 and "1.10" two."""
    def tagged(v):
        if isinstance(v, dict):
            return {k: tagged(x) for k, x in v.items()}
        if isinstance(v, list):
            return ["list", *map(tagged, v)]
        return ["plain", str(v)] if isinstance(v, Written) else v
    return json.dumps(tagged(v), sort_keys=True, default=str)


def same(a, b) -> bool:
    return identity(a) == identity(b)


def slug(s, n=48) -> str:
    """Lower-case words joined by hyphens, for keys. Accents are folded (u for u with dots); letters and digits
    without a counterpart in ASCII (other scripts) stay as they are."""
    out: list[str] = []
    for c in unicodedata.normalize("NFC", str(s)):
        folded = unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode("ascii")
        kind = unicodedata.category(c)[0]
        if folded:
            out.append(folded.lower())
        elif kind in "LN" or (kind == "M" and out and not out[-1].isascii()):
            out.append(c.lower())
    return re.sub(r"[^a-z0-9\u0080-\U0010ffff]+", "-", "".join(out)).strip("-")[:n].strip("-")


def first_str(d: dict) -> str:
    """The first non-empty string value of a mapping (e.g. one text in several languages)."""
    return next((v for v in d.values() if isinstance(v, str) and v.strip()), "")


def humanize(s):
    return re.sub(r"[_-]+", " ", s)


class Holder:
    """Anything that can receive YAML comments."""

    def __init__(self, line: int, depth: float):
        self.line, self.depth, self.notes, self.inl = line, depth, [], []


class Attr(Holder):
    def __init__(self, name, value, line, depth):
        super().__init__(line, depth)
        self.name, self.value = name, value


class Group(Holder):
    def __init__(self, label, line, depth):
        super().__init__(line, depth)
        self.label, self.entries = label, []


class Entry(Holder):
    """A file, a section or an entry. YAML entries carry attributes; text entries carry `text` (their own lines t1..t2)."""

    def __init__(self, key, kind, file, parent, label, line, depth):
        super().__init__(line, depth)
        self.key, self.kind, self.file, self.parent, self.label = key, kind, file, parent, label
        self.title, self.attrs, self.groups, self.l1, self.l2 = "", [], [], 0, 0
        self.raw = None
        self.text, self.t1, self.t2, self.bkind, self.fmt = None, 0, 0, "", "yaml"

    def attr_dict(self):
        return {a.name: a.value for a in self.attrs}

    def children(self):
        return [c for g in self.groups for c in g.entries]

    def walk(self):
        yield self
        for c in self.children():
            yield from c.walk()


class Keys:
    """Hands out unique keys (shared by all files of a page)."""

    def __init__(self):
        self.used: set[str] = set()

    def claim(self, key):
        k, i = key, 2
        while k in self.used:
            k = f"{key}-{i}"
            i += 1
        self.used.add(k)
        return k


# ---- YAML
def is_scalar(n):
    return isinstance(n, yaml.ScalarNode)


def is_flat(n):
    if is_scalar(n):
        return True
    if isinstance(n, yaml.SequenceNode):
        return all(is_scalar(x) for x in n.value)
    return all(is_flat(v) for _, v in n.value)


def is_collection(n):
    return isinstance(n, yaml.MappingNode) and len(n.value) >= 2 and all(isinstance(v, yaml.MappingNode) for _, v in n.value)


def is_attr_like(n):
    return is_scalar(n) or (isinstance(n, yaml.SequenceNode) and all(is_scalar(x) for x in n.value)) or \
        (isinstance(n, yaml.MappingNode) and is_flat(n) and not is_collection(n))


class YamlBuilder:
    def __init__(self, fid: str, text: str, keys: Keys, key_fields=NAMEKEYS, title_fields=TITLEKEYS):
        need_yaml()
        self.stem, self.text, self.keys = fid, text, keys
        self.key_fields, self.title_fields = tuple(key_fields), tuple(title_fields)
        self.lines = text.split("\n")
        self.loader = YamlLoader(text)
        self.holders: list[Holder] = []
        self.literal: set[int] = set()  # lines inside a text that spans lines: a # there starts no comment

    def val(self, node):
        return norm(self.loader.construct_object(node, deep=True))

    def claim(self, key):
        return self.keys.claim(key)

    def span(self, node):
        l1 = node.start_mark.line
        e = node.end_mark
        l2 = e.line if e.column > 0 else e.line - 1
        l2 = min(max(l2, l1), len(self.lines) - 1)
        while l2 > l1 and (not self.lines[l2].strip() or (self.lines[l2].lstrip().startswith("#") and l2 not in self.literal)):
            l2 -= 1
        return l1 + 1, l2 + 1

    def inline(self, node):
        if node.end_mark.line != node.start_mark.line:
            return None
        rest = self.lines[node.end_mark.line][node.end_mark.column:]
        m = re.match(r"\s+#\s?(.*)$", rest)
        return m.group(1).strip() if m and m.group(1).strip() else None

    def build(self, name: str) -> Entry:
        fe = self.build_file(name)
        self.assign_comments(fe)
        return fe

    def build_file(self, name: str) -> Entry:
        root = self.loader.get_single_node()
        self.mark_literal(root)
        fe = Entry(f"file:{self.stem}", "file", self.stem, None, None, -1, 0)
        fe.title = name
        fe.l1, fe.l2 = 1, len(self.text.rstrip("\n").split("\n"))
        if root is None:
            return fe
        if isinstance(root, yaml.SequenceNode):
            g = Group(None, root.start_mark.line, 0.25)
            fe.groups.append(g)
            g.entries = self.items(fe, g, root, 1)
        elif isinstance(root, yaml.MappingNode):
            g = Group(None, root.start_mark.line, 0.25)
            for kn, vn in root.value:
                name_ = str(kn.value)
                if is_scalar(vn) or (isinstance(vn, yaml.SequenceNode) and all(is_scalar(x) for x in vn.value)):
                    self.add_attr(fe, name_, kn, vn)
                else:
                    g.entries.append(self.section(fe, name_, kn, vn))
            if g.entries:
                fe.groups.append(g)
        else:
            fe.attrs.append(Attr("value", self.val(root), root.start_mark.line, 0.5))
        return fe

    def mark_literal(self, root):
        todo, seen = [root] if root is not None else [], set()
        while todo:
            node = todo.pop()
            if id(node) in seen:
                continue
            seen.add(id(node))
            if isinstance(node, yaml.MappingNode):
                todo += [x for pair in node.value for x in pair]
            elif isinstance(node, yaml.SequenceNode):
                todo += node.value
            else:
                end = node.end_mark
                self.literal.update(range(node.start_mark.line + 1, end.line + (1 if end.column > 0 else 0)))

    def inline_all(self, node) -> list[str]:
        """The trailing comments of a value: of its line, or of every line of a value that spans lines."""
        if node.start_mark.line == node.end_mark.line or isinstance(node, yaml.ScalarNode):
            c = self.inline(node)
            return [c] if c else []
        out = []
        for x in (node.value if isinstance(node, yaml.SequenceNode) else [v for _, v in node.value]):
            out += self.inline_all(x)
        return out

    def add_attr(self, e: Entry, name, kn, vn):
        a = Attr(name, self.val(vn), kn.start_mark.line, e.depth + 0.5)
        if vn.start_mark.line != vn.end_mark.line and not isinstance(vn, yaml.ScalarNode):
            c = self.inline_key(kn)
            if c:
                a.inl.append(c)
        a.inl += self.inline_all(vn)
        e.attrs.append(a)
        self.holders.append(a)

    def section(self, parent: Entry, name, kn, vn) -> Entry:
        e = Entry(self.claim(f"{self.stem}:{slug(name)}"), "section", self.stem, parent, None, kn.start_mark.line, 1)
        e.title = humanize(name)
        e.raw = name
        e.l1, e.l2 = kn.start_mark.line + 1, self.span(vn)[1]
        self.holders.append(e)
        if isinstance(vn, yaml.MappingNode):
            self.fill(e, vn)
        else:
            g = Group(None, vn.start_mark.line, 1.25)
            e.groups.append(g)
            g.entries = self.items(e, g, vn, 2)
        return e

    def fill(self, e: Entry, node):
        if is_collection(node):
            g = Group(None, node.start_mark.line, e.depth + 0.25)
            e.groups.append(g)
            for kn, vn in node.value:
                g.entries.append(self.sub_entry(e, g.label, kn, vn))
            return
        for kn, vn in node.value:
            name = str(kn.value)
            if is_attr_like(vn):
                self.add_attr(e, name, kn, vn)
                continue
            g = Group(name, kn.start_mark.line, e.depth + 0.25)
            self.holders.append(g)
            c = self.inline_key(kn)
            if c:
                g.inl.append(c)
            e.groups.append(g)
            if isinstance(vn, yaml.SequenceNode):
                g.entries = self.items(e, g, vn, e.depth + 1)
            elif is_collection(vn):
                for k2, v2 in vn.value:
                    g.entries.append(self.sub_entry(e, name, k2, v2))
            else:
                g.entries.append(self.sub_entry(e, name, kn, vn, single=True))

    def inline_key(self, kn):
        rest = self.lines[kn.end_mark.line][kn.end_mark.column:]
        m = re.match(r"\s*:\s+#\s?(.*)$", rest)
        return m.group(1).strip() if m and m.group(1).strip() else None

    def sub_entry(self, parent: Entry, label, kn, vn, single=False) -> Entry:
        name = str(kn.value)
        if single:
            key = self.claim(f"{parent.key}/{slug(name)}")
        else:
            key = self.claim(f"{parent.key}/{slug(label) + '/' if label else ''}{slug(name) or 'item'}")
        e = Entry(key, "entry", self.stem, parent, label if not single else name, kn.start_mark.line, parent.depth + 1)
        e.l1, e.l2 = kn.start_mark.line + 1, self.span(vn)[1]
        self.holders.append(e)
        if isinstance(vn, yaml.MappingNode):
            self.fill(e, vn)
        e.title = self.pick_title(e, name)
        return e

    def items(self, parent: Entry, group: Group, seq, depth) -> list[Entry]:
        out = []
        for i, item in enumerate(seq.value):
            line = item.start_mark.line
            if isinstance(item, yaml.MappingNode):
                d = {str(k.value): v for k, v in item.value}
                idn = d.get("id")
                if idn is not None and is_scalar(idn):
                    key = self.claim(str(idn.value))
                else:
                    part = ""
                    for f in self.key_fields:
                        n = d.get(f)
                        if n is None:
                            continue
                        v = self.val(n)
                        part = first_str(v) if isinstance(v, dict) else fmt(v)
                        if part:
                            break
                    if not part:  # else the first short value of the item (a year, a short name)
                        for kn_, vn_ in item.value:
                            if is_scalar(vn_):
                                v = self.val(vn_)
                                if isinstance(v, (str, int, float)) and not is_flag(v) and 0 < len(fmt(v)) <= 40:
                                    part = fmt(v)
                                    break
                    key = self.claim(f"{parent.key}/{slug(group.label or '')}/{slug(part) or 'item' + str(i + 1)}".replace("//", "/"))
                e = Entry(key, "entry", self.stem, parent, group.label, line, parent.depth + 1)
                e.l1, e.l2 = self.span(item)
                self.holders.append(e)
                self.fill(e, item)
                c = self.inline(item)
                if c:
                    e.inl.append(c)
                e.title = self.pick_title(e, f"item {i + 1}")
            else:
                key = self.claim(f"{parent.key}/{slug(group.label or '')}/item{i + 1}".replace("//", "/"))
                e = Entry(key, "entry", self.stem, parent, group.label, line, parent.depth + 1)
                e.l1 = e.l2 = line + 1
                self.holders.append(e)
                e.attrs.append(Attr("value", self.val(item), line, e.depth + 0.5))
                e.title = fmt(e.attrs[0].value)
            out.append(e)
        return out

    def pick_title(self, e: Entry, fallback: str) -> str:
        """A title field; else the first attribute that reads as text (has a space); else the id."""
        d = e.attr_dict()
        text = lambda v: (first_str(v) if isinstance(v, dict) else v if isinstance(v, str) else "").strip()
        for f in self.title_fields:
            v = d.get(f)
            if text(v):
                return text(v)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return fmt(v)
        for name, v in d.items():
            if name != "id" and not isinstance(v, Written) and " " in text(v):
                return text(v)
        return str(d["id"]) if isinstance(d.get("id"), (str, int)) else fallback

    def assign_comments(self, fe: Entry):
        by_line: dict[int, Holder] = {}
        for h in sorted(self.holders, key=lambda h: (h.line, h.depth)):
            by_line.setdefault(h.line, h)
        order = sorted(by_line)
        lines = self.lines
        # header block: comments at the top followed by a blank line
        i = 0
        block = []
        while i < len(lines) and (not lines[i].strip() or lines[i].lstrip().startswith("#")):
            block.append(i)
            i += 1
        header = set()
        seen_comment = False
        for j in block:
            if lines[j].lstrip().startswith("#"):
                seen_comment = True
            elif seen_comment:
                header = {k for k in block if k < j and lines[k].lstrip().startswith("#")}
                break
        for n, ln in enumerate(lines):
            if not ln.lstrip().startswith("#") or n in self.literal:
                continue
            text = ln.strip().lstrip("#").strip()
            if not text:
                continue
            if n in header:
                fe.notes.append(text)
                continue
            k = bisect.bisect_right(order, n)
            target = by_line[order[k]] if k < len(order) else fe
            target.notes.append(text)


# ---- Markdown and plain text
HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
UNDERLINE = re.compile(r"^ {0,3}(=+|-{2,})[ \t]*$")  # makes the paragraph above it a heading
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
ITEM = re.compile(r"^ ?(?:[-*+]|\d{1,9}[.)])(?:[ \t]+|$)")
RULE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
TSEP = re.compile(r"^ {0,3}\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")


def split_blocks(lines: list[str], markdown: bool) -> list[tuple[str, int, int, int]]:
    """The blocks of a text as (kind, first line, last line, heading level); lines count from 1."""
    out: list[tuple[str, int, int, int]] = []
    n, i = len(lines), 0

    def blank(k):
        return not lines[k].strip()

    if not markdown:
        while i < n:
            if blank(i):
                i += 1
                continue
            j = i
            while j + 1 < n and not blank(j + 1):
                j += 1
            out.append(("para", i + 1, j + 1, 0))
            i = j + 1
        return out

    def starts(k):
        t = lines[k]
        return bool(HEADING.match(t) or FENCE.match(t) or RULE.match(t) or ITEM.match(t) or t.lstrip().startswith("|"))

    if n and lines[0].strip() == "---":
        for j in range(1, n):
            if lines[j].strip() in ("---", "..."):
                out.append(("front", 1, j + 1, 0))
                i = j + 1
                break
    while i < n:
        t = lines[i]
        if blank(i):
            i += 1
            continue
        m = FENCE.match(t)
        if m:
            f = m.group(1)
            close = re.compile(r"^ {0,3}" + re.escape(f[0]) + "{" + str(len(f)) + r",}[ \t]*$")
            j = i + 1
            while j < n and not close.match(lines[j]):
                j += 1
            j = min(j, n - 1)
            out.append(("code", i + 1, j + 1, 0))
            i = j + 1
            continue
        h = HEADING.match(t)
        if h:
            out.append(("heading", i + 1, i + 1, len(h.group(1))))
            i += 1
            continue
        if RULE.match(t):
            out.append(("rule", i + 1, i + 1, 0))
            i += 1
            continue
        if t.lstrip().startswith("|"):
            if i + 1 < n and "|" in lines[i + 1] and TSEP.match(lines[i + 1]):
                out.append(("table-head", i + 1, i + 2, 0))
                i += 2
            else:
                out.append(("row", i + 1, i + 1, 0))
                i += 1
            continue
        if ITEM.match(t):
            j = i + 1
            while j < n:
                if blank(j):
                    k = j
                    while k < n and blank(k):
                        k += 1
                    if k < n and lines[k][:1] in (" ", "\t") and not ITEM.match(lines[k]):
                        j = k
                        continue
                    break
                u = lines[j]
                if ITEM.match(u) or HEADING.match(u) or (u[:1] not in (" ", "\t") and (FENCE.match(u) or u.startswith("|"))):
                    break
                j += 1
            out.append(("item", i + 1, j, 0))
            i = j
            continue
        j = i + 1
        quoted = lambda k: lines[k].lstrip().startswith((">", "<"))
        titled = not quoted(i)  # a line below a quote or a comment is no underline
        while j < n and not blank(j) and not starts(j) and not (titled and UNDERLINE.match(lines[j])):
            titled = titled and not quoted(j)
            j += 1
        if titled and j < n and UNDERLINE.match(lines[j]):
            out.append(("heading", i + 1, j + 1, 1 if "=" in lines[j] else 2))
            j += 1
        else:
            out.append(("para", i + 1, j, 0))
        i = j
    return out


def heading_text(raw: str) -> str:
    """The words of a heading: after the #, or above the underline."""
    lines = raw.split("\n")
    return (HEADING.match(raw).group(2) or "") if len(lines) == 1 else " ".join(x.strip() for x in lines[:-1])


def md_first(s: str) -> str:
    """The first line of a Word paragraph, escaped where it would read as a heading or a table row."""
    s = s.strip()
    return "\\" + s if HEADING.match(s) or s.startswith("|") else s


def word_markdown(blocks: list[tuple]) -> str:
    """The blocks of a Word document as Markdown text, a blank line between blocks."""
    out = []
    for b in blocks:
        if b[0] == "heading":
            out.append("#" * min(b[1], 6) + " " + b[2])
        elif b[0] == "table":
            rows = [[" ".join(c.split()).replace("|", "\\|") for c in r] for r in b[1]]
            n = max(len(r) for r in rows)
            line = lambda r: "| " + " | ".join(r + [""] * (n - len(r))) + " |"
            out.append("\n".join([line(rows[0]), "|" + "---|" * n] + [line(r) for r in rows[1:]]))
        else:
            lines = [x for x in b[-1].split("\n") if x.strip()]
            first = b[1] + " " + lines[0].strip() if b[0] == "item" else md_first(lines[0])
            out.append("\n".join([first] + [x.strip() for x in lines[1:]]))
    return "\n\n".join(out) + "\n" if out else ""


def split_word(lines: list[str]) -> list[tuple[str, int, int, int]]:
    """The blocks of a Word document's text: every run of non-blank lines is one block (word_markdown separates
    blocks by blank lines), except a table, which gives its head and one block per row."""
    out: list[tuple[str, int, int, int]] = []
    n, i = len(lines), 0
    while i < n:
        if not lines[i].strip():
            i += 1
            continue
        j = i
        while j + 1 < n and lines[j + 1].strip():
            j += 1
        first = lines[i]
        h = HEADING.match(first)
        if h and i == j:
            out.append(("heading", i + 1, i + 1, len(h.group(1))))
        elif first.startswith("|"):
            k = i
            if k < j and TSEP.match(lines[k + 1]):
                out.append(("table-head", k + 1, k + 2, 0))
                k += 2
            while k <= j:
                out.append(("row", k + 1, k + 1, 0))
                k += 1
        else:
            out.append(("item" if ITEM.match(first) else "para", i + 1, j + 1, 0))
        i = j + 1
    return out


def blocks_of(lines: list[str], fmt_: str) -> list[tuple[str, int, int, int]]:
    return split_word(lines) if fmt_ == "word" else split_blocks(lines, fmt_ == "markdown")


def plain_text(raw: str) -> str:
    """A block's words without Markdown markers, for titles and keys."""
    t = re.sub(r"<!--.*?-->", " ", raw, flags=re.S)
    t = re.sub(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", "", t, flags=re.M)
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[`*_>#|~]", " ", t)
    return " ".join(t.split())


def code_lang(raw: str) -> str:
    m = re.match(r"^\s*(?:`{3,}|~{3,})\s*([\w+-]*)", raw)
    return m.group(1) if m else ""


def block_slug(kind: str, raw: str) -> str:
    if kind == "code":
        return "code" + ("-" + slug(code_lang(raw)) if code_lang(raw) else "")
    if kind in ("front", "rule"):
        return {"front": "front-matter", "rule": "rule"}[kind]
    s = slug(" ".join(plain_text(raw).split()[:6]), 40)
    return (("table-" if kind == "table-head" else "") + s) if s else kind


def block_title(kind: str, raw: str) -> str:
    if kind == "code":
        lang = code_lang(raw)
        return "Code block" + (f" ({lang})" if lang else "")
    if kind == "front":
        return "Front matter"
    if kind == "rule":
        return "Horizontal rule"
    t = plain_text(raw)
    return (t[:117] + "...") if len(t) > 120 else (t or kind)


class TextBuilder:
    def __init__(self, fid: str, text: str, fmt_: str, keys: Keys):
        self.fid, self.text, self.fmt, self.keys = fid, text, fmt_, keys
        self.lines = text.split("\n")

    def build(self, name: str) -> Entry:
        fid, lines = self.fid, self.lines
        fe = Entry(f"file:{fid}", "file", fid, None, None, -1, 0)
        fe.title, fe.fmt = name, self.fmt
        fe.l1, fe.l2 = 1, len(self.text.rstrip("\n").split("\n"))
        stack: list[tuple[int, Entry]] = [(0, fe)]
        for kind, l1, l2, level in blocks_of(lines, self.fmt):
            raw = "\n".join(lines[l1 - 1:l2])
            if kind == "heading":
                while stack[-1][0] >= level:
                    stack.pop()
                parent = stack[-1][1]
                title = heading_text(raw)
                e = Entry(self.keys.claim(f"{fid}:{slug(title, 40) or 'section'}"), "section", fid, parent, None,
                          l1 - 1, parent.depth + 1)
                e.title = title or "(empty heading)"
                stack.append((level, e))
            else:
                parent = stack[-1][1]
                e = Entry(self.keys.claim(f"{fid}:{block_slug(kind, raw)}"), "entry", fid, parent, None, l1 - 1,
                          parent.depth + 1)
                e.title = block_title(kind, raw)
            e.text, e.t1, e.t2, e.l1, e.l2, e.bkind, e.fmt = raw, l1, l2, l1, l2, kind, self.fmt
            if not parent.groups:
                parent.groups.append(Group(None, parent.line, parent.depth + 0.25))
            parent.groups[0].entries.append(e)

        def extend(e: Entry):
            for c in e.children():
                extend(c)
                e.l2 = max(e.l2, c.l2)
        for c in fe.children():
            extend(c)
        return fe


class Model:
    """The entries of a set of documents: docs maps a file id to (file name, text)."""

    def __init__(self, docs: dict[str, tuple[str, str]], key_fields=None, title_fields=None):
        self.texts, self.names, self.files, self.index = {}, {}, [], {}
        keys = Keys()
        kf, tf = key_fields or NAMEKEYS, title_fields or TITLEKEYS
        for fid, (name, text) in docs.items():
            f = fmt_of(name)
            if f == "yaml":
                try:
                    fe = YamlBuilder(fid, text, keys, kf, tf).build(name)
                except need_yaml().YAMLError as e:
                    raise SystemExit(f"revly: {name}: not valid YAML (one document per file): {e}") from None
            else:
                fe = TextBuilder(fid, text, f, keys).build(name)
            fe.fmt = f
            self.texts[fid], self.names[fid] = text, name
            self.files.append(fe)
            for e in fe.walk():
                self.index[e.key] = e


def word_ratio(a: str, b: str) -> float:
    """How alike two texts are by their words (case and punctuation ignored): 0 to 1."""
    words = lambda t: re.findall(r"\w+", t.lower())
    return difflib.SequenceMatcher(None, words(a), words(b), autojunk=False).ratio()


def align(olds: list[Entry], news: list[Entry]) -> dict[str, str | None]:
    """Match the entries of a text document between two revisions by their text: new key -> old key or None."""
    sig = lambda e: (e.kind, " ".join((e.text or "").split()))
    res: dict[str, str | None] = {e.key: None for e in news}
    sm = difflib.SequenceMatcher(None, [sig(e) for e in olds], [sig(e) for e in news], autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                res[news[j1 + k].key] = olds[i1 + k].key
        elif op == "replace":
            region, last = olds[i1:i2], -1
            for e in news[j1:j2]:
                best, score = None, 0.0
                for idx in range(last + 1, len(region)):
                    o = region[idx]
                    if o.kind != e.kind:
                        continue
                    r = 1.0 if o.key == e.key else word_ratio(o.text or "", e.text or "")
                    if r > score:
                        best, score = idx, r
                if best is not None and score >= 0.5:
                    res[e.key] = region[best].key
                    last = best
    return res


# ---------------------------------------------------------------- rendering
esc = html.escape


def word_diff(old: str, new: str) -> str:
    tok = r"\s+|[\w'-]+|[^\w\s]"
    a, b = re.findall(tok, old), re.findall(tok, new)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(esc("".join(b[j1:j2])))
        else:
            if i2 > i1:
                out.append("<del>" + esc("".join(a[i1:i2])) + "</del>")
            if j2 > j1:
                out.append("<ins>" + esc("".join(b[j1:j2])) + "</ins>")
    return "".join(out)


def plain(v) -> str:
    if v is None:
        return '<span class="nullv">null</span>'
    if isinstance(v, str) and not isinstance(v, Written):
        return f'<div class="txt">{esc(v)}</div>'
    if isinstance(v, (bool, int, float, Written)):
        return f"<code>{esc(fmt(v))}</code>"
    if isinstance(v, list):
        if all(not isinstance(x, (dict, list)) for x in v):
            return '<div class="chips">' + "".join(f'<span class="chip">{esc(fmt(x))}</span>' for x in v) + "</div>" if v else '<span class="nullv">empty list</span>'
        return "<ul>" + "".join(f"<li>{plain(x)}</li>" for x in v) + "</ul>"
    if isinstance(v, dict):
        return dict_html(v, MISSING)
    return esc(str(v))


def dict_html(new, old) -> str:
    keys = list(new.keys()) if isinstance(new, dict) else []
    if isinstance(old, dict):
        keys += [k for k in old if k not in keys]
    n = new if isinstance(new, dict) else {}
    o = old if isinstance(old, dict) else {}
    rows = []
    for k in keys:
        nv, ov = n.get(k, MISSING), o.get(k, MISSING) if isinstance(old, dict) else MISSING
        rows.append(f"<dt>{esc(k)}</dt><dd>{cell(nv, ov, isinstance(old, dict))}</dd>")
    return '<dl class="kv">' + "".join(rows) + "</dl>"


def cell(nv, ov, diffing: bool) -> str:
    if not diffing:
        return plain(nv)
    if nv is MISSING:
        return "<del>" + strip(plain(ov)) + "</del>"
    if ov is MISSING:
        return "<ins>" + strip(plain(nv)) + "</ins>"
    return val(nv, ov)


def strip(h: str) -> str:
    return re.sub(r"</?(div|dl|dt|dd)[^>]*>", " ", h)


def telling(v, others: set[str]) -> str:
    """A single value as text; a text in quotes when the same characters stand for another value on the other side
    (1.10 and "1.10"). others: what unquoted() gives for that side."""
    return f'"{v}"' if type(v) is str and v in others else fmt(v)


def unquoted(values) -> set[str]:
    return {fmt(x) for x in values if type(x) is not str}


def val(new, old=MISSING) -> str:
    if old is MISSING or same(old, new):
        return plain(new)
    if isinstance(new, str) and isinstance(old, str) and not isinstance(new, Written) and not isinstance(old, Written):
        return f'<div class="txt">{word_diff(old, new)}</div>'
    if isinstance(new, dict) and isinstance(old, dict):
        return dict_html(new, old)
    if isinstance(new, list) and isinstance(old, list) and all(not isinstance(x, (dict, list)) for x in new + old):
        chips = []
        before, after, plain_old, plain_new = {identity(x) for x in old}, {identity(x) for x in new}, unquoted(old), unquoted(new)
        for x in old:
            if identity(x) not in after:
                chips.append(f'<span class="chip del">{esc(telling(x, plain_new))}</span>')
        for x in new:
            chips.append(f'<span class="chip{"" if identity(x) in before else " ins"}">{esc(telling(x, plain_old))}</span>')
        return '<div class="chips">' + "".join(chips) + "</div>"
    if not isinstance(new, (dict, list)) and not isinstance(old, (dict, list)) and fmt(new) == fmt(old):
        return f"<del><code>{esc(telling(old, unquoted([new])))}</code></del> <ins><code>{esc(telling(new, unquoted([old])))}</code></ins>"
    return f'<del>{strip(plain(old))}</del> <ins>{strip(plain(new))}</ins>'


def ntext(lines: list[str]) -> str:
    return "\n".join(lines)


def asks_response(x: dict) -> bool:
    """Every comment, attribute note, edit and verdict other than OK needs a response; a plain OK needs none."""
    return bool(x.get("comment") or x.get("attrs")) or x.get("edited") is not None or x.get("verdict") not in (None, "ok")


class Renderer:
    def __init__(self, a, model: Model, base: Model | None, prev_fb, responses, notes):
        """a: the build options (id, title, round; optional links, badges, folder)."""
        self.a, self.m, self.base, self.prev_fb, self.resp, self.notes = a, model, base, prev_fb, responses or {}, notes or {}
        self.links = list(getattr(a, "links", None) or [])
        self.badge_fields = list(getattr(a, "badges", None) or [])
        self.moved = dict(self.resp.get("moved") or {})
        self.prev = {x["key"]: x for x in (prev_fb or {}).get("entries", [])}
        self._sub: dict[str, bool] = {}
        self.stats = {"changed": 0, "new": 0, "removed": 0}

        # Which entry of the previous round each entry was: YAML by key (and `moved`), text by alignment.
        self.new2old: dict[str, str | None] = {}
        if base:
            moved_to = {v: k for k, v in self.moved.items()}
            for fe in model.files:
                bfe = base.index.get(fe.key)
                news = [e for e in fe.walk() if e is not fe]
                if bfe is None:
                    self.new2old.update({e.key: None for e in news})
                    continue
                self.new2old[fe.key] = fe.key
                if fe.fmt == "yaml":
                    for e in news:
                        if e.key in moved_to:
                            self.new2old[e.key] = moved_to[e.key]
                        elif e.key in self.moved:
                            self.new2old[e.key] = None
                        else:
                            self.new2old[e.key] = e.key if e.key in base.index else None
                else:
                    self.new2old.update(align([e for e in bfe.walk() if e is not bfe], news))
                    for old, new in self.moved.items():  # a stated move overrules the match
                        if any(e.key == new for e in news):
                            for k, v in list(self.new2old.items()):
                                if v == old:
                                    self.new2old[k] = None
                            self.new2old[new] = old
        self.old2new = {v: k for k, v in self.new2old.items() if v is not None}

        # Reverse view of one-way links (--links): for each id, the entries that point to it. Page only.
        self.backlinks: dict[str, list[tuple[str, Entry]]] = {}
        for e in model.index.values():
            d = e.attr_dict()
            for k in self.links:
                v = d.get(k)
                for target in (v if isinstance(v, list) else [v] if isinstance(v, str) else []):
                    self.backlinks.setdefault(str(target), []).append((k, e))

        self.removed_in: dict[tuple, list[Entry]] = {}
        self.removed_keys: set[str] = set()
        if base:
            files = {fe.file for fe in model.files}
            for k, b in base.index.items():
                if b.kind == "file" or b.file not in files or k in self.old2new or k in self.moved:
                    continue
                self.removed_keys.add(k)
            for k in self.removed_keys:
                b = base.index[k]
                np = self.old2new.get(b.parent.key) if b.parent else None
                if np in model.index:
                    self.removed_in.setdefault((np, b.label), []).append(b)
                    self.stats["removed"] += 1

        # Feedback on entries the previous page showed as removed: they are in neither revision now. A plain OK accepts
        # the removal and is not shown again; anything else is answered and shown on the entry the response names ("see").
        self.gone: dict[str, dict] = {}
        if base and prev_fb:
            for x in prev_fb.get("entries", []):
                k = x["key"]
                if k not in base.index and k not in self.moved:
                    self.gone[k] = x
        self.gone_on: dict[str, list[str]] = {}
        for k in self.gone:
            see = ((self.resp.get("entries") or {}).get(k) or {}).get("see")
            if see:
                self.gone_on.setdefault(str(see), []).append(k)

    # -- status
    def old_key(self, key: str):
        """The key this entry had in the previous round (None if it is new)."""
        return self.new2old.get(key) if self.base else key

    def base_of(self, e: Entry):
        if not self.base:
            return None
        k = self.old_key(e.key)
        return self.base.index.get(k) if k else None

    def page_key(self, b: Entry) -> str:
        """The page key of a removed entry: its old key, unless an entry of this round has that key."""
        return b.key if b.key not in self.m.index else b.key + "~removed"

    @staticmethod
    def comments_of(e: Entry):
        """The YAML comments of an entry, its attributes and its groups (a change counts as a change of the entry)."""
        return (tuple(e.notes), tuple(e.inl),
                tuple(sorted((a.name, tuple(a.notes), tuple(a.inl)) for a in e.attrs if a.notes or a.inl)),
                tuple((g.label, tuple(g.notes), tuple(g.inl)) for g in e.groups if g.notes or g.inl))

    def status(self, e: Entry):
        if not self.base or e.kind == "file":
            return None
        b = self.base_of(e)
        if b is None:
            return "new"
        alike = same(b.attr_dict(), e.attr_dict()) and self.comments_of(b) == self.comments_of(e) and b.text == e.text
        return "same" if alike else "changed"

    def unreviewed(self, e: Entry) -> bool:
        """Entry existed in the previous round and got no feedback there."""
        return bool(self.base) and e.kind != "file" and self.base_of(e) is not None and self.old_key(e.key) not in self.prev

    def subchanged(self, e: Entry) -> bool:
        if e.key in self._sub:
            return self._sub[e.key]
        r = any(self.status(c) in ("changed", "new") or self.subchanged(c) for c in e.children()) or \
            any(k[0] == e.key for k in self.removed_in)
        self._sub[e.key] = r
        return r

    # -- pieces
    def notes_html(self, h: Holder, cls="efnote", old: Holder | None = None) -> str:
        lines = h.notes + ["(same line) " + x for x in h.inl]
        olines = (old.notes + ["(same line) " + x for x in old.inl]) if old is not None else lines
        if olines != lines:
            body = word_diff(ntext(olines), ntext(lines))
            return f'<div class="{cls} notechg"><b>In the file (comment changed):</b> {body}</div>'
        return f'<div class="{cls}"><b>In the file:</b> {esc(ntext(lines))}</div>' if lines else ""

    def attrs_html(self, e: Entry, b: Entry | None, removed=False) -> str:
        if not e.attrs and not (b and b.attrs):
            return ""
        rows = []
        old = b.attr_dict() if (b is not None and not removed) else None
        old_attrs = {a.name: a for a in b.attrs} if (b is not None and not removed) else {}
        new_names = {a.name for a in e.attrs}
        for a in e.attrs:
            cls = "attr"
            if old is None:
                v = plain(a.value)
            elif a.name not in old:
                cls += " attr-added"
                v = plain(a.value)
            else:
                v = val(a.value, old[a.name])
            rows.append(f'<div class="{cls}" data-attr="{esc(a.name)}">{self.notes_html(a, "efnote afn", old_attrs.get(a.name) if old is not None else None)}<div class="an">{esc(a.name)}</div><div class="av">{v}</div></div>')
        if old is not None:
            for a in b.attrs:
                if a.name not in new_names:
                    rows.append(f'<div class="attr attr-removed" data-attr="{esc(a.name)}"><div class="an">{esc(a.name)}</div><div class="av">{plain(a.value)}</div></div>')
        return '<div class="attrs">' + "".join(rows) + "</div>"

    def text_html(self, e: Entry, b: Entry | None, removed=False) -> str:
        if e.text is None:
            return ""
        changed = b is not None and not removed and b.text is not None and b.text != e.text
        if e.kind == "section" and not changed and len(e.title) <= LONG_TITLE:
            return ""  # the heading is the title
        cls = "txt doc" + (" mono" if e.bkind in MONO_BLOCKS else "")
        return f'<div class="{cls}">{word_diff(b.text, e.text) if changed else esc(e.text)}</div>'

    def prev_html(self, okey, key: str) -> str:
        p = self.prev.get(okey) if okey else None
        resp = self.resp.get("entries") or {}
        r = (resp.get(okey) if okey else None) or (resp.get(key) if key != okey else None)
        extra = "".join(self.fb_block(self.gone[k], resp.get(k), f' on the removed entry "{self.gone[k].get("title", k)[:80]}"')
                        for k in self.gone_on.get(key, []))
        if not p and not r:
            return extra
        if p and not r and not asks_response(p):
            # a plain OK needs no response: one compact line
            rd = int(self.a.round) - 1
            return f'<div class="prev okonly"><div class="ph">Your feedback, round {rd}<span class="vtag ok">OK</span></div></div>' + extra
        return self.fb_block(p, r) + extra

    def fb_block(self, p, r, where: str = "") -> str:
        rd = int(self.a.round) - 1
        out = ['<div class="prev">']
        if p:
            vt = f'<span class="vtag {esc(p["verdict"])}">{esc(p["verdict"].capitalize() if p["verdict"] != "ok" else "OK")}</span>' if p.get("verdict") else ""
            out.append(f'<div class="ph">Your feedback, round {rd}{esc(where)}{vt}</div>')
            if p.get("comment"):
                out.append(f'<blockquote>{esc(p["comment"])}</blockquote>')
            for at in p.get("attrs", []):
                out.append(f'<blockquote><b>On attribute <code>{esc(at["name"])}</code>:</b> {esc(at["note"])}</blockquote>')
            if p.get("edited") is not None:
                out.append(f'<blockquote><b>Your wording:</b>\n{esc(p["edited"]) if p["edited"].strip() else "(text removed)"}</blockquote>')
        else:
            out.append('<div class="ph">Note from the author on this entry</div>')
        if r:
            oc = r.get("outcome", "noted")
            out.append(f'<div class="resp {esc(oc)}"><span class="oc">{esc(OUTCOMES.get(oc, oc))}</span>{esc(str(r.get("text", "")).strip())}</div>')
        elif p:
            out.append('<div class="resp question"><span class="oc">No response</span>The author has not answered this entry.</div>')
        out.append("</div>")
        return "".join(out)

    def badges(self, e: Entry, st, sub) -> str:
        d = e.attr_dict()
        out = []
        for f in self.badge_fields:  # --badges: short YAML fields shown on the entry head
            v = d.get(f)
            if e.kind == "entry" and v is not None and not isinstance(v, (dict, list)) and fmt(v).strip():
                out.append(f'<span class="badge" data-badge="{esc(f)}">{esc(humanize(f))} {esc(fmt(v))}</span>')
        if st in ("changed", "new", "removed"):
            out.append(f'<span class="badge chg-{st}">{st}</span>')
        elif sub:
            out.append('<span class="badge chg-sub">contains changes</span>')
        if st != "removed" and self.unreviewed(e):
            out.append(f'<span class="badge unrev">not reviewed in round {int(self.a.round) - 1}</span>')
        return "".join(out)

    def entry_html(self, e: Entry, removed=False) -> str:
        st = "removed" if removed else self.status(e)
        b = None if removed else self.base_of(e)
        key = self.page_key(e) if removed else e.key
        okey = e.key if removed else self.old_key(e.key)
        sub = (not removed) and st == "same" and self.subchanged(e)
        if st == "same" and not sub and e.kind != "file":
            cls_chg = "chg-same"
        else:
            cls_chg = f"chg-{st}" if st else ""
        d = e.attr_dict()
        eid = d.get("id") if isinstance(d.get("id"), str) else None
        search = " ".join([e.title, key, e.text or ""] + [fmt(a.value) if not isinstance(a.value, (dict, list)) else json.dumps(a.value, ensure_ascii=False) for a in e.attrs]).lower()
        attrs = [
            f'data-entry="{esc(key)}"', f'data-file="{esc(e.file)}"', f'data-title="{esc(e.title[:80])}"', f'data-s="{esc(search)}"',
            f'data-chg="{st or ""}"',
            f'data-prev="{1 if okey in self.prev else 0}"', f'data-l1="{e.l1}"', f'data-l2="{e.l2}"',
            f'data-unrev="{1 if (not removed and self.unreviewed(e)) else 0}"',
        ]
        if e.text is not None and not removed:
            attrs.append(f'data-text="1" data-t1="{e.t1}" data-t2="{e.t2}"')
        cls = " ".join(x for x in ["entry", "file" if e.kind == "file" else "", cls_chg, "sub-changed" if sub else ""] if x)
        title = e.title if len(e.title) <= LONG_TITLE else e.title[:LONG_TITLE - 3] + "..."
        head = f'<div class="ehead"><h3 class="etitle">{esc(title)}</h3>' + (f'<span class="eid mono">{esc(eid)}</span>' if eid and eid != e.title else "") + \
            (f'<span class="eid mono">{esc(e.raw or key)}</span>' if e.kind != "entry" or not eid else "") + self.badges(e, st, sub) + "</div>"
        body = [self.notes_html(e, old=b if (b is not None and not removed) else None)]
        wn = self.notes.get(e.key)
        if wn:
            body.append(f'<div class="wnote"><b>Note from the author:</b> {esc(str(wn).strip())}</div>')
        body.append(self.text_html(e, b, removed))
        body.append(self.attrs_html(e, b, removed))
        if eid and not removed:
            body.append(self.backlinks_html(eid))
        body.append(self.prev_html(okey, key))
        body.append(self.groups_html(e, removed))
        return f'<article class="{cls}" {" ".join(attrs)}>{head}<div class="ebody">{"".join(body)}</div></article>'

    def backlinks_html(self, eid: str) -> str:
        links = self.backlinks.get(eid)
        if not links:
            return ""
        rows = []
        for k, src in links:
            n = sum(1 for _ in src.walk()) - 1
            more = f" and its {n} sub-entr{'ies' if n != 1 else 'y'}" if n else ""
            title = src.title if len(src.title) <= 110 else src.title[:107] + "..."
            rows.append(f'<li><a href="#{esc(quote(src.key, safe=""))}">{esc(title)}</a>{esc(more)} '
                        f'<span class="mono">{esc(humanize(k))}</span></li>')
        return ('<div class="backlinks"><b>Pointed to by</b> (shown by the page, not written in the file):'
                f'<ul>{"".join(rows)}</ul></div>')

    def groups_html(self, e: Entry, removed=False) -> str:
        out, seen = [], set()
        base_e = None if removed else self.base_of(e)
        for g in e.groups:
            seen.add(g.label)
            if not removed:
                kids = [self.entry_html(c) for c in g.entries]
                kids += [self.entry_html(x, True) for x in self.removed_in.get((e.key, g.label), [])]
            else:
                kids = [self.entry_html(c, True) for c in g.entries if c.key not in self.old2new]
            if not kids:
                continue
            bg = next((x for x in base_e.groups if x.label == g.label), None) if base_e is not None else None
            out.append(self.group_html(g, kids, len(kids), old=bg))
        if not removed:
            for (pk, label), lst in self.removed_in.items():
                if pk == e.key and label not in seen:
                    out.append(self.group_html(None, [self.entry_html(x, True) for x in lst], len(lst), label))
        return "".join(out)

    def group_html(self, g, kids, n, label=None, old=None) -> str:
        lab = g.label if g is not None else label
        head = f'<h4>{esc(lab)} ({n})</h4>' if lab else ""
        note = self.notes_html(g, "efnote gnote", old) if g is not None else ""
        return f'<section class="group">{head}{note}{"".join(kids)}</section>'

    # -- page parts
    def side_html(self) -> str:
        out = ["<h2>Files</h2><ul>"]
        for fe in self.m.files:
            out.append(f'<li><a class="file" href="#{esc(quote(fe.key, safe=""))}" data-file="{esc(fe.file)}" data-entry="{esc(fe.key)}"><span class="t">{esc(fe.title)}</span><span class="cnt"></span></a>')
            out.append(self.side_list(fe.children(), 1))
            out.append("</li>")
        out.append("</ul>")
        return "".join(out)

    def side_list(self, entries, depth) -> str:
        items = []
        for c in entries:
            kids = c.children()
            if depth >= 2 and not kids:
                continue
            mark = ""
            st = self.status(c)
            if st in ("changed", "new"):
                mark = f'<span class="chg-mark {st}">{st[0].upper()}</span>'
            sub = self.side_list(kids, depth + 1) if depth < 2 and kids else ""
            enc = esc(c.key)
            items.append(f'<li><a href="#{esc(quote(c.key, safe=""))}" data-entry="{enc}"><span class="dot"></span><span class="t">{esc(c.title[:60])}</span>{mark}</a>{sub}</li>')
        return "<ul>" + "".join(items) + "</ul>" if items else ""

    def intro_html(self) -> str:
        has_text = any(fe.fmt != "yaml" for fe in self.m.files)
        has_yaml = any(fe.fmt == "yaml" for fe in self.m.files)
        edit = ("<li><b>Edit text</b> on a paragraph, list item or heading opens its text for editing: type the wording you want. "
                "The export carries every document you edited in full, so your wording is kept exactly.</li>") if has_text else ""
        words = [n for n in self.m.names.values() if is_word(n)]
        if words:
            edit += (f"<li><b>Word documents</b> ({esc(', '.join(words))}) show their body text: headings, paragraphs, list items and tables, "
                     "as plain text in Markdown form. Headers, footers, footnotes, comments, text boxes and images are not shown; tracked changes "
                     "show as accepted and list levels show flat. <b>Source</b> shows this text, and edited text comes back as Markdown, not as a Word file.</li>")
        if int(self.a.round) <= 1:
            shown = []
            if has_yaml:
                shown.append("every entry of the YAML files with <b>all</b> its attributes, including the comments written in the files")
            if has_text:
                shown.append("every document section by section, one entry per paragraph, list item, table row or code block")
            anote = " The pencil at the end of an attribute row adds a note for that attribute only." if has_yaml else ""
            return ('<details class="intro" open><summary>How this page works</summary><ul>'
                    f"<li>The page shows {' and '.join(shown)}, in file order. "
                    "Use <b>Source</b> on an entry to see its lines exactly as they are in the file.</li>"
                    f"<li>Per entry: a <b>verdict</b> (OK, Change, Delete, Question) and a free-text <b>comment</b>.{anote} "
                    "<b>OK below</b> marks all entries under a container that have no verdict yet.</li>" + edit +
                    "<li><b>General feedback</b> (button bottom right, or key <kbd>g</kbd>) is separate from the entries and open at any time.</li>"
                    "<li>Everything you type is saved automatically in this browser. Nothing is lost when you navigate, filter or reload. "
                    "<b>Save draft file</b> makes a copy you can keep or move to another browser; <b>Submit feedback</b> exports the files the author reads.</li>"
                    "<li>Navigation: the left list, the browser's back and forward buttons, search and filters at the top, <kbd>j</kbd>/<kbd>k</kbd> next or previous entry, "
                    "<kbd>n</kbd> next entry without feedback, <kbd>c</kbd> comment, <kbd>o</kbd> OK" + (", <kbd>e</kbd> edit text" if has_text else "") + ".</li>"
                    "</ul></details>")
        s = self.stats
        rd = int(self.a.round) - 1
        n_changed = sum(1 for e in self.m.index.values() if self.status(e) == "changed")
        n_new = sum(1 for e in self.m.index.values() if self.status(e) == "new")
        n_resp = len(self.resp.get("entries") or {})
        n_unrev = sum(1 for e in self.m.index.values() if self.unreviewed(e))
        n_gone_ok = sum(1 for x in self.gone.values() if not asks_response(x))
        return (f'<details class="intro" open><summary>Round {esc(str(self.a.round))}: what changed since round {rd}</summary><ul>'
                f"<li><b>{n_changed}</b> entries changed, <b>{n_new}</b> are new, <b>{s['removed']}</b> were removed. Changed values show the removed words struck through and the new ones highlighted. "
                "Entries that did not change are dimmed; use the filter <b>Changed in this round</b> to see only the others. A changed comment in a YAML file counts as a change and is shown the same way.</li>"
                f"<li><b>{n_unrev}</b> entries had no feedback in round {rd}; they carry the badge <b>not reviewed in round {rd}</b> and have their own filter.</li>"
                f"<li>Under every entry you gave feedback on you find it again with the author's response (<b>{n_resp}</b> responses). Entries changed without feedback of yours carry a response with the reason.</li>"
                + (f"<li>Entries shown as removed in round {rd}: <b>{n_gone_ok}</b> got a plain OK, so the removal is accepted and they are not shown again; "
                   f"your feedback on <b>{len(self.gone) - n_gone_ok}</b> of them is shown, with the response, on the entry their content went to.</li>" if self.gone else "") +
                "<li>Give feedback exactly as in round 1. OK now means: accepted as it is.</li>" + edit +
                "<li>Keys: <kbd>j</kbd>/<kbd>k</kbd> next or previous, <kbd>n</kbd> next entry still to review, <kbd>c</kbd> comment, <kbd>o</kbd> OK, <kbd>g</kbd> general feedback"
                + (", <kbd>e</kbd> edit text" if has_text else "") + ".</li></ul></details>")

    def top_html(self) -> str:
        r2 = int(self.a.round) > 1
        rd = int(self.a.round) - 1
        extra = ('<button type="button" class="chipbtn" data-mode="changed" aria-pressed="false">Changed in this round</button>'
                 '<button type="button" class="chipbtn" data-mode="prev" aria-pressed="false">My earlier feedback</button>'
                 f'<button type="button" class="chipbtn" data-mode="unrev" aria-pressed="false">Not reviewed in round {rd}</button>') if r2 else ""
        if any(e.text is not None for e in self.m.index.values()):
            extra = '<button type="button" class="chipbtn" data-mode="edited" aria-pressed="false">Edited</button>' + extra
        return (f'<header id="top"><h1>{esc(self.a.title)}<span class="round">round {esc(str(self.a.round))}</span></h1>'
                f'<span class="brand" title="Revly {esc(__version__)}">Revly · review easily</span>'
                '<div id="progress"><div class="bar"><i></i></div><div class="txt"></div></div>'
                '<div class="tb"><button type="button" class="btn" id="nextbtn">Next to review</button>'
                '<button type="button" class="btn" id="savedraft">Save draft file</button>'
                '<label class="btn">Load draft file<input type="file" id="loaddraft" accept=".json,application/json" hidden></label>'
                '<button type="button" class="btn primary" id="submitbtn">Submit feedback</button></div>'
                '<div id="filters"><button type="button" class="chipbtn" data-mode="all" aria-pressed="true">All</button>'
                '<button type="button" class="chipbtn" data-mode="todo" aria-pressed="false">Not reviewed yet</button>'
                '<button type="button" class="chipbtn" data-mode="commented" aria-pressed="false">With comment</button>'
                '<button type="button" class="chipbtn" data-mode="change" aria-pressed="false">Change</button>'
                '<button type="button" class="chipbtn" data-mode="delete" aria-pressed="false">Delete</button>'
                '<button type="button" class="chipbtn" data-mode="question" aria-pressed="false">Question</button>'
                '<button type="button" class="chipbtn" data-mode="ok" aria-pressed="false">OK</button>'
                f'{extra}<input id="q" type="search" placeholder="Search entries" aria-label="Search entries">'
                '<button type="button" class="btn" id="expandall">Expand all</button><button type="button" class="btn" id="collapseall">Collapse all</button></div>'
                '<div id="status"></div><div id="olddraft" hidden></div></header>')

    def gen_html(self) -> str:
        hist = ""
        pg = (self.prev_fb or {}).get("general") or []
        if pg:
            rg = self.resp.get("general") or {}
            items = []
            for g in pg:
                r = rg.get(g["id"])
                resp = f'<div class="resp {esc(r.get("outcome", "noted"))}"><span class="oc">{esc(OUTCOMES.get(r.get("outcome", "noted"), r.get("outcome", "")))}</span>{esc(str(r.get("text", "")).strip())}</div>' if r else '<div class="resp question"><span class="oc">No response</span></div>'
                items.append(f'<div class="prev"><div class="ph">Your note, round {int(self.a.round) - 1}</div><blockquote>{esc(g["text"])}</blockquote>{resp}</div>')
            hist = '<div class="hist"><h3>Earlier general feedback and responses</h3>' + "".join(items) + "</div>"
        return ('<aside id="gen" aria-label="General feedback"><header><h2>General feedback</h2><button type="button" class="btn add">+ Add note</button><button type="button" class="btn close">Close</button></header>'
                '<div class="gbody"><p class="lbl" style="font-size:.82rem;color:var(--muted)">Notes here are not tied to an entry. Add as many as you like, any time; they are saved with everything else.</p>'
                f'<div class="glist"></div>{hist}</div></aside><button type="button" class="btn primary" id="genbtn">General feedback</button>')

    def submit_html(self) -> str:
        where = getattr(self.a, "folder", None) or "the folder of this page"
        return ('<dialog id="submit"><h2>Submit feedback</h2><div class="sum"></div>'
                f'<p>This creates the files the author reads. Save both (<code>.json</code> and <code>.md</code>) in <code>{esc(where)}</code> and tell the author. '
                "You can keep editing and submit again; the newest files replace the older ones.</p>"
                '<label><input type="checkbox" id="withmd" checked> also create a readable Markdown copy</label>'
                '<div class="row"><button type="button" class="btn primary dl">Download files</button>'
                '<span id="fsapi"><button type="button" class="btn fs">Write into a folder ...</button></span>'
                '<button type="button" class="btn cancel">Cancel</button></div></dialog>')

    def page(self, source_sha: str) -> str:
        css = (ASSETS / "app.css").read_text("utf-8")
        js = (ASSETS / "app.js").read_text("utf-8")
        panes = [f'<section class="filepane" data-file="{esc(fe.file)}">{self.entry_html(fe)}</section>' for fe in self.m.files]
        meta = {"id": self.a.id, "title": self.a.title, "round": int(self.a.round), "source_sha": source_sha,
                "built": dt.datetime.now().isoformat(timespec="seconds"), "files": dict(self.m.names),
                "edit_names": {f: n + ".md" for f, n in self.m.names.items() if is_word(n)},
                "generator": f"revly {__version__}"}
        dump = lambda o: json.dumps(o, ensure_ascii=False).replace("<", "\\u003c")
        return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f"<title>{esc(self.a.title)} - round {esc(str(self.a.round))}</title><style>{css}</style></head><body>"
                f'{self.top_html()}<div id="layout"><nav id="side" aria-label="Entries">{self.side_html()}</nav>'
                f'<main id="main">{self.intro_html()}{"".join(panes)}</main></div>{self.gen_html()}{self.submit_html()}'
                f'<script type="application/json" id="meta">{dump(meta)}</script><script type="application/json" id="raw">{dump(self.m.texts)}</script>'
                f"<script>{js}</script></body></html>")


# ---------------------------------------------------------------- commands
def git(cwd: Path, *args: str) -> subprocess.CompletedProcess | None:
    """Run git in a folder; None when git is not installed."""
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True)
    except FileNotFoundError:
        return None


def folder_name(folder: Path) -> str:
    """How the page calls its folder: its path in the git repository, else its name."""
    r = git(folder, "rev-parse", "--show-prefix")
    prefix = r.stdout.decode("utf-8", errors="replace").strip().rstrip("/") if r is not None and r.returncode == 0 else ""
    return prefix or folder.name or str(folder)


def git_show(rev: str, path: Path) -> bytes | None:
    """The file's bytes as they were in a revision, or None if it did not exist there."""
    if rev.startswith("-"):
        raise SystemExit(f"revly: {rev} is not a git revision")
    p = path.resolve()
    r = git(p.parent, "rev-parse", "--show-prefix")
    if r is None:
        raise SystemExit("revly: git was not found. Install it, or keep a copy of the earlier documents and use --base-dir")
    if r.returncode:
        raise SystemExit(f"revly: {path} is not in a git repository (use --base-dir)")
    spec = f"{rev}:./{p.name}"  # relative to the file's folder
    if git(p.parent, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}").returncode:
        raise SystemExit(f"revly: git revision {rev} not found")
    if git(p.parent, "cat-file", "-e", spec).returncode:
        return None
    r = git(p.parent, "cat-file", "blob", spec)
    if r.returncode != 0:
        raise SystemExit(f"revly: git cat-file {spec} failed: {r.stderr.decode('utf-8', errors='replace').strip()}")
    return r.stdout


def doc_text(name: str, data: bytes) -> str:
    """A source file's text: a Word document as Markdown, any other file as UTF-8 text."""
    suffix = Path(name).suffix.lower()
    if suffix == ".doc":
        raise SystemExit(f"revly: {name} is an old Word document (Word 97-2003), which Revly cannot read. Open it in Word and "
                         f"save it as a Word Document (.docx), or convert it with LibreOffice: soffice --headless --convert-to docx \"{name}\"")
    if is_word(name):
        try:
            return word_markdown(docx_blocks(data))
        except WordError as e:
            raise SystemExit(f"revly: {name}: {e}") from None
    try:
        return data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError:
        raise SystemExit(f"revly: {name} is not UTF-8 text. Revly reads YAML, Markdown and text files in UTF-8, "
                         "and Word documents (.docx)") from None


def read_text(p: Path) -> str:
    return doc_text(p.name, p.read_bytes())


def read_utf8(p) -> str:
    try:
        return Path(p).read_text("utf-8-sig")
    except UnicodeDecodeError:
        raise SystemExit(f"revly: {p} is not UTF-8 text; save it in UTF-8") from None


def read_json(p):
    try:
        return json.loads(read_utf8(p))
    except json.JSONDecodeError as e:
        raise SystemExit(f"revly: {p}: not valid JSON: {e}") from None


def read_data(p: str):
    """A responses or notes file: JSON, or YAML (needs PyYAML)."""
    if Path(p).suffix.lower() == ".json":
        return read_json(p) or {}
    try:
        return load_yaml(read_utf8(p)) or {}
    except need_yaml().YAMLError as e:
        raise SystemExit(f"revly: {p}: not valid YAML: {e}") from None


def keyed(d, what: str) -> dict:
    """A mapping with its keys as text: an id such as 1 is the same key in every file."""
    if not isinstance(d or {}, dict):
        raise SystemExit(f"revly: {what} must be a mapping ({{key: ...}})")
    return {fmt(norm(k)): v for k, v in (d or {}).items()}


def read_responses(p: str) -> dict:
    d = keyed(read_data(p), f"{p}: the responses")
    for k in d:
        if k not in ("entries", "general", "moved"):
            print(f"WARNING: {p}: unknown section {k} (entries, general and moved are read)", file=sys.stderr)
    out = {"moved": {k: fmt(norm(v)) for k, v in keyed(d.get("moved"), f"{p}: moved").items()}}
    for section in ("entries", "general"):
        out[section] = keyed(d.get(section), f"{p}: {section}")
        for k, x in out[section].items():
            if not isinstance(x, dict):
                raise SystemExit(f"revly: {p}: the response for {k} must be {{outcome: ..., text: ...}}")
            if x.get("outcome", "noted") not in OUTCOMES:
                raise SystemExit(f"revly: {p}: the response for {k} has the outcome {x['outcome']}; use one of: {', '.join(OUTCOMES)}")
    return out


def sha_of(texts: dict[str, str]) -> str:
    return hashlib.sha256("\n".join(f"{k}\0{texts[k]}" for k in sorted(texts)).encode("utf-8")).hexdigest()


def file_ids(paths: list[Path]) -> list[str]:
    """A file id per source file: its stem, or <folder>-<stem> when two files share a stem."""
    stems = [p.stem for p in paths]
    out = []
    for p in paths:
        fid = p.stem if stems.count(p.stem) == 1 else f"{p.parent.name}-{p.stem}"
        k, i = fid, 2
        while k in out:
            k = f"{fid}-{i}"
            i += 1
        out.append(k)
    return out


def draft_entries(d: dict) -> list[dict]:
    """The entries of a saved draft (format review-draft/1) in the form of the exported feedback."""
    out = []
    for key, e in ((d.get("state") or {}).get("entries") or {}).items():
        attrs = [{"name": n, "note": str(v).strip(), "value": ""} for n, v in (e.get("attrs") or {}).items() if str(v or "").strip()]
        comment = str(e.get("comment") or "").strip()
        x = {"key": key, "file": key.split(":", 1)[1] if key.startswith("file:") else "", "title": key, "path": [],
             "verdict": e.get("verdict"), "comment": comment, "attrs": attrs}
        if isinstance(e.get("edit"), str):
            x["edited"] = e["edit"]
        if asks_response(x) or x["verdict"]:
            out.append(x)
    return out


def load_feedback(paths: list[str]) -> dict:
    """Merge the feedback files of a round. The first file is the submitted feedback; a later file adds only entries
    the earlier ones lack. A saved draft file (review-draft/1) counts too: it recovers feedback an export left out."""
    merged = None
    for p in paths:
        d = read_json(p)
        kind = str(d.get("format") or "") if isinstance(d, dict) else ""
        try:
            if kind == "review-draft/1":
                d = {"review": d.get("review"), "source_sha": d.get("source_sha"), "round": d.get("round"), "general": [],
                     "entries": draft_entries(d)}
            elif kind.startswith("review-feedback/"):
                d["entries"], d["general"] = list(d.get("entries") or []), list(d.get("general") or [])
                for x in d["entries"]:  # the export names the entry "entry"; the page code reads "key"
                    if "key" not in x:
                        x["key"] = x.pop("entry")
                    x["key"] = str(x["key"])
                    x["attrs"] = [{**y, "name": y["name"], "note": y["note"]} for y in x.get("attrs") or []]
                for g in d["general"]:
                    g["id"], g["text"] = str(g["id"]), str(g["text"])
            else:
                raise SystemExit(f"revly: {p} is not a feedback file or a draft file of a review page")
        except (AttributeError, KeyError, TypeError, ValueError):
            raise SystemExit(f"revly: {p}: the feedback in this file is damaged; export it again from the page") from None
        if merged is None:
            merged = d
            continue
        if d.get("source_sha") and merged.get("source_sha") and d["source_sha"] != merged["source_sha"]:
            print(f"WARNING: {p} was given on another revision than the first feedback file.", file=sys.stderr)
        have = {x["key"] for x in merged.get("entries", [])}
        added = [x for x in d.get("entries", []) if x["key"] not in have]
        merged.setdefault("entries", []).extend(added)
        gids = {g["id"] for g in merged.get("general", [])}
        merged.setdefault("general", []).extend(g for g in d.get("general", []) if g["id"] not in gids)
        if added:
            print(f"{p}: {len(added)} entries added to the feedback: {', '.join(x['key'] for x in added)}")
    return merged or {}


def source_files(args: list[str]) -> list[Path]:
    """The documents named on the command line. Windows shells leave *.md to the program."""
    out = []
    for x in args:
        p = Path(x)
        if re.search(r"[*?[]", x) and not p.exists():
            found = [Path(f) for f in sorted(glob.glob(x)) if Path(f).is_file()]
            if not found:
                raise SystemExit(f"revly: no file matches {x}")
            out += found
        elif p.is_dir():
            raise SystemExit(f"revly: {x} is a folder; name its files, for example {(p / '*.md').as_posix()}")
        else:
            out.append(p)
    return out


def cmd_build(a) -> int:
    files = source_files(a.source)
    out = Path(a.out)
    for x in [*files, *(Path(f) for f in [*(a.feedback or []), a.responses, a.notes] if f)]:
        if x.resolve() == out.resolve():
            raise SystemExit(f"revly: --out {a.out} would overwrite {x}; give the page a name of its own")
    if a.base_dir and not Path(a.base_dir).is_dir():
        raise SystemExit(f"revly: --base-dir {a.base_dir} is not a folder")
    fids = file_ids(files)
    docs = {fid: (p.name, read_text(p)) for fid, p in zip(fids, files)}
    fields = {"key_fields": a.key_fields or None, "title_fields": a.title_fields or None}
    model = Model(docs, **fields)
    base = prev_fb = responses = notes = None
    if a.base_ref or a.base_dir:
        bdocs = {}
        names = [p.name for p in files]
        if len(set(names)) < len(names):  # documents of the same name: the base folder keeps their folders
            common = Path(os.path.commonpath([str(p.resolve().parent) for p in files]))
            rel = {p: p.resolve().relative_to(common) for p in files}
        else:
            rel = {p: Path(p.name) for p in files}
        for fid, p in zip(fids, files):
            if a.base_ref:
                data = git_show(a.base_ref, p)
                t = doc_text(p.name, data) if data is not None else None
            else:
                bp = Path(a.base_dir) / rel[p]
                t = read_text(bp) if bp.is_file() else None
            if t is not None:
                bdocs[fid] = (p.name, t)
            else:
                print(f"WARNING: {p.name} is not in {a.base_ref or a.base_dir}; all of it shows as new", file=sys.stderr)
        base = Model(bdocs, **fields)
    if a.feedback:
        prev_fb = load_feedback(a.feedback)
        if base and prev_fb.get("source_sha") and prev_fb["source_sha"] != sha_of(base.texts):
            print("WARNING: the base revision differs from the revision the feedback was given on.", file=sys.stderr)
        if prev_fb.get("review") not in (None, "", a.id):
            print(f"WARNING: the feedback belongs to the review {prev_fb['review']}, not to {a.id}.", file=sys.stderr)
        if prev_fb.get("round") not in (None, a.round - 1):
            print(f"WARNING: the feedback is from round {prev_fb['round']}, not from round {a.round - 1}.", file=sys.stderr)
    if a.responses:
        responses = read_responses(a.responses)
    if a.notes:
        notes = keyed(read_data(a.notes), f"{a.notes}: the notes")
    out.parent.mkdir(parents=True, exist_ok=True)
    a.folder = folder_name(out.parent.resolve())
    r = Renderer(a, model, base, prev_fb, responses, notes)
    out.write_text(r.page(sha_of(model.texts)), encoding="utf-8", newline="\n")
    n = sum(1 for e in model.index.values() if e.kind != "file")
    print(f"{out}: {len(files)} files, {n} entries, {out.stat().st_size // 1024} KB")
    problems = 0
    for k in notes or {}:
        if k not in model.index:
            print(f"PROBLEM: note for unknown entry {k}")
            problems += 1
    if prev_fb is not None:
        rkeys = set((responses or {}).get("entries") or {})
        known = set(base.index) if base else set(model.index)
        for x in prev_fb.get("entries", []):
            if x["key"] not in known and x["key"] not in r.moved and x["key"] not in r.gone:
                print(f"PROBLEM: feedback for unknown entry {x['key']}")
                problems += 1
            if asks_response(x) and x["key"] not in rkeys:
                print(f"PROBLEM: no response for entry {x['key']} ({str(x.get('title', ''))[:50]})")
                problems += 1
        for g in prev_fb.get("general", []):
            if g["id"] not in ((responses or {}).get("general") or {}):
                print(f"PROBLEM: no response for general note {g['id']}")
                problems += 1
        for k in r.moved:
            if k in model.index and k not in r.old2new.values() and r.new2old.get(k) is None and fmt_of(model.names.get(model.index[k].file, "")) == "yaml":
                print(f"PROBLEM: moved key {k} is used again by a new entry; give the new entry another key")
                problems += 1
        for k in rkeys:
            if k not in known and k not in r.moved and k not in r.gone:
                print(f"PROBLEM: response for unknown entry {k}")
                problems += 1
        for k, x in r.gone.items():
            see = (((responses or {}).get("entries") or {}).get(k) or {}).get("see")
            if asks_response(x) and (not see or str(see) not in model.index):
                print(f"PROBLEM: feedback on the removed entry {k} needs a response with 'see: <key of an entry of this page>'")
                problems += 1

        # every change carries a reason: a response on the entry (by its old or new key) or on a container above it
        def answered(e: Entry) -> bool:
            p = e
            while p is not None:
                if p.key in rkeys or (r.old_key(p.key) or "") in rkeys:
                    return True
                p = p.parent
            return False
        for k, e in model.index.items():
            if e.kind != "file" and r.status(e) in ("changed", "new") and not answered(e):
                print(f"NOTE: changed or new entry without a response (add a reason): {k}")
        for k in r.removed_keys:
            if k not in rkeys:
                print(f"NOTE: removed entry without a response (add a reason): {k}")
    return 1 if problems and a.strict else 0


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts: list[str] = []
        self.keys: list[str] = []
        self.stack: list[bool] = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        skip = tag in ("script", "style", "del") or "del" in (d.get("class") or "").split()
        if tag not in ("br", "meta", "input", "link", "img", "hr"):
            self.stack.append(skip)
            if skip:
                self.skip += 1
        if tag == "article" and d.get("data-entry"):
            self.keys.append(d["data-entry"])
        if tag in ("div", "p", "li", "dd", "dt", "h3", "h4", "article", "section"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("br", "meta", "input", "link", "img", "hr"):
            return
        if self.stack and self.stack.pop():
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def collect_keys(node, out: set):
    """The keys of a YAML document as they are written (the page shows them so)."""
    if isinstance(node, yaml.MappingNode):
        for k, x in node.value:
            if isinstance(k, yaml.ScalarNode):
                out.add(str(k.value))
            collect_keys(x, out)
    elif isinstance(node, yaml.SequenceNode):
        for x in node.value:
            collect_keys(x, out)


def collect(v, out: set):
    """The values of a YAML document, as the page shows them."""
    if isinstance(v, dict):
        for x in v.values():
            collect(x, out)
    elif isinstance(v, list):
        for x in v:
            collect(x, out)
    else:
        out.add(fmt(norm(v)))


def cmd_verify(a) -> int:
    page = read_utf8(a.page)
    p = Text()
    p.feed(page)
    text = " ".join("".join(p.parts).split())
    problems = 0
    files = source_files(a.source)
    for fid, path in zip(file_ids(files), files):
        t = read_text(path)
        if fmt_of(path.name) == "yaml":
            leaves: set[str] = set()
            try:
                node = need_yaml().compose(t)
                if node is not None:  # an empty file has no value
                    collect(load_yaml(t), leaves)
                    collect_keys(node, leaves)
            except need_yaml().YAMLError as e:
                raise SystemExit(f"revly: {path}: not valid YAML: {e}") from None
            for s in sorted(leaves):
                n = " ".join(s.split())
                if n and n not in text:
                    print(f"MISSING value in {fid}: {s[:120]!r}")
                    problems += 1
            for i, ln in enumerate(t.split("\n")):
                c = None
                if ln.lstrip().startswith("#"):
                    c = ln.strip().lstrip("#").strip()
                else:
                    m = re.search(r"\s#\s(.*)$", ln)
                    if m and not re.search(r"""["'][^"']*\s#\s""", ln):
                        c = m.group(1).strip()
                if c and " ".join(c.split()) not in text:
                    print(f"MISSING comment in {fid}:{i + 1}: {c[:100]!r}")
                    problems += 1
            continue
        lines = t.split("\n")
        for kind, l1, l2, _ in blocks_of(lines, fmt_of(path.name)):
            s = "\n".join(lines[l1 - 1:l2])
            s = heading_text(s) if kind == "heading" else s
            n = " ".join(s.split())
            if n and n not in text:
                print(f"MISSING text in {fid}:{l1}: {s[:100]!r}")
                problems += 1
    dup = {k for k in p.keys if p.keys.count(k) > 1}
    if dup:
        print("DUPLICATE keys:", sorted(dup)[:10])
        problems += 1
    print(f"verify: {len(p.keys)} entries in the page, {problems} problems")
    return 1 if problems else 0


def cmd_edited(a) -> int:
    fb = read_json(a.feedback)
    docs = (fb.get("documents") or []) if isinstance(fb, dict) else None
    if not isinstance(docs, list) or not all(isinstance(d, dict) and isinstance(d.get("name"), str) and isinstance(d.get("text"), str) for d in docs):
        raise SystemExit(f"revly: {a.feedback} is not a feedback file of a review page")
    if not docs:
        print("no edited documents in this feedback")
        return 0
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    names = [Path(d["name"]).name for d in docs]
    for d in docs:
        name = Path(d["name"]).name
        if names.count(name) > 1:  # two documents of the same name (from two folders): name them by their file ids
            name = Path(str(d.get("file") or "document")).name + "".join(Path(name).suffixes)
        p = out / name
        if p.suffix.lower() in (".docx", ".doc"):  # edited text is Markdown: never write it into a Word file name
            p = p.with_name(p.name + ".md")
        p.write_text(d["text"], encoding="utf-8", newline="\n")
        print(f"{p}: {d.get('edits', '?')} edited entries of {d['name']}")
    return 0


FENCE_LINE = re.compile(r"^(~{8,})[ \t]*$")


def parse_feedback_md(text: str, sha: str, name: str) -> dict:
    """The feedback .md export as the .json export ("written" and "near" of general notes are not in the .md)."""
    lines = text.replace("\r\n", "\n").split("\n")
    m = re.search(r"Submitted: (\S+) \| source: (\w*)", text)
    submitted, sha12 = (m.group(1), m.group(2)) if m else ("", "")
    if sha12 and not sha.startswith(sha12):
        raise SystemExit(f"revly: the sha {sha} does not start with {sha12}, the source of this feedback")
    tm = re.match(r"# (.*?): feedback, round (\d+)", text)
    verdicts = {"OK": "ok", "Change": "change", "Delete": "delete", "Question": "question"}
    general, entries, documents = [], [], []
    section, cur, note = None, None, None
    i = 0

    def fenced(i):
        """Read the fenced block that starts at or after line i: (text, index after it)."""
        while i < len(lines) and not FENCE_LINE.match(lines[i]):
            i += 1
        if i >= len(lines):
            return "", i
        f, j = lines[i].strip(), i + 1
        while j < len(lines) and lines[j].strip() != f:
            j += 1
        return "\n".join(lines[i + 1:j]), j + 1

    while i < len(lines):
        ln = lines[i]
        if ln.startswith("## "):
            section, cur, note = ln[3:].strip(), None, None
            i += 1
            continue
        if section == "General feedback":
            gm = re.match(r"^\d+\. \[(\w+)\] (.*)$", ln)
            if gm:
                note = {"id": gm.group(1), "text": gm.group(2)}
                general.append(note)
            elif note is not None and ln.startswith("   "):
                note["text"] += "\n" + ln[3:]
            elif note is not None and not ln.strip():
                note["text"] += "\n"
        elif section == "Entries":
            hm = re.match(r"^### (.*?)(?:  \[(\w+)\])?$", ln)
            km = re.match(r"^(?:Entry|Key): `([^`]+)` \| (.*)$", ln)
            am = re.match(r"^- Attribute `([^`]+)`: (.*)$", ln)
            if hm:
                cur = {"entry": None, "file": "", "title": hm.group(1), "path": [], "verdict": verdicts.get(hm.group(2) or ""),
                       "comment": "", "attrs": []}
                entries.append(cur)
            elif cur is not None and km and cur["entry"] is None:
                cur["entry"], cur["path"] = km.group(1), km.group(2).split(" > ")
            elif cur is not None and am:
                cur["attrs"].append({"name": am.group(1), "note": am.group(2)})
            elif cur is not None and ln.startswith("  Current value:"):
                pass
            elif cur is not None and ln.strip() == "Edited text:":
                cur["edited"], i = fenced(i + 1)
                continue
            elif cur is not None and cur["entry"] is not None:  # comments are quoted ("> "); older exports are not
                cur["comment"] += (ln[2:] if ln.startswith("> ") else "" if ln == ">" else ln) + "\n"
        elif section == "Edited documents":
            dm = re.match(r"^### (.*?)(?: \(`([^`]+)`\))?$", ln)
            if dm:
                body, i = fenced(i + 1)
                documents.append({"file": dm.group(2) or Path(dm.group(1)).stem, "name": dm.group(1), "text": body})
                continue
        i += 1
    for x in entries:
        x["comment"] = x["comment"].strip()
        x["file"] = x["path"][0] if x["path"] else ""
    for g in general:
        g["text"] = g["text"].strip()
    counts = {"entries_with_feedback": len(entries), "general_notes": len(general)}
    for v in ("ok", "change", "delete", "question"):
        counts[v] = sum(1 for e in entries if e["verdict"] == v)
    doc = {"format": "review-feedback/2", "review": re.sub(r"-feedback-round-\d+$", "", name),
           "title": tm.group(1) if tm else "", "round": int(tm.group(2)) if tm else 0, "submitted": submitted,
           "source_sha": sha, "counts": counts, "general": general, "entries": entries, "converted_from": name}
    if documents:
        doc["documents"] = documents
    return doc


def cmd_from_md(a) -> int:
    src = Path(a.feedback_md)
    text = read_utf8(src)
    if not re.search(r"^Submitted: \S+ \| source: ", text, re.M):
        raise SystemExit(f"revly: {src} is not a feedback file of a review page (no line 'Submitted: ...')")
    doc = parse_feedback_md(text, a.sha, src.stem)
    out = Path(a.out) if a.out else src.with_suffix(".json")
    if out.exists():
        raise SystemExit(f"revly: {out} exists already; an export holds more than its Markdown copy. Use --out to write a new file")
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{out}: {doc['counts']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    from . import skill
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="revly", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"revly {__version__}")
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("build", help="build the review page of a round")
    b.add_argument("--id", required=True, help="review id: names the feedback files and the browser storage")
    b.add_argument("--title", required=True)
    b.add_argument("--round", type=int, default=1)
    b.add_argument("--source", nargs="+", required=True, help="the documents to review (.yaml, .yml, .md, .docx, other text)")
    b.add_argument("--out", required=True, help="the page: <dir>/<id>-round-<n>.html")
    b.add_argument("--base-ref", help="git revision holding the documents the previous round showed")
    b.add_argument("--base-dir", help="folder holding those documents (instead of --base-ref)")
    b.add_argument("--feedback", nargs="+", help="the submitted feedback of the previous round; further files "
                   "(another export or a saved draft) add the entries the first one lacks")
    b.add_argument("--responses", help="the author's responses to that feedback (YAML or JSON)")
    b.add_argument("--notes", help="the author's notes per entry (YAML or JSON)")
    b.add_argument("--links", nargs="*", default=[], help="YAML fields that point to the id of another entry; the page "
                   "lists the reverse links under each target")
    b.add_argument("--badges", nargs="*", default=[], help="YAML fields with short values shown as badges on the "
                   "head of an entry (e.g. status priority)")
    b.add_argument("--key-fields", nargs="*", default=[], help="YAML fields that name an item without an id, in order "
                   f"(default: {' '.join(NAMEKEYS)}, then the item's first short value)")
    b.add_argument("--title-fields", nargs="*", default=[], help="YAML fields that give an entry its title, in order "
                   f"(default: {' '.join(TITLEKEYS)}, then the first attribute that reads as text)")
    b.add_argument("--strict", action="store_true", help="exit 1 when feedback has no response")
    v = sp.add_parser("verify", help="check that a page holds every value, comment and text block of the sources")
    v.add_argument("page")
    v.add_argument("--source", nargs="+", required=True)
    e = sp.add_parser("edited", help="write the documents with the reviewer's edited text")
    e.add_argument("feedback")
    e.add_argument("--out-dir", required=True)
    f = sp.add_parser("from-md", help="rebuild the .json feedback from the .md export")
    f.add_argument("feedback_md")
    f.add_argument("--sha", required=True, help="the full source sha of the round (in the page's meta data)")
    f.add_argument("--out")
    skill.add_parser(sp)
    a = ap.parse_args(argv)
    if a.cmd == "build" and a.round < 1:
        ap.error("--round counts from 1")
    if a.cmd == "build" and a.round > 1 and not (a.base_ref or a.base_dir):
        ap.error("round 2 and later need --base-ref or --base-dir")
    run = {"build": cmd_build, "verify": cmd_verify, "edited": cmd_edited, "from-md": cmd_from_md, "skill": skill.run}[a.cmd]
    try:
        return run(a)
    except OSError as e:  # a missing file, a folder given as a file, no permission: one line, no traceback
        raise SystemExit(f"revly: {e.filename or ''}: {e.strerror or e}".replace(": : ", ": ")) from None


if __name__ == "__main__":
    sys.exit(main())
