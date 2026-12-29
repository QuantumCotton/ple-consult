#!/usr/bin/env python3
"""DOCX writer (gold / generated documents) and reader (grader) for specification sections.

Reader uses only the standard library (zipfile + ElementTree) so any valid WordprocessingML package a solver writes —
python-docx, LibreOffice, Google Docs export or hand-built OOXML — is read the same way: one string per <w:p>, text of
all <w:t> runs (plus tabs/breaks as spaces), including paragraphs inside tables, text boxes excluded. Automatic list
numbering (numPr) is not rendered by Word into text; the reader records it as (numId, ilvl) so the grader can
treat numbered paragraphs as list items even when the solver relied on automatic numbering.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_XML = 30 * 1024 * 1024


def read_docx(path) -> list[dict]:
    """[{text, style, num:(numId, ilvl)|None, bold}] in document order; raises ValueError on a non-DOCX."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        if "word/document.xml" not in names:
            raise ValueError("no word/document.xml")
        info = z.getinfo("word/document.xml")
        if info.file_size > MAX_XML:
            raise ValueError("document.xml too large")
        root = ET.fromstring(z.read("word/document.xml"))
    body = root.find(f"{W}body")
    if body is None:
        raise ValueError("no body")
    out = []
    for p in body.iter(f"{W}p"):
        parts = []
        for node in p.iter():
            if node.tag == f"{W}t" and node.text:
                parts.append(node.text)
            elif node.tag in (f"{W}tab", f"{W}br", f"{W}cr"):
                parts.append(" ")
        text = re.sub(r"\s+", " ", "".join(parts)).strip()
        ppr = p.find(f"{W}pPr")
        style = num = None
        bold = False
        if ppr is not None:
            ps = ppr.find(f"{W}pStyle")
            style = ps.get(f"{W}val") if ps is not None else None
            npr = ppr.find(f"{W}numPr")
            if npr is not None:
                nid = npr.find(f"{W}numId")
                ilvl = npr.find(f"{W}ilvl")
                num = (nid.get(f"{W}val") if nid is not None else "0", int(ilvl.get(f"{W}val")) if ilvl is not None else 0)
        b = p.find(f".//{W}rPr/{W}b")
        bold = b is not None
        if text:
            out.append({"text": text, "style": style, "num": num, "bold": bold})
    return out


def write_docx(paras, path, header_lines=()):
    """paras: [(kind, level, text)] from ufgs_sec.render/number, or plain strings."""
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, Inches

    d = docx.Document()
    st = d.styles["Normal"]
    st.font.name = "Courier New"
    st.font.size = Pt(10)
    for sec in d.sections:
        sec.left_margin = sec.right_margin = Inches(1)
        for h in header_lines:
            sec.header.paragraphs[0].text = h
    for item in paras:
        if isinstance(item, str):
            kind, level, text = "txt", 0, item
        else:
            kind, level, text = item
        p = d.add_paragraph()
        r = p.add_run(text)
        fmt = p.paragraph_format
        fmt.space_after = Pt(6)
        if kind in ("scn", "stl", "dte"):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r.bold = kind != "dte"
        elif kind == "part":
            r.bold = True
            fmt.space_before = Pt(12)
        elif kind.startswith("h"):
            r.bold = True
            fmt.left_indent = Inches(0.25 * max(0, int(kind[1:]) - 1))
        elif kind == "li":
            fmt.left_indent = Inches(0.25 * (level + 1))
        elif kind == "ref":
            fmt.left_indent = Inches(0.5)
        elif kind == "end":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r.bold = True
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    d.save(str(path))


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        for x in read_docx(p)[:40]:
            print(x)
