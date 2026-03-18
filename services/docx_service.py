"""
services/docx_service.py
Builds a formatted Word (.docx) Fiche Process document from GPT-4o extracted data.
"""

import os
from typing import List, Dict, Any
from docx import Document
from docx.shared import Pt, Cm, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


# ── Brand colours ─────────────────────────────────────────────────────────────
RED        = RGBColor(0xE4, 0x03, 0x2E)   # Devoteam red
DARK_GREY  = RGBColor(0x40, 0x40, 0x40)
LIGHT_GREY = RGBColor(0xF2, 0xF2, 0xF2)
WHITE      = RGBColor(0xFF, 0xFF, 0xFF)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _set_cell_bg(cell, hex_color: str):
    """Set a table cell's background colour via direct XML manipulation."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def _set_cell_border(cell, **kwargs):
    """Add borders to a table cell."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        tag = OxmlElement(f"w:{edge}")
        tag.set(qn("w:val"),   kwargs.get("val",   "single"))
        tag.set(qn("w:sz"),    kwargs.get("sz",    "4"))
        tag.set(qn("w:space"), "0")
        tag.set(qn("w:color"), kwargs.get("color", "DDDDDD"))
        tcBorders.append(tag)
    tcPr.append(tcBorders)


def _bold_run(para, text: str, size_pt: int = 11, color: RGBColor = DARK_GREY):
    run = para.add_run(text)
    run.bold = True
    run.font.size = Pt(size_pt)
    run.font.color.rgb = color
    return run


def _normal_run(para, text: str, size_pt: int = 10, color: RGBColor = DARK_GREY):
    run = para.add_run(text)
    run.bold = False
    run.font.size = Pt(size_pt)
    run.font.color.rgb = color
    return run


def _add_section_heading(doc: Document, text: str):
    """Red left-bordered section heading."""
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(14)
    para.paragraph_format.space_after  = Pt(4)

    # Left border via pPr / pBdr
    pPr = para._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"),   "single")
    left.set(qn("w:sz"),    "18")
    left.set(qn("w:space"), "4")
    left.set(qn("w:color"), "E4032E")
    pBdr.append(left)
    pPr.append(pBdr)

    _bold_run(para, text.upper(), size_pt=11, color=RED)
    return para


# ── Main builder ───────────────────────────────────────────────────────────────

