# ==============================================================================
# SCRIPT 2: Herd Inventory Audit & Strategic Action Plan Generator
# Output Files: Herd_Inventory_Audit_and_Strategic_Action_Plan.docx
#               Herd_Inventory_Audit_and_Strategic_Action_Plan.pdf
# Updated for myHerdApp December 2026 Baseline (161 Ration-Eligible Head)
# ==============================================================================

import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)
from reportlab.pdfgen import canvas


def set_cell_background(cell, fill_hex):
    tcPr = cell._element.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=60, bottom=60, left=100, right=100):
    tcPr = cell._element.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        start_page = getattr(self, "_startPage", None)
        if start_page is None:
            raise AttributeError("Canvas implementation does not expose _startPage")
        start_page()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, page_count):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#595959"))
        page_number = getattr(self, "_pageNumber", 1)
        if page_number > 1:
            self.drawString(
                36, 11 * inch - 28, "HERD INVENTORY AUDIT & STRATEGIC ACTION PLAN"
            )
            self.setStrokeColor(colors.HexColor("#D9D9D9"))
            self.setLineWidth(0.5)
            self.line(36, 11 * inch - 32, 8.5 * inch - 36, 11 * inch - 32)
        page_text = f"Page {page_number} of {page_count}"
        self.drawRightString(8.5 * inch - 36, 25, page_text)
        self.drawString(36, 25, "CONFIDENTIAL — INVENTORY AUDIT & ACTION PLAN")
        self.setStrokeColor(colors.HexColor("#D9D9D9"))
        self.setLineWidth(0.5)
        self.line(36, 35, 8.5 * inch - 36, 35)
        self.restoreState()


def create_report_2_docx(
    filename="Herd_Inventory_Audit_and_Strategic_Action_Plan.docx",
):
    doc = docx.Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = s.left_margin = s.right_margin = Inches(0.8)

    NAVY = RGBColor(31, 73, 125)
    GRAY = RGBColor(89, 89, 89)
    RED = RGBColor(192, 0, 0)

    # Title
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_after = Pt(2)
    r = p_title.add_run("HERD INVENTORY AUDIT & STRATEGIC ACTION PLAN")
    r.font.size, r.font.bold, r.font.color.rgb = Pt(18), True, NAVY

    # Subtitle
    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_after = Pt(10)
    r = p_sub.add_run(
        "Year-End 2026 Reconciliation, Page 6 Cleanup Workflow & 2027 Opening-Stock Strategy"
    )
    r.font.size, r.font.italic, r.font.color.rgb = Pt(10), True, GRAY

    # Metadata Banner
    tb = doc.add_table(rows=1, cols=3)
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER
    widths = [Inches(2.2), Inches(2.4), Inches(2.2)]
    headers = [
        ("Audit Date", "December 2026"),
        ("Ration-Eligible Baseline", "161 Active/Healthy Head"),
        ("Primary Tool", "Page 6 Central Correction Hub"),
    ]
    for idx, (label, val) in enumerate(headers):
        cell = tb.cell(0, idx)
        cell.width = widths[idx]
        set_cell_background(cell, "F2F5F9")
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = p.add_run(f"{label}\n")
        r1.font.size, r1.font.color.rgb = Pt(8.5), GRAY
        r2 = p.add_run(val)
        r2.font.size, r2.font.bold, r2.font.color.rgb = Pt(10.5), True, NAVY

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # Section 1
    h1 = doc.add_paragraph()
    h1.paragraph_format.space_before, h1.paragraph_format.space_after = Pt(8), Pt(4)
    r = h1.add_run("1. Executive Summary & Year-End Audit Mandate")
    r.font.size, r.font.bold, r.font.color.rgb = Pt(12), True, NAVY

    doc.add_paragraph(
        "Ahead of the 2027 opening stock baseline, this audit directs Farm and Operation Managers to resolve remaining data exceptions using myHerdApp Page 6 (Data Entry Corrections). All active feed budgeting in Page 5 is now anchored to 161 live Active/Healthy ration-eligible head (excluding unweaned 0–2 month small lambs where age_days <= 61)."
    )

    # Audit Area Table
    tb_aud = doc.add_table(rows=5, cols=4)
    tb_aud.alignment = WD_TABLE_ALIGNMENT.CENTER
    aud_widths = [Inches(1.8), Inches(1.3), Inches(1.0), Inches(2.7)]
    aud_headers = [
        "Audit Area",
        "Scope / Volume",
        "Risk Level",
        "Action Path in myHerdApp",
    ]
    for i, h in enumerate(aud_headers):
        cell = tb_aud.cell(0, i)
        cell.width = aud_widths[i]
        set_cell_background(cell, "1F497D")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.font.bold, r.font.size, r.font.color.rgb = (
            True,
            Pt(8.5),
            RGBColor(255, 255, 255),
        )

    aud_rows = [
        (
            "Zero-Price Non-Lambs",
            "Account 1200 Check",
            "HIGH",
            "Filter in Page 6 Tab 1 (Livestock Corrections); verify against 1200 / 5070–5090 debits.",
        ),
        (
            "501–600 Re-Tag Review",
            "1 Candidate (#538)",
            "MEDIUM",
            "Verify Tag #538 (Ewes, Active/Healthy) physically before linking to any LostTag#.",
        ),
        (
            "Non-Sale Exit Dates",
            "Died / Slaught. / Zakate",
            "MEDIUM",
            "Use Page 6 Tab 1 guardrails to assign exit date (sale_price = 0 allowed).",
        ),
        (
            "Feed Stock Balances",
            "Warehouse Inventory",
            "LOW",
            "Reconcile physical vs. system kg in Page 6 Tab 3 and verify in Tab 4 Audit Log.",
        ),
    ]
    for r_idx, data in enumerate(aud_rows, 1):
        for c_idx, val in enumerate(data):
            cell = tb_aud.cell(r_idx, c_idx)
            cell.width = aud_widths[c_idx]
            set_cell_background(cell, "F9FAFB" if r_idx % 2 == 1 else "FFFFFF")
            set_cell_margins(cell, top=50, bottom=50, left=80, right=80)
            p = cell.paragraphs[0]
            p.alignment = (
                WD_ALIGN_PARAGRAPH.CENTER
                if c_idx in [1, 2]
                else WD_ALIGN_PARAGRAPH.LEFT
            )
            r = p.add_run(val)
            r.font.size = Pt(8)
            if c_idx == 2 and "HIGH" in val:
                r.font.color.rgb, r.font.bold = RED, True
            elif c_idx == 0:
                r.font.bold = True

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # Section 2
    h2 = doc.add_paragraph()
    h2.paragraph_format.space_before, h2.paragraph_format.space_after = Pt(8), Pt(4)
    r = h2.add_run("2. Tag Range 501–600 Purchase-Gate Classification")
    r.font.size, r.font.bold, r.font.color.rgb = Pt(12), True, NAVY

    tb_gate = doc.add_table(rows=7, cols=5)
    tb_gate.alignment = WD_TABLE_ALIGNMENT.CENTER
    gate_widths = [Inches(1.8), Inches(1.25), Inches(1.25), Inches(1.4), Inches(1.1)]
    gate_headers = [
        "Category",
        "Purchased (>0 EGP)",
        "Zero-Price Lambs",
        "Re-Tag Candidate",
        "Total (501–600)",
    ]
    for i, h in enumerate(gate_headers):
        cell = tb_gate.cell(0, i)
        cell.width = gate_widths[i]
        set_cell_background(cell, "2E6B9E")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.font.bold, r.font.size, r.font.color.rgb = (
            True,
            Pt(8.5),
            RGBColor(255, 255, 255),
        )

    gate_data = [
        ("(Small) (Female)", "2", "16", "0", "18"),
        ("(Small) (Male)", "0", "14", "0", "14"),
        ("Ewes", "7", "0", "1 (#538)", "8"),
        ("Fattening", "10", "0", "0", "10"),
        ("Pregnant", "13", "0", "0", "13"),
        ("Total 501–600", "32", "30", "1", "63"),
    ]
    for r_idx, data in enumerate(gate_data, 1):
        for c_idx, val in enumerate(data):
            cell = tb_gate.cell(r_idx, c_idx)
            cell.width = gate_widths[c_idx]
            is_tot = r_idx == 6
            set_cell_background(
                cell, "F2F5F9" if is_tot else ("F9FAFB" if r_idx % 2 == 1 else "FFFFFF")
            )
            set_cell_margins(cell, top=50, bottom=50, left=80, right=80)
            p = cell.paragraphs[0]
            p.alignment = (
                WD_ALIGN_PARAGRAPH.CENTER if c_idx > 0 else WD_ALIGN_PARAGRAPH.LEFT
            )
            r = p.add_run(val)
            r.font.size = Pt(8)
            if is_tot or c_idx in [0, 4]:
                r.font.bold = True

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # Section 3
    h3 = doc.add_paragraph()
    h3.paragraph_format.space_before, h3.paragraph_format.space_after = Pt(8), Pt(4)
    r = h3.add_run("3. Strategic 4-Pillar Action Plan")
    r.font.size, r.font.bold, r.font.color.rgb = Pt(12), True, RED

    pillars = [
        (
            "PILLAR 1: Livestock Cleanup Queue (Page 6 — Tab 1)",
            "• Work through Zero-Price Non-Lambs, Sold Missing Price/Date, and Non-Sale Exits Missing Date using multi-field editing.\n• Record manager verification notes on every save for public.correction_audit_logs.",
        ),
        (
            "PILLAR 2: Tag #538 & LostTag# Traceability",
            "• Do NOT auto-merge LostTag# rows by category alone.\n• Physically inspect Tag #538 (Ewes, Active/Healthy) and tags #505 / #540 (Died with purchase_price > 0) before updating herd statuses.",
        ),
        (
            "PILLAR 3: Live Feed Budget Calibration (Page 5)",
            "• Calibrate monthly ration plans and 30d + 3d buffer prototypes to the live 161 Active/Healthy ration-eligible headcount (excluding unweaned lambs aged <= 61 days).\n• Confirm Barley remains locked at 19.00 EGP/kg and Dry Food % sums to 100.00%.",
        ),
        (
            "PILLAR 4: Stocktake Reconciliation & Audit Export (Page 6 — Tabs 3 & 4)",
            "• Reconcile warehouse physical counts against inventory.quantity_kg via Tab 3.\n• Export correction_audit_log CSV from Tab 4 for year-end board sign-off.",
        ),
    ]
    for title, desc in pillars:
        p_p = doc.add_paragraph()
        p_p.paragraph_format.space_after = Pt(2)
        r = p_p.add_run(title)
        r.font.bold, r.font.size, r.font.color.rgb = True, Pt(9.5), NAVY
        p_d = doc.add_paragraph()
        p_d.paragraph_format.space_after = Pt(4)
        p_d.add_run(desc).font.size = Pt(8.5)

    doc.save(filename)
    print(f"Successfully generated Word document: {filename}")


