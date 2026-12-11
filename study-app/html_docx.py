"""A filled-in worksheet (the HTML the file viewer saves) as a Word file, built with python-docx.
Used where macOS's textutil isn't there (Windows). Keeps paragraphs (empty ones too: they are answer space),
headings, lists, tables, bold/italic/underline, coloured text (typed answers are blue), line breaks and pictures."""
import base64
import io
import re
from html.parser import HTMLParser

from docx import Document
from docx.shared import Inches, RGBColor

VOID = {"br", "img", "hr", "meta", "input", "col", "wbr"}
PARA = {"p", "div", "blockquote", "pre", "li", "h1", "h2", "h3", "h4", "h5", "h6"}
COLOR = re.compile(r"(?:^|;)\s*color:\s*(?:rgb\(\s*(\d+),\s*(\d+),\s*(\d+)\s*\)|#([0-9a-f]{6}))", re.I)


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.kids, self.parent = tag, dict(attrs), [], parent


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.cur = Node("root", [], None)

    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs, self.cur)
        self.cur.kids.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.kids.append(Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.kids.append(data)


class Writer:
    """Adds paragraphs to a document or a table cell; a paragraph is started only when something goes into it."""
    def __init__(self, box, first=None):
        self.box, self.p, self.style, self.first = box, None, None, first

    def para(self):
        if self.p is None:
            if self.first is not None:            # a new table cell already has one empty paragraph
                self.p, self.first = self.first, None
                if self.style:
                    self.p.style = self.style
            else:
                self.p = self.box.add_paragraph(style=self.style)
        return self.p

    def end(self):
        self.p = None


def _color(node):
    m = COLOR.search(node.attrs.get("style") or "")
    if m:
        return RGBColor(*map(int, m.groups()[:3])) if m.group(1) else RGBColor.from_string(m.group(4).upper())
    c = node.attrs.get("color") or ""
    return RGBColor.from_string(c[1:].upper()) if node.tag == "font" and re.fullmatch(r"#[0-9a-fA-F]{6}", c) else None


def _style(node, doc):
    if node.tag[0] == "h" and node.tag[1:].isdigit():
        name = f"Heading {node.tag[1]}"
    elif node.tag == "li":
        name = "List Number" if node.parent is not None and node.parent.tag == "ol" else "List Bullet"
    else:
        return None
    return name if name in [s.name for s in doc.styles] else None


def _picture(w, node):
    m = re.match(r"data:image/[\w.+-]+;base64,(.+)", node.attrs.get("src") or "", re.S)
    if not m:
        return
    try:
        pic = w.para().add_run().add_picture(io.BytesIO(base64.b64decode(m.group(1))))
    except Exception:              # a format Word can't take (e.g. SVG): leave it out
        return
    if pic.width > Inches(6):
        pic.height, pic.width = int(pic.height * Inches(6) / pic.width), Inches(6)


def _table(doc, box, node):
    rows = []

    def find(n):
        for k in n.kids:
            if isinstance(k, Node):
                if k.tag == "tr":
                    rows.append([c for c in k.kids if isinstance(c, Node) and c.tag in ("td", "th")])
                elif k.tag != "table":
                    find(k)
    find(node)
    rows = [r for r in rows if r]
    if not rows:
        return
    t = box.add_table(rows=len(rows), cols=max(map(len, rows)))
    if "Table Grid" in [s.name for s in doc.styles]:
        t.style = "Table Grid"
    for r, cells in zip(t.rows, rows):
        for cell, n in zip(r.cells, cells):
            w = Writer(cell, first=cell.paragraphs[0])
            _walk(doc, w, n, {"bold": n.tag == "th"})


def _walk(doc, w, node, fmt):
    for k in node.kids:
        if isinstance(k, str):
            text = re.sub(r"\s+", " ", k)
            if text.strip() or (w.p is not None and text):
                run = w.para().add_run(text)
                run.bold, run.italic, run.underline = fmt.get("bold"), fmt.get("italic"), fmt.get("underline")
                run.font.strike = fmt.get("strike")
                run.font.superscript, run.font.subscript = fmt.get("sup"), fmt.get("sub")
                if fmt.get("color"):
                    run.font.color.rgb = fmt["color"]
            continue
        tag = k.tag
        if tag in ("script", "style", "head", "title"):
            continue
        if tag == "br":
            w.para().add_run().add_break()
        elif tag == "img":
            _picture(w, k)
        elif tag == "table":
            w.end()
            _table(doc, w.box, k)
        elif tag in PARA:
            w.end()
            before, w.style = w.style, _style(k, doc) or (w.style if tag != "li" else None)
            _walk(doc, w, k, fmt)
            if tag == "p":
                w.para()                       # an empty paragraph is answer space: keep it
            w.end()
            w.style = before
        else:
            f = dict(fmt)
            if tag in ("b", "strong", "th"):
                f["bold"] = True
            elif tag in ("i", "em"):
                f["italic"] = True
            elif tag in ("u", "a", "ins"):
                f["underline"] = True
            elif tag in ("s", "strike", "del"):
                f["strike"] = True
            elif tag in ("sup", "sub"):
                f[tag] = True
            f["color"] = _color(k) or f.get("color")
            _walk(doc, w, k, f)


def convert(html):
    """The .docx file's bytes for this HTML."""
    tree = Tree()
    tree.feed(html or "")
    tree.close()
    doc = Document()
    _walk(doc, Writer(doc), tree.root, {})
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
