"""Small resume files for the Resume check tests (2026-12-01)."""
from __future__ import annotations

import base64
from pathlib import Path

import docx
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
CONTACT = "Jo Rivera | Boston, MA | jo@example.com | 617-555-0100"
BODY = ["JO RIVERA", CONTACT, "EXPERIENCE", "Data Analyst | Acme\tJan 2020 - Mar 2024",
        "- Built weekly reports for 12 teams", "EDUCATION", "BA Economics | State University\t2015 - 2019"]


def make_docx(tmp: Path, body=None, header: str = "", table: bool = False, columns: int = 1, image: bool = False,
              textbox: str = "", name: str = "Rivera Resume - Base.docx") -> Path:
    d = docx.Document()
    for line in (BODY if body is None else body):
        d.add_paragraph(line)
    if header:
        d.sections[0].header.paragraphs[0].text = header
    if table:
        t = d.add_table(rows=2, cols=2)
        for i, c in enumerate(("Python, SQL", "Stakeholder reporting", "Looker", "Data modelling")):
            t.cell(i // 2, i % 2).text = c
    if columns > 1:
        cols = d.sections[0]._sectPr.find(qn("w:cols"))
        if cols is None:
            cols = parse_xml(f"<w:cols {nsdecls('w')}/>")
            d.sections[0]._sectPr.append(cols)
        cols.set(qn("w:num"), str(columns))
    if image:
        png = tmp / "dot.png"
        png.write_bytes(PNG)
        d.paragraphs[0].insert_paragraph_before().add_run().add_picture(str(png), width=Inches(0.5))
    if textbox:
        p = d.add_paragraph()
        p._p.append(parse_xml(
            f'<w:r {nsdecls("w")} xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
            f'<w:pict><w:txbxContent><w:p><w:r><w:t>{textbox}</w:t></w:r></w:p></w:txbxContent></w:pict></w:r>'))
    out = tmp / name
    d.save(str(out))
    return out


def make_blank_pdf(tmp: Path, name: str = "Rivera Resume.pdf") -> Path:
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(612, 792)
    out = tmp / name
    with open(out, "wb") as f:
        w.write(f)
    return out