def create_report_2_pdf(filename="Herd_Inventory_Audit_and_Strategic_Action_Plan.pdf"):
    doc = SimpleDocTemplate(
        filename,
        pagesize=letter,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=36,
    )
    styles = getSampleStyleSheet()

    NAVY = colors.HexColor("#1F497D")
    SLATE = colors.HexColor("#2E6B9E")
    RED = colors.HexColor("#C00000")
    DARK = colors.HexColor("#262626")
    BG = colors.HexColor("#F2F5F9")

    title_style = ParagraphStyle(
        "Title",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=NAVY,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "SubTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#595959"),
        spaceAfter=8,
    )
    h1_style = ParagraphStyle(
        "H1",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=14,
        textColor=NAVY,
        spaceBefore=8,
        spaceAfter=4,
        keepWithNext=True,
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11.5,
        textColor=DARK,
        spaceAfter=4,
    )
    pillar_title_style = ParagraphStyle(
        "PillarTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=11,
        textColor=NAVY,
        spaceBefore=3,
        spaceAfter=1,
    )
    pillar_desc_style = ParagraphStyle(
        "PillarDesc",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10.5,
        textColor=DARK,
        spaceAfter=3,
        leftIndent=8,
    )

    tbl_hdr = ParagraphStyle(
        "TH",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=10,
        textColor=colors.white,
        alignment=1,
    )
    tbl_cell = ParagraphStyle(
        "TC",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=DARK,
    )
    tbl_cell_bold = ParagraphStyle("TCB", parent=tbl_cell, fontName="Helvetica-Bold")
    tbl_cell_ctr = ParagraphStyle("TCC", parent=tbl_cell, alignment=1)
    tbl_cell_ctr_b = ParagraphStyle("TCCB", parent=tbl_cell_bold, alignment=1)

    story = [
        Paragraph("HERD INVENTORY AUDIT & STRATEGIC ACTION PLAN", title_style),
        Paragraph(
            "Year-End 2026 Reconciliation, Page 6 Cleanup Workflow & 2027 Opening-Stock Strategy",
            subtitle_style,
        ),
        HRFlowable(
            width="100%", thickness=1.2, color=NAVY, spaceBefore=0, spaceAfter=6
        ),
    ]

    banner_data = [
        [
            Paragraph("<b>Audit Date:</b> December 2026", tbl_cell),
            Paragraph("<b>Ration-Eligible Baseline:</b> 161 Head", tbl_cell),
            Paragraph("<b>Primary Tool:</b> Page 6 Correction Hub", tbl_cell),
        ]
    ]
    banner_table = Table(banner_data, colWidths=[2.2 * inch, 2.6 * inch, 2.7 * inch])
    banner_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BG),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D9D9D9")),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(banner_table)
    story.append(Spacer(1, 6))

    story.append(Paragraph("1. Executive Summary & Year-End Audit Mandate", h1_style))
    story.append(
        Paragraph(
            "Ahead of the 2027 opening stock baseline, this audit directs Farm and Operation Managers to resolve remaining data exceptions using myHerdApp Page 6 (Data Entry Corrections). All active feed budgeting in Page 5 is now anchored to 161 live Active/Healthy ration-eligible head (excluding unweaned 0–2 month small lambs where age_days &lt;= 61).",
            body_style,
        )
    )

    aud_data = [
        [
            Paragraph("Audit Area", tbl_hdr),
            Paragraph("Scope / Volume", tbl_hdr),
            Paragraph("Risk Level", tbl_hdr),
            Paragraph("Action Path in myHerdApp", tbl_hdr),
        ],
        [
            Paragraph("Zero-Price Non-Lambs", tbl_cell_bold),
            Paragraph("Account 1200 Check", tbl_cell_ctr),
            Paragraph("<font color='#C00000'><b>HIGH</b></font>", tbl_cell_ctr),
            Paragraph(
                "Filter in Page 6 Tab 1 (Livestock Corrections); verify against 1200 / 5070–5090 debits.",
                tbl_cell,
            ),
        ],
        [
            Paragraph("501–600 Re-Tag Review", tbl_cell_bold),
            Paragraph("1 Candidate (#538)", tbl_cell_ctr),
            Paragraph("MEDIUM", tbl_cell_ctr),
            Paragraph(
                "Verify Tag #538 (Ewes, Active/Healthy) physically before linking to any LostTag#.",
                tbl_cell,
            ),
        ],
        [
            Paragraph("Non-Sale Exit Dates", tbl_cell_bold),
            Paragraph("Died / Slaught. / Zakate", tbl_cell_ctr),
            Paragraph("MEDIUM", tbl_cell_ctr),
            Paragraph(
                "Use Page 6 Tab 1 guardrails to assign exit date (sale_price = 0 allowed).",
                tbl_cell,
            ),
        ],
        [
            Paragraph("Feed Stock Balances", tbl_cell_bold),
            Paragraph("Warehouse Inventory", tbl_cell_ctr),
            Paragraph("LOW", tbl_cell_ctr),
            Paragraph(
                "Reconcile physical vs. system kg in Page 6 Tab 3 and verify in Tab 4 Audit Log.",
                tbl_cell,
            ),
        ],
    ]
    aud_table = Table(
        aud_data,
        colWidths=[1.8 * inch, 1.4 * inch, 0.95 * inch, 3.35 * inch],
        repeatRows=1,
    )
    aud_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D9D9D9")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F9FAFB")],
                ),
                ("PADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.append(aud_table)
    story.append(Spacer(1, 6))

    story.append(
        Paragraph("2. Tag Range 501–600 Purchase-Gate Classification", h1_style)
    )
    gate_data = [
        [
            Paragraph("Category", tbl_hdr),
            Paragraph("Purchased (&gt;0 EGP)", tbl_hdr),
            Paragraph("Zero-Price Lambs", tbl_hdr),
            Paragraph("Re-Tag Candidate", tbl_hdr),
            Paragraph("Total (501–600)", tbl_hdr),
        ],
        [
            Paragraph("(Small) (Female)", tbl_cell_bold),
            Paragraph("2", tbl_cell_ctr),
            Paragraph("16", tbl_cell_ctr),
            Paragraph("0", tbl_cell_ctr),
            Paragraph("18", tbl_cell_ctr_b),
        ],
        [
            Paragraph("(Small) (Male)", tbl_cell_bold),
            Paragraph("0", tbl_cell_ctr),
            Paragraph("14", tbl_cell_ctr),
            Paragraph("0", tbl_cell_ctr),
            Paragraph("14", tbl_cell_ctr_b),
        ],
        [
            Paragraph("Ewes", tbl_cell_bold),
            Paragraph("7", tbl_cell_ctr),
            Paragraph("0", tbl_cell_ctr),
            Paragraph("1 (#538)", tbl_cell_ctr),
            Paragraph("8", tbl_cell_ctr_b),
        ],
        [
            Paragraph("Fattening", tbl_cell_bold),
            Paragraph("10", tbl_cell_ctr),
            Paragraph("0", tbl_cell_ctr),
            Paragraph("0", tbl_cell_ctr),
            Paragraph("10", tbl_cell_ctr_b),
        ],
        [
            Paragraph("Pregnant", tbl_cell_bold),
            Paragraph("13", tbl_cell_ctr),
            Paragraph("0", tbl_cell_ctr),
            Paragraph("0", tbl_cell_ctr),
            Paragraph("13", tbl_cell_ctr_b),
        ],
        [
            Paragraph("Total 501–600", tbl_cell_bold),
            Paragraph("32", tbl_cell_ctr_b),
            Paragraph("30", tbl_cell_ctr_b),
            Paragraph("1", tbl_cell_ctr_b),
            Paragraph("63", tbl_cell_ctr_b),
        ],
    ]
    gate_table = Table(
        gate_data,
        colWidths=[2.1 * inch, 1.35 * inch, 1.35 * inch, 1.35 * inch, 1.35 * inch],
        repeatRows=1,
    )
    gate_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), SLATE),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D9D9D9")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -2),
                    [colors.white, colors.HexColor("#F9FAFB")],
                ),
                ("BACKGROUND", (0, -1), (-1, -1), BG),
                ("PADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.append(gate_table)
    story.append(Spacer(1, 6))

    story.append(
        Paragraph(
            "3. Strategic 4-Pillar Action Plan",
            ParagraphStyle("H1Red", parent=h1_style, textColor=RED),
        )
    )
    pillars = [
        (
            "PILLAR 1: Livestock Cleanup Queue (Page 6 — Tab 1)",
            "• Work through Zero-Price Non-Lambs, Sold Missing Price/Date, and Non-Sale Exits Missing Date using multi-field editing.<br/>• Record manager verification notes on every save for public.correction_audit_logs.",
        ),
        (
            "PILLAR 2: Tag #538 &amp; LostTag# Traceability",
            "• Do NOT auto-merge LostTag# rows by category alone.<br/>• Physically inspect Tag #538 (Ewes, Active/Healthy) and tags #505 / #540 (Died with purchase_price &gt; 0) before updating herd statuses.",
        ),
        (
            "PILLAR 3: Live Feed Budget Calibration (Page 5)",
            "• Calibrate monthly ration plans and 30d + 3d buffer prototypes to the live 161 Active/Healthy ration-eligible headcount (excluding unweaned lambs aged &lt;= 61 days).<br/>• Confirm Barley remains locked at 19.00 EGP/kg and Dry Food % sums to 100.00%.",
        ),
        (
            "PILLAR 4: Stocktake Reconciliation &amp; Audit Export (Page 6 — Tabs 3 &amp; 4)",
            "• Reconcile warehouse physical counts against inventory.quantity_kg via Tab 3.<br/>• Export correction_audit_log CSV from Tab 4 for year-end board sign-off.",
        ),
    ]
    for title, desc in pillars:
        story.append(Paragraph(title, pillar_title_style))
        story.append(Paragraph(desc, pillar_desc_style))

    story.append(Spacer(1, 4))
    story.append(Paragraph("4. Implementation Roadmap & Governance Matrix", h1_style))
    rm_data = [
        [
            Paragraph("Action Item", tbl_hdr),
            Paragraph("Timeframe", tbl_hdr),
            Paragraph("Lead Role", tbl_hdr),
            Paragraph("Key Deliverable", tbl_hdr),
            Paragraph("Success Metric", tbl_hdr),
        ],
        [
            Paragraph("Livestock Cleanup Queue", tbl_cell_bold),
            Paragraph("Days 1–2", tbl_cell_ctr),
            Paragraph("Farm Supervisor", tbl_cell_ctr),
            Paragraph("Page 6 Tab 1 Edits", tbl_cell),
            Paragraph("0 missing exit dates", tbl_cell),
        ],
        [
            Paragraph("Tag #538 &amp; 1200 Check", tbl_cell_bold),
            Paragraph("Day 2", tbl_cell_ctr),
            Paragraph("Data Analyst", tbl_cell_ctr),
            Paragraph("Reconciled Purchase Price", tbl_cell),
            Paragraph("Verified 501–600 ledger", tbl_cell),
        ],
        [
            Paragraph("Feed Ration Calibration", tbl_cell_bold),
            Paragraph("Day 3", tbl_cell_ctr),
            Paragraph("Nutritionist / Mgr", tbl_cell_ctr),
            Paragraph("2026-12 / 2027-01 Plans", tbl_cell),
            Paragraph("Scaled to 161 head", tbl_cell),
        ],
        [
            Paragraph("Audit Log Sign-Off", tbl_cell_bold),
            Paragraph("Day 4", tbl_cell_ctr),
            Paragraph("Operations Mgr", tbl_cell_ctr),
            Paragraph("Audit Log CSV Export", tbl_cell),
            Paragraph("Board approval logged", tbl_cell),
        ],
    ]
    rm_table = Table(
        rm_data,
        colWidths=[1.8 * inch, 1.0 * inch, 1.3 * inch, 1.75 * inch, 1.65 * inch],
        repeatRows=1,
    )
    rm_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D9D9D9")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F9FAFB")],
                ),
                ("PADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.append(rm_table)

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Successfully generated PDF document: {filename}")


if __name__ == "__main__":
    create_report_2_docx()
    create_report_2_pdf()