def build_fiche_process(results: List[Dict[str, Any]], output_path: str) -> str:
    """
    Build a Word document from a list of GPT-4o result dicts.

    Each item in `results` has:
      - "data": dict with keys process_name, objet, operations,
                documents_list, controles_internes
      - "image_path": str path to the slide PNG

    Returns the output_path on success.
    """
    doc = Document()

    # ── Page margins ──────────────────────────────────────────────────
    for section in doc.sections:
        section.top_margin    = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin   = Cm(2.5)
        section.right_margin  = Cm(2.5)

    # ── Default paragraph style ───────────────────────────────────────
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)
    style.font.color.rgb = DARK_GREY

    # ══════════════════════════════════════════════════════════════════
    # Iterate over each selected slide result
    # ══════════════════════════════════════════════════════════════════
    for idx, result in enumerate(results):
        data       = result.get("data", {})
        image_path = result.get("image_path", "")

        process_name       = data.get("process_name", f"Processus {idx + 1}")
        objet              = data.get("objet", "")
        operations         = data.get("operations", [])
        documents_list     = data.get("documents_list", [])
        controles_internes = data.get("controles_internes", [])

        # ── Page break between slides (not before first) ───────────────
        if idx > 0:
            doc.add_page_break()

        # ── Title block ────────────────────────────────────────────────
        title_para = doc.add_paragraph()
        title_para.paragraph_format.space_after = Pt(2)
        title_run = title_para.add_run(process_name.upper())
        title_run.bold = True
        title_run.font.size = Pt(16)
        title_run.font.color.rgb = RED

        sub_para = doc.add_paragraph("Fiche de Description de Processus")
        sub_para.paragraph_format.space_after = Pt(10)
        sub_run = sub_para.runs[0]
        sub_run.font.size = Pt(11)
        sub_run.font.color.rgb = DARK_GREY
        sub_run.italic = True

        # ── Divider line ───────────────────────────────────────────────
        div = doc.add_paragraph()
        div.paragraph_format.space_before = Pt(0)
        div.paragraph_format.space_after  = Pt(8)
        pPr = div._p.get_or_add_pPr()
        pBdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"),   "single")
        bottom.set(qn("w:sz"),    "6")
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), "E4032E")
        pBdr.append(bottom)
        pPr.append(pBdr)

        # ── 1. Objet ───────────────────────────────────────────────────
        _add_section_heading(doc, "1. Objet du processus")
        obj_para = doc.add_paragraph(objet or "—")
        obj_para.paragraph_format.space_after = Pt(6)
        obj_para.runs[0].font.size = Pt(10)

        # ── 2. Diagram image ───────────────────────────────────────────
        if image_path and os.path.exists(image_path):
            _add_section_heading(doc, "2. Diagramme du processus")
            doc.add_picture(image_path, width=Inches(6.0))
            last_para = doc.paragraphs[-1]
            last_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            last_para.paragraph_format.space_after = Pt(8)

        # ── 3. Description des opérations ──────────────────────────────
        _add_section_heading(doc, "3. Description des opérations")

        if operations:
            op_table = doc.add_table(rows=1, cols=4)
            op_table.style = "Table Grid"
            op_table.alignment = WD_TABLE_ALIGNMENT.CENTER

            # Header row
            hdr_cells = op_table.rows[0].cells
            headers = ["N° Op.", "Intervenant", "Description", "Documents"]
            widths  = [Cm(1.8), Cm(3.5), Cm(9.0), Cm(3.5)]

            for i, (cell, hdr, w) in enumerate(zip(hdr_cells, headers, widths)):
                cell.width = w
                _set_cell_bg(cell, "E4032E")
                _set_cell_border(cell, color="E4032E")
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = p.add_run(hdr)
                run.bold = True
                run.font.size = Pt(9)
                run.font.color.rgb = WHITE

            # Data rows
            for row_idx, op in enumerate(operations):
                row_cells = op_table.add_row().cells
                bg = "F2F2F2" if row_idx % 2 == 0 else "FFFFFF"

                values = [
                    op.get("numero_op", ""),
                    op.get("intervenant", ""),
                    op.get("description", ""),
                    "\n".join(op.get("documents", [])) or "—",
                ]

                for cell, val, w in zip(row_cells, values, widths):
                    cell.width = w
                    _set_cell_bg(cell, bg)
                    _set_cell_border(cell, color="DDDDDD")
                    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                    p = cell.paragraphs[0]
                    run = p.add_run(str(val))
                    run.font.size = Pt(9)

            doc.add_paragraph()  # spacing after table

        # ── 4. Liste des documents ─────────────────────────────────────
        _add_section_heading(doc, "4. Documents de référence")

        if documents_list:
            doc_table = doc.add_table(rows=1, cols=2)
            doc_table.style = "Table Grid"

            hdr_cells = doc_table.rows[0].cells
            for cell, hdr in zip(hdr_cells, ["#", "Document"]):
                _set_cell_bg(cell, "404040")
                _set_cell_border(cell, color="404040")
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = p.add_run(hdr)
                run.bold = True
                run.font.size = Pt(9)
                run.font.color.rgb = WHITE

            for d_idx, doc_name in enumerate(documents_list, start=1):
                row_cells = doc_table.add_row().cells
                bg = "F2F2F2" if d_idx % 2 == 0 else "FFFFFF"
                for cell, val in zip(row_cells, [str(d_idx), doc_name]):
                    _set_cell_bg(cell, bg)
                    _set_cell_border(cell, color="DDDDDD")
                    p = cell.paragraphs[0]
                    run = p.add_run(val)
                    run.font.size = Pt(9)

            doc.add_paragraph()
        else:
            p = doc.add_paragraph("Aucun document référencé.")
            p.runs[0].font.size = Pt(10)
            p.runs[0].italic = True

        # ── 5. Contrôles internes ──────────────────────────────────────
        _add_section_heading(doc, "5. Contrôles internes")

        if controles_internes:
            ctrl_headers = [
                "Réf. Op.", "Point de contrôle", "Description",
                "Objectif", "Support", "Responsable"
            ]
            ctrl_widths = [Cm(1.5), Cm(3.0), Cm(4.5), Cm(3.5), Cm(2.5), Cm(3.0)]

            ctrl_table = doc.add_table(rows=1, cols=len(ctrl_headers))
            ctrl_table.style = "Table Grid"

            hdr_cells = ctrl_table.rows[0].cells
            for cell, hdr, w in zip(hdr_cells, ctrl_headers, ctrl_widths):
                cell.width = w
                _set_cell_bg(cell, "E4032E")
                _set_cell_border(cell, color="E4032E")
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = p.add_run(hdr)
                run.bold = True
                run.font.size = Pt(8)
                run.font.color.rgb = WHITE

            for c_idx, ctrl in enumerate(controles_internes):
                row_cells = ctrl_table.add_row().cells
                bg = "F2F2F2" if c_idx % 2 == 0 else "FFFFFF"

                support = ctrl.get("support_controle", [])
                support_str = "\n".join(support) if support else "—"

                values = [
                    ctrl.get("ref_op", ""),
                    ctrl.get("point_de_controle", ""),
                    ctrl.get("description_controle", ""),
                    ctrl.get("objectif_controle", ""),
                    support_str,
                    ctrl.get("responsable", ""),
                ]

                for cell, val, w in zip(row_cells, values, ctrl_widths):
                    cell.width = w
                    _set_cell_bg(cell, bg)
                    _set_cell_border(cell, color="DDDDDD")
                    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                    p = cell.paragraphs[0]
                    run = p.add_run(str(val))
                    run.font.size = Pt(8)

            doc.add_paragraph()
        else:
            p = doc.add_paragraph("Aucun contrôle interne identifié.")
            p.runs[0].font.size = Pt(10)
            p.runs[0].italic = True

    # ── Save ───────────────────────────────────────────────────────────
    doc.save(output_path)
    return output_path