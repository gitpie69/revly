"""Tests of Word documents (.docx): reading the body, the Markdown text, rounds and errors."""
import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from revly.core import Model, doc_text, main, split_word
from revly.word import WordError, docx_blocks

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
HAVE_GIT = shutil.which("git") is not None

STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{W}">
  <w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
  <w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/></w:style>
  <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/></w:style>
  <w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/></w:style>
  <w:style w:type="paragraph" w:styleId="MyHeading"><w:name w:val="My heading"/><w:basedOn w:val="Heading2"/></w:style>
  <w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/>
    <w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr></w:style>
</w:styles>"""

NUMBERING = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering xmlns:w="{W}">
  <w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/></w:lvl></w:abstractNum>
  <w:abstractNum w:abstractNumId="1">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/></w:lvl>
    <w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="lowerLetter"/></w:lvl>
  </w:abstractNum>
  <w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
  <w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>
  <w:num w:numId="3"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="5"/></w:lvlOverride></w:num>
</w:numbering>"""


def r(text: str) -> str:
    return f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>'


def p(*runs: str, style: str | None = None, num: tuple[str, str] | None = None, outline: str | None = None) -> str:
    ppr = ""
    if style or num or outline:
        ppr = "<w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "") + \
              (f'<w:numPr><w:ilvl w:val="{num[1]}"/><w:numId w:val="{num[0]}"/></w:numPr>' if num else "") + \
              (f'<w:outlineLvl w:val="{outline}"/>' if outline else "") + "</w:pPr>"
    return f"<w:p>{ppr}{''.join(r(x) if not x.startswith('<') else x for x in runs)}</w:p>"


def table(*rows: list[str]) -> str:
    return "<w:tbl>" + "".join("<w:tr>" + "".join(f"<w:tc>{c}</w:tc>" for c in row) + "</w:tr>" for row in rows) + "</w:tbl>"


