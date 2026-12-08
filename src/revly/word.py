"""Word documents (.docx): the blocks of the body, read with the standard library only.

A .docx file is a zip archive of XML parts. Revly reads the main document part with its styles and numbering and
returns the body as blocks: headings, paragraphs, list items and tables. Left out: headers, footers, footnotes,
endnotes, comments, text boxes and images. Tracked changes show as accepted (inserted text is kept, deleted text
is not). Inline formatting (bold, italic, links) shows as plain text, and list levels show flat.
"""
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from io import BytesIO

OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # the container of .doc files and of password-protected .docx files
MAX_PART = 64 * 1024 * 1024  # the most bytes one XML part may unpack to
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
HEADING_STYLE = re.compile(r"^heading ([1-9])$")
SKIP = {"del", "delText", "delInstrText", "moveFrom", "instrText", "fldData", "pPr", "rPr", "sectPr",
        "footnoteReference", "endnoteReference", "commentReference", "annotationRef", "drawing", "pict", "object",
        "AlternateContent"}


class WordError(Exception):
    """A file Revly cannot read as a Word document; the message says why and what to do."""


def local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


class Docx:
    def __init__(self, data: bytes):
        if data.startswith(OLE):
            raise WordError("this is not a .docx file inside: it is either an old Word document (.doc) or a "
                            "password-protected one. Open it in Word and save it as a Word Document (.docx) without a password")
        try:
            self.zip = zipfile.ZipFile(BytesIO(data))
        except zipfile.BadZipFile:
            raise WordError("not a valid .docx file (it is not a zip archive)") from None
        main = self.target("", "officeDocument") or "word/document.xml"
        root = self.xml(main)
        if root is None:
            raise WordError("not a valid .docx file (no main document part)")
        self.w = root.tag[:root.tag.index("}") + 1] if root.tag.startswith("{") else ""
        self.styles = self.read_styles(self.xml(self.target(main, "styles") or "word/styles.xml"))
        self.numbering = self.read_numbering(self.xml(self.target(main, "numbering") or "word/numbering.xml"))
        self.body = root.find(self.w + "body")
        self.counters: dict[tuple[str, int], int] = {}

    # ------------------------------------------------------------ package
    def xml(self, name: str):
        try:
            info = self.zip.getinfo(name)
        except KeyError:
            return None
        if info.file_size > MAX_PART:
            raise WordError(f"the part {name} is larger than {MAX_PART // (1024 * 1024)} MB")
        try:
            data = self.zip.read(info)
        except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError) as e:
            raise WordError(f"the part {name} cannot be unpacked ({e})") from None
        try:
            return ET.fromstring(data)
        except ET.ParseError as e:
            raise WordError(f"the part {name} is not valid XML ({e})") from None

    def target(self, part: str, kind: str) -> str | None:
        """The part a relationship of the given type points to, from the package root ("") or from a part."""
        folder, base = posixpath.split(part)
        rels = self.xml(posixpath.join(folder, "_rels", base + ".rels"))
        if rels is None:
            return None
        for r in rels.iter(REL):
            if r.get("Type", "").rsplit("/", 1)[-1] == kind and r.get("TargetMode") != "External":
                t = r.get("Target", "")
                return t.lstrip("/") if t.startswith("/") else posixpath.normpath(posixpath.join(folder, t))
        return None

    def val(self, el, path: str):
        """The w:val attribute of the element at path (w: names separated by /), or None."""
        x = el.find("/".join(self.w + p for p in path.split("/"))) if el is not None else None
        return x.get(self.w + "val") if x is not None else None

    def read_styles(self, root) -> dict:
        out = {}
        if root is None:
            return out
        for s in root.iter(self.w + "style"):
            if s.get(self.w + "type") not in (None, "paragraph"):
                continue
            ppr = s.find(self.w + "pPr")
            out[s.get(self.w + "styleId")] = {
                "name": (self.val(s, "name") or "").strip().lower(), "based": self.val(s, "basedOn"),
                "outline": self.val(ppr, "outlineLvl"), "num": self.val(ppr, "numPr/numId"),
                "ilvl": self.val(ppr, "numPr/ilvl")}
        return out

    def read_numbering(self, root) -> dict:
        """numId -> {ilvl: (format, start)}."""
        if root is None:
            return {}
        abstract = {}
        for a in root.iter(self.w + "abstractNum"):
            levels = {}
            for lvl in a.iter(self.w + "lvl"):
                levels[int(lvl.get(self.w + "ilvl", "0"))] = (self.val(lvl, "numFmt") or "decimal",
                                                               int(self.val(lvl, "start") or 1))
            abstract[a.get(self.w + "abstractNumId")] = levels
        out = {}
        for n in root.iter(self.w + "num"):
            levels = dict(abstract.get(self.val(n, "abstractNumId"), {}))
            for o in n.iter(self.w + "lvlOverride"):
                i, start = int(o.get(self.w + "ilvl", "0")), self.val(o, "startOverride")
                if start is not None and i in levels:
                    levels[i] = (levels[i][0], int(start))
            out[n.get(self.w + "numId")] = levels
        return out

    def style_chain(self, sid):
        seen = set()
        while sid and sid in self.styles and sid not in seen:
            seen.add(sid)
            yield self.styles[sid]
            sid = self.styles[sid]["based"]

    # ------------------------------------------------------------ text
    def text(self, el) -> str:
        """The visible text under an element, tracked deletions, field codes and drawings left out."""
        out: list[str] = []

        def walk(x):
            name = local(x.tag)
            if name in SKIP:
                return
            if name == "t":
                out.append(x.text or "")
            elif name in ("tab", "ptab") and x.tag.startswith(self.w):
                out.append("\t")
            elif name == "br":
                if x.get(self.w + "type") in (None, "textWrapping"):
                    out.append("\n")
            elif name == "cr":
                out.append("\n")
            elif name == "noBreakHyphen":
                out.append("-")
            for c in x:
                walk(c)

        for c in el:
            walk(c)
        return "".join(out)

    def heading_level(self, ppr, sid) -> int:
        lvl = self.val(ppr, "outlineLvl")
        if lvl is None:
            for s in self.style_chain(sid):
                m = HEADING_STYLE.match(s["name"])
                if m:
                    return int(m.group(1))
                if s["name"] == "title":
                    return 1
                if s["outline"] is not None:
                    lvl = s["outline"]
                    break
        return int(lvl) + 1 if lvl is not None and lvl.isdigit() and int(lvl) < 9 else 0

    def list_marker(self, ppr, sid) -> str | None:
        num, ilvl = self.val(ppr, "numPr/numId"), self.val(ppr, "numPr/ilvl")
        if num is None:
            for s in self.style_chain(sid):
                if s["num"] is not None:
                    num, ilvl = s["num"], ilvl or s["ilvl"]
                    break
        if num is None or num == "0":
            return None
        level = int(ilvl or 0)
        fmt, start = self.numbering.get(num, {}).get(level, ("bullet", 1))
        if fmt == "none":
            return None
        for k in [k for k in self.counters if k[0] == num and k[1] > level]:
            del self.counters[k]  # a deeper level starts again after an item of this level
        if fmt == "bullet":
            return "-"
        n = self.counters.get((num, level), start - 1) + 1
        self.counters[(num, level)] = n
        return f"{n}."

    def paragraph(self, p):
        ppr = p.find(self.w + "pPr")
        sid = self.val(ppr, "pStyle")
        text = self.text(p)
        if not text.strip():
            return None
        level = self.heading_level(ppr, sid)
        if level:
            return ("heading", level, " ".join(text.split()))
        marker = self.list_marker(ppr, sid)
        if marker:
            return ("item", marker, text)
        return ("para", text)

    def cell_text(self, tc) -> str:
        parts = []
        for c in tc:
            if c.tag == self.w + "p":
                t = " ".join(self.text(c).split())
                if t:
                    parts.append(t)
            elif c.tag == self.w + "tbl":
                parts.extend(" ".join(self.cell_text(tc).split()) for tr in c.findall(self.w + "tr")
                             for tc in tr.findall(self.w + "tc"))
            elif local(c.tag) in ("sdt", "customXml"):
                inner = c.find(self.w + "sdtContent") if local(c.tag) == "sdt" else c
                if inner is not None:
                    parts.append(self.cell_text(inner))
        return " / ".join(p for p in parts if p)

    def table(self, tbl):
        rows = []
        for tr in tbl.findall(self.w + "tr"):
            cells = []
            for tc in tr:
                if tc.tag == self.w + "tc":
                    cells.append(self.cell_text(tc))
                elif local(tc.tag) == "sdt":
                    cells.extend(self.cell_text(x) for x in tc.iter(self.w + "tc"))
            if any(c.strip() for c in cells):
                rows.append(cells)
        return ("table", rows) if rows else None

    def blocks(self) -> list[tuple]:
        out: list[tuple] = []

        def walk(parent):
            for c in parent:
                name = local(c.tag)
                if c.tag == self.w + "p":
                    b = self.paragraph(c)
                elif c.tag == self.w + "tbl":
                    b = self.table(c)
                elif name == "sdt":
                    inner = c.find(self.w + "sdtContent")
                    if inner is not None:
                        walk(inner)
                    continue
                elif name == "customXml":
                    walk(c)
                    continue
                else:
                    continue
                if b:
                    out.append(b)

        if self.body is not None:
            walk(self.body)
        return out


def docx_blocks(data: bytes) -> list[tuple]:
    """The body of a .docx file as blocks: ("heading", level, text), ("para", text), ("item", marker, text) with
    marker "-" or "<n>.", and ("table", rows) with rows a list of lists of cell texts."""
    try:
        return Docx(data).blocks()
    except RecursionError:
        raise WordError("the document is nested too deeply to read") from None