def docx(*body: str, styles: bool = True, numbering: bool = True) -> bytes:
    """A minimal Word document with the given body XML."""
    rels = ('<Relationship Id="rS" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>' if styles else "") + \
           ('<Relationship Id="rN" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>' if numbering else "")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                   "</Relationships>")
        z.writestr("word/_rels/document.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + rels + "</Relationships>")
        z.writestr("word/document.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   f'<w:document xmlns:w="{W}" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
                   f"<w:body>{''.join(body)}<w:sectPr/></w:body></w:document>")
        if styles:
            z.writestr("word/styles.xml", STYLES)
        if numbering:
            z.writestr("word/numbering.xml", NUMBERING)
    return buf.getvalue()


def md(*body: str) -> str:
    return doc_text("d.docx", docx(*body))


class Reading(unittest.TestCase):
    def test_headings_by_style_outline_level_and_based_on(self):
        text = md(p("The title", style="Title"), p("Intro", style="Heading1"), p("Part", style="Heading2"),
                  p("Custom", style="MyHeading"), p("Outlined", outline="2"), p("Body."))
        self.assertEqual(text, "# The title\n\n# Intro\n\n## Part\n\n## Custom\n\n### Outlined\n\nBody.\n")

    def test_runs_breaks_links_and_tracked_changes(self):
        text = md(p("One ", '<w:hyperlink r:id="x" xmlns:r="r"><w:r><w:t>link</w:t></w:r></w:hyperlink>',
                    '<w:ins><w:r><w:t> kept</w:t></w:r></w:ins>', '<w:del><w:r><w:delText> gone</w:delText></w:r></w:del>',
                    '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText> PAGE </w:instrText></w:r>'
                    '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>7</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>',
                    '<w:r><w:tab/><w:t>tab</w:t><w:br/><w:t>line two</w:t></w:r>',
                    '<w:r><w:drawing><w:t>not shown</w:t></w:drawing></w:r>'))
        self.assertEqual(text, "One link kept7\ttab\nline two\n")

    def test_empty_paragraphs_and_page_breaks_are_left_out(self):
        text = md(p("A."), p(), p('<w:r><w:br w:type="page"/></w:r>'), p("B."))
        self.assertEqual(text, "A.\n\nB.\n")

    def test_lists(self):
        text = md(p("dot", num=("1", "0")), p("by style", style="ListBullet"), p("one", num=("2", "0")),
                  p("sub", num=("2", "1")), p("sub again", num=("2", "1")), p("two", num=("2", "0")),
                  p("sub restarts", num=("2", "1")), p("five", num=("3", "0")), p("no list", num=("0", "0")))
        self.assertEqual(text, "- dot\n\n- by style\n\n1. one\n\n1. sub\n\n2. sub again\n\n2. two\n\n1. sub restarts\n\n"
                               "5. five\n\nno list\n")
        blocks = split_word(text.split("\n"))
        self.assertEqual([b[0] for b in blocks], ["item"] * 8 + ["para"])

    def test_tables(self):
        text = md(table([p("Name"), p("Note")], [p("a|b"), p("first") + p("second")],
                        [p("nested"), table([p("x"), p("y")])], [p("short")]))
        self.assertEqual(text, "| Name | Note |\n|---|---|\n| a\\|b | first / second |\n| nested | x / y |\n| short |  |\n")
        blocks = split_word(text.split("\n"))
        self.assertEqual([b[0] for b in blocks], ["table-head", "row", "row", "row"])

    def test_every_paragraph_is_one_block_without_escapes_for_typed_numbers(self):
        text = md(p("# not a heading"), p("1. Introduction"), p("- typed dash"), p("---"), p("| not a table"), p("```"),
                  p('<w:r><w:t>first line</w:t><w:br/><w:t>1. second line</w:t></w:r>'))
        blocks = split_word(text.split("\n"))
        self.assertEqual([b[0] for b in blocks], ["para", "item", "item", "para", "para", "para", "para"])
        self.assertIn("\\# not a heading", text)
        self.assertIn("\\| not a table", text)
        self.assertIn("\n1. Introduction\n", text)  # typed numbering stays as it is
        self.assertIn("first line\n1. second line", text)

    def test_nested_tables_give_each_cell_once(self):
        text = md(table([p("a"), table([p("b"), table([p("deep")])])]))
        self.assertEqual(text.count("deep"), 1)

    def test_damaged_and_deeply_nested_documents_give_a_message(self):
        data = bytearray(docx(p("x" * 2000)))
        k = data.find(b"word/document.xml") + len("word/document.xml") + 40  # inside the compressed part
        data[k:k + 40] = b"\xff" * 40
        with self.assertRaises(SystemExit) as c:
            doc_text("x.docx", bytes(data))
        self.assertIn("x.docx:", str(c.exception))
        deep = "<w:sdt><w:sdtContent>" * 3000 + p("x") + "</w:sdtContent></w:sdt>" * 3000
        with self.assertRaises(SystemExit) as c:
            doc_text("d.docx", docx(deep))
        self.assertIn("nested too deeply", str(c.exception))

    def test_content_controls_and_no_styles_or_numbering(self):
        text = doc_text("d.docx", docx('<w:sdt><w:sdtContent>' + p("inside") + "</w:sdtContent></w:sdt>",
                                       p("plain", style="Heading1"), styles=False, numbering=False))
        self.assertEqual(text, "inside\n\nplain\n")

    def test_the_model_reads_sections_and_entries(self):
        m = Model({"d": ("d.docx", md(p("Intro", style="Heading1"), p("Text."), p("item", num=("1", "0"))))})
        sec = m.index["d:intro"]
        self.assertEqual(sec.kind, "section")
        self.assertEqual([e.text for e in sec.children()], ["Text.", "- item"])


class Errors(unittest.TestCase):
    def test_old_doc_files_are_refused_with_the_way_out(self):
        with self.assertRaises(SystemExit) as c:
            doc_text("old.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 64)
        self.assertIn("save it as a Word Document (.docx)", str(c.exception))
        self.assertIn("soffice --headless --convert-to docx", str(c.exception))

    def test_protected_or_renamed_doc_and_broken_files(self):
        with self.assertRaises(WordError) as c:
            docx_blocks(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 64)
        self.assertIn("password-protected", str(c.exception))
        with self.assertRaises(SystemExit) as c:
            doc_text("x.docx", b"not a zip")
        self.assertIn("x.docx: not a valid .docx file", str(c.exception))

    def test_binary_files_that_are_not_word_documents(self):
        with self.assertRaises(SystemExit) as c:
            doc_text("x.pdf", b"%PDF-1.7\n\xff\xfe\x00")
        self.assertIn("is not UTF-8 text", str(c.exception))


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

    def test_build_and_verify_a_word_document(self):
        doc = self.tmp / "letter.docx"
        doc.write_bytes(docx(p("Letter", style="Title"), p("Dear reader,"), p("point", num=("1", "0"))))
        page = self.tmp / "l-round-1.html"
        code, out = run("build", "--id", "l", "--title", "L", "--source", doc, "--out", page)
        self.assertEqual(code, 0, out)
        html = page.read_text("utf-8")
        self.assertIn("Word documents</b> (letter.docx)", html)
        self.assertIn('"edit_names": {"letter": "letter.docx.md"}', html)
        code, out = run("verify", page, "--source", doc)
        self.assertEqual(code, 0, out)

    def test_edited_never_writes_a_word_file(self):
        fb = self.tmp / "fb.json"
        fb.write_text(json.dumps({"documents": [{"file": "l", "name": "letter.docx", "text": "New.\n", "edits": 1}]}),
                      encoding="utf-8")
        self.assertEqual(run("edited", fb, "--out-dir", self.tmp)[0], 0)
        self.assertEqual((self.tmp / "letter.docx.md").read_text("utf-8"), "New.\n")
        self.assertFalse((self.tmp / "letter.docx").exists())

    def test_a_doc_file_stops_the_build(self):
        doc = self.tmp / "old.doc"
        doc.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 64)
        code, _ = run("build", "--id", "o", "--title", "O", "--source", doc, "--out", self.tmp / "o.html")
        self.assertEqual(code, 1)
        self.assertFalse((self.tmp / "o.html").exists())

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_round_two_from_git(self):
        repo = self.tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        doc = repo / "notes.docx"
        doc.write_bytes(docx(p("Notes", style="Heading1"), p("First."), p("Second.")))
        git(repo, "add", ".")
        rev = git(repo, "commit", "-q", "-m", "round 1")
        doc.write_bytes(docx(p("Notes", style="Heading1"), p("First."), p("Inserted."), p("Second, changed.")))
        page = repo / "r" / "n-round-2.html"
        code, out = run("build", "--id", "n", "--title", "N", "--round", "2", "--source", doc, "--out", page,
                        "--base-ref", rev)
        self.assertEqual(code, 0, out)
        html = page.read_text("utf-8")
        self.assertIn('data-entry="notes:inserted"', html)
        self.assertIn('data-chg="new"', html)
        self.assertIn('data-chg="changed"', html)


if __name__ == "__main__":
    unittest.main()
