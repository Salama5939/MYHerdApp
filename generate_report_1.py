# ==============================================================================
# SCRIPT 1: Flock Performance Evaluation Report Generator (EN + AR RTL)
# Output Files:
#   - Flock_Performance_Evaluation_Report_EN.docx
#   - Flock_Performance_Evaluation_Report_EN.pdf
#   - Flock_Performance_Evaluation_Report_AR.docx
#   - Flock_Performance_Evaluation_Report_AR.pdf
# Updated for myHerdApp December 2026 Baseline (161 Ration-Eligible Head)
# ==============================================================================

import os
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
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

arabic_reshaper = None
get_display = None

try:
    import arabic_reshaper
    from bidi.algorithm import get_display

    ARABIC_LIBS_OK = True
except ImportError:
    ARABIC_LIBS_OK = False


def ar(text: str) -> str:
    """Reshape and reorder Arabic text for ReportLab RTL rendering."""
    if not text or not ARABIC_LIBS_OK:
        return str(text)
    if arabic_reshaper is None or get_display is None:
        return str(text)
    reshaped = arabic_reshaper.reshape(str(text))
    displayed = get_display(reshaped)
    return displayed.decode("utf-8") if isinstance(displayed, bytes) else displayed


def register_arabic_font() -> str:
    """Finds and registers an Arabic-capable TTF font."""
    candidates = [
        "Amiri-Regular.ttf",
        "Cairo-Regular.ttf",
        os.path.join("fonts", "Cairo-Regular.ttf"),
        os.path.join("fonts", "Amiri-Regular.ttf"),
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\tahoma.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            pdfmetrics.registerFont(TTFont("ArabicFont", path))
            return "ArabicFont"
    raise FileNotFoundError(
        "No Arabic TTF font found. Place Amiri-Regular.ttf or Cairo-Regular.ttf "
        "in the script folder (or run on Windows where C:\\Windows\\Fonts\\arial.ttf exists)."
    )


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


def set_table_rtl(table):
    tblPr = table._tbl.tblPr
    bidi = OxmlElement("w:bidiVisual")
    tblPr.append(bidi)


class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, is_arabic=False, font_name="Helvetica", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
        self._is_arabic = is_arabic
        self._font_name = font_name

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
        self.setFont(self._font_name if self._is_arabic else "Helvetica", 8)
        self.setFillColor(colors.HexColor("#595959"))
        page_number = getattr(self, "_pageNumber", 1)

        header_txt = (
            ar("تقرير تقييم أداء القطيع — مزرعة جليلة")
            if self._is_arabic
            else "FLOCK PERFORMANCE EVALUATION REPORT — JALILA'S FARM"
        )
        footer_txt = (
            ar("سري — تقرير إداري وتنفيذي لأداء الثروة الحيوانية")
            if self._is_arabic
            else "CONFIDENTIAL — EXECUTIVE LIVESTOCK MANAGEMENT REPORT"
        )
        page_text = (
            ar(f"صفحة {page_number} من {page_count}")
            if self._is_arabic
            else f"Page {page_number} of {page_count}"
        )

        if page_number > 1:
            if self._is_arabic:
                self.drawRightString(8.5 * inch - 36, 11 * inch - 28, header_txt)
            else:
                self.drawString(36, 11 * inch - 28, header_txt)
            self.setStrokeColor(colors.HexColor("#D9D9D9"))
            self.setLineWidth(0.5)
            self.line(36, 11 * inch - 32, 8.5 * inch - 36, 11 * inch - 32)

        if self._is_arabic:
            self.drawString(36, 25, page_text)
            self.drawRightString(8.5 * inch - 36, 25, footer_txt)
        else:
            self.drawRightString(8.5 * inch - 36, 25, page_text)
            self.drawString(36, 25, footer_txt)

        self.setStrokeColor(colors.HexColor("#D9D9D9"))
        self.setLineWidth(0.5)
        self.line(36, 35, 8.5 * inch - 36, 35)
        self.restoreState()


# ==============================================================================
# SHARED CONTENT (DECEMBER 2026 BASELINE)
# ==============================================================================
CATEGORY_ROWS_EN = [
    ("Fattening", "25 head", "Active Ration-Eligible"),
    ("Ewes", "63 head", "Active Ration-Eligible"),
    ("Pregnant", "24 head", "Active Ration-Eligible"),
    ("Permanent Sire", "2 head", "Active Ration-Eligible"),
    ("(Small) (Female)", "38 head", "Weaned (> 61 days)"),
    ("(Small) (Male)", "9 head", "Weaned (> 61 days)"),
    ("Total Ration-Eligible", "161 head", "Baseline for Page 5 Plans"),
]

CATEGORY_ROWS_AR = [
    ("تسمين (Fattening)", "25 رأس", "نشط / مشمول بالعليقة"),
    ("نعاج (Ewes)", "63 رأس", "نشط / مشمول بالعليقة"),
    ("حامل (Pregnant)", "24 رأس", "نشط / مشمول بالعليقة"),
    ("كبش رئيسي (Permanent Sire)", "2 رأس", "نشط / مشمول بالعليقة"),
    ("صغير - أنثى (Small Female)", "38 رأس", "مفطوم (> 61 يوم)"),
    ("صغير - ذكر (Small Male)", "9 رأس", "مفطوم (> 61 يوم)"),
    ("الإجمالي المشمول بالعليقة", "161 رأس", "الأساس المعتمد في صفحة 5"),
]

KPI_ROWS_EN = [
    (
        "Ration-Eligible Baseline",
        "Active/Healthy (> 61d)",
        "161 head",
        "Live baseline computed by db.compute_live_ration_eligible_counts().",
    ),
    (
        "Feed Price Lock",
        "Barley Master Rate",
        "19.00 EGP/kg",
        "Locked in Page 5 unit_price_map across all monthly plans.",
    ),
    (
        "Tag Range 501–600",
        "Purchased (> 0 EGP)",
        "32 head",
        "Capitalized acquisitions excluded from LostTag# re-tag shortlist.",
    ),
    (
        "Tag Range 501–600",
        "Zero-Price Lambs",
        "30 head",
        "Home-bred/newborn lambs verified via birth_date / dam check.",
    ),
    (
        "Tag Range 501–600",
        "Re-Tag Review",
        "1 head (#538)",
        "Sole non-lamb zero-price tag; requires physical verification.",
    ),
    (
        "Governance & Audit",
        "Correction Logging",
        "Active",
        "All edits logged in public.correction_audit_logs via Page 6.",
    ),
]

KPI_ROWS_AR = [
    (
        "أساس القطيع المشمول بالعليقة",
        "نشط/سليم (> 61 يوم)",
        "161 رأس",
        "محسوب تلقائياً عبر db.compute_live_ration_eligible_counts().",
    ),
    (
        "تثبيت سعر العلف",
        "سعر الشعير الأساسي",
        "19.00 ج.م/كجم",
        "مُثبّت في صفحة 5 داخل unit_price_map لكل الخطط الشهرية.",
    ),
    (
        "نطاق البطاقات 501–600",
        "مشتريات (> 0 ج.م)",
        "32 رأس",
        "مشتريات مرسملة مستبعدة من قائمة إعادة الترقيم.",
    ),
    (
        "نطاق البطاقات 501–600",
        "حملان بدون سعر شراء",
        "30 رأس",
        "مواليد المزرعة للتحقق من تاريخ الميلاد / الأم.",
    ),
    (
        "نطاق البطاقات 501–600",
        "مراجعة إعادة الترقيم",
        "1 رأس (#538)",
        "البطاقة الوحيدة البالغة بدون سعر شراء وتحتاج فحصاً فعلياً.",
    ),
    (
        "الحوكمة والتدقيق",
        "سجل تتبع التصحيحات",
        "مفعّل",
        "كل التعديلات مسجلة في public.correction_audit_logs عبر صفحة 6.",
    ),
]


# ==============================================================================
# DOCX GENERATORS (EN & AR RTL)
# ==============================================================================
def create_report_1_docx(lang="en"):
    is_ar = lang == "ar"
    filename = (
        "Flock_Performance_Evaluation_Report_AR.docx"
        if is_ar
        else "Flock_Performance_Evaluation_Report_EN.docx"
    )
    doc = docx.Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = s.left_margin = s.right_margin = Inches(0.8)

    NAVY = RGBColor(31, 73, 125)
    GRAY = RGBColor(89, 89, 89)
    align_body = WD_ALIGN_PARAGRAPH.RIGHT if is_ar else WD_ALIGN_PARAGRAPH.LEFT

    p_title = doc.add_paragraph()
    p_title.alignment = align_body
    r = p_title.add_run(
        "تقرير تقييم أداء القطيع — مزرعة جليلة"
        if is_ar
        else "FLOCK PERFORMANCE EVALUATION REPORT"
    )
    r.font.size, r.font.bold, r.font.color.rgb = Pt(18), True, NAVY

    p_sub = doc.add_paragraph()
    p_sub.alignment = align_body
    r = p_sub.add_run(
        "تقييم خط الأساس لشهر ديسمبر 2026، فئات القطيع المشمول بالعليقة، وجاهزية أرصدة 2027"
        if is_ar
        else "December 2026 Baseline Evaluation, Ration-Eligible Cohorts & 2027 Opening-Stock Readiness"
    )
    r.font.size, r.font.italic, r.font.color.rgb = Pt(10), True, GRAY

    # Banner
    tb = doc.add_table(rows=1, cols=3)
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER
    if is_ar:
        set_table_rtl(tb)
    meta = (
        [
            ("تاريخ التقييم", "ديسمبر 2026"),
            ("الأساس المشمول بالعليقة", "161 رأس نشط"),
            ("أداة المتابعة", "myHerdApp (صفحة 5 و6)"),
        ]
        if is_ar
        else [
            ("Evaluation Date", "December 2026"),
            ("Ration-Eligible Baseline", "161 Active Head"),
            ("Source System", "myHerdApp (Pages 5 & 6)"),
        ]
    )
    for idx, (lbl, val) in enumerate(meta):
        cell = tb.cell(0, idx)
        set_cell_background(cell, "F2F5F9")
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = p.add_run(f"{lbl}\n")
        r1.font.size, r1.font.color.rgb = Pt(8.5), GRAY
        r2 = p.add_run(val)
        r2.font.size, r2.font.bold, r2.font.color.rgb = Pt(10.5), True, NAVY

    # Section 1: KPI Table
    h1 = doc.add_paragraph()
    h1.alignment = align_body
    r = h1.add_run(
        "1. الملخص التنفيذي ومؤشرات الأداء الرئيسية"
        if is_ar
        else "1. Executive Summary & Key Performance Indicators"
    )
    r.font.size, r.font.bold, r.font.color.rgb = Pt(12), True, NAVY

    kpi_rows = KPI_ROWS_AR if is_ar else KPI_ROWS_EN
    tb_kpi = doc.add_table(rows=len(kpi_rows) + 1, cols=4)
    tb_kpi.alignment = WD_TABLE_ALIGNMENT.CENTER
    if is_ar:
        set_table_rtl(tb_kpi)
    kpi_headers = (
        ["المجال", "المؤشر", "النتيجة", "ملاحظة تشغيلية"]
        if is_ar
        else ["Domain", "Key Metric", "Result", "Operational Assessment"]
    )
    for i, h in enumerate(kpi_headers):
        cell = tb_kpi.cell(0, i)
        set_cell_background(cell, "1F497D")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.font.bold, r.font.size, r.font.color.rgb = (
            True,
            Pt(8.5),
            RGBColor(255, 255, 255),
        )

    for r_idx, row_data in enumerate(kpi_rows, 1):
        for c_idx, val in enumerate(row_data):
            cell = tb_kpi.cell(r_idx, c_idx)
            set_cell_background(cell, "F9FAFB" if r_idx % 2 == 1 else "FFFFFF")
            set_cell_margins(cell, top=50, bottom=50, left=80, right=80)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx in [1, 2] else align_body
            r = p.add_run(val)
            r.font.size = Pt(8)
            if c_idx == 0:
                r.font.bold = True

    # Section 2: Category Table
    h2 = doc.add_paragraph()
    h2.alignment = align_body
    r = h2.add_run(
        "2. توزيع القطيع النشط المشمول بالعليقة (161 رأس)"
        if is_ar
        else "2. Live Active/Healthy Ration-Eligible Breakdown (161 Head)"
    )
    r.font.size, r.font.bold, r.font.color.rgb = Pt(12), True, NAVY

    cat_rows = CATEGORY_ROWS_AR if is_ar else CATEGORY_ROWS_EN
    tb_cat = doc.add_table(rows=len(cat_rows) + 1, cols=3)
    tb_cat.alignment = WD_TABLE_ALIGNMENT.CENTER
    if is_ar:
        set_table_rtl(tb_cat)
    cat_headers = (
        ["الفئة", "العدد الحي", "الحالة في العليقة"]
        if is_ar
        else ["Category", "Live Headcount", "Ration Status"]
    )
    for i, h in enumerate(cat_headers):
        cell = tb_cat.cell(0, i)
        set_cell_background(cell, "2E6B9E")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.font.bold, r.font.size, r.font.color.rgb = (
            True,
            Pt(8.5),
            RGBColor(255, 255, 255),
        )

    for r_idx, row_data in enumerate(cat_rows, 1):
        is_tot = r_idx == len(cat_rows)
        for c_idx, val in enumerate(row_data):
            cell = tb_cat.cell(r_idx, c_idx)
            set_cell_background(
                cell, "F2F5F9" if is_tot else ("F9FAFB" if r_idx % 2 == 1 else "FFFFFF")
            )
            set_cell_margins(cell, top=50, bottom=50, left=80, right=80)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx > 0 else align_body
            r = p.add_run(val)
            r.font.size = Pt(8)
            if is_tot or c_idx == 0:
                r.font.bold = True

    doc.save(filename)
    print(f"Successfully generated Word document: {filename}")


# ==============================================================================
# PDF GENERATORS (EN & AR RTL)
# ==============================================================================
def create_report_1_pdf(lang="en"):
    is_ar = lang == "ar"
    font_name = register_arabic_font() if is_ar else "Helvetica"
    font_bold = font_name if is_ar else "Helvetica-Bold"
    filename = (
        "Flock_Performance_Evaluation_Report_AR.pdf"
        if is_ar
        else "Flock_Performance_Evaluation_Report_EN.pdf"
    )

    def fmt(s: str) -> str:
        return ar(s) if is_ar else s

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
    DARK = colors.HexColor("#262626")
    BG = colors.HexColor("#F2F5F9")
    align = 2 if is_ar else 0

    title_style = ParagraphStyle(
        "Title",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=17,
        leading=21,
        textColor=NAVY,
        alignment=align,
        spaceAfter=2,
    )
    sub_style = ParagraphStyle(
        "Sub",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#595959"),
        alignment=align,
        spaceAfter=8,
    )
    h1_style = ParagraphStyle(
        "H1",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=11.5,
        leading=14,
        textColor=NAVY,
        alignment=align,
        spaceBefore=8,
        spaceAfter=4,
        keepWithNext=True,
    )
    tbl_hdr = ParagraphStyle(
        "TH",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=8.5,
        leading=10,
        textColor=colors.white,
        alignment=1,
    )
    tbl_cell = ParagraphStyle(
        "TC",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=8,
        leading=10,
        textColor=DARK,
        alignment=align,
    )
    tbl_cell_ctr = ParagraphStyle("TCC", parent=tbl_cell, alignment=1)

    story = [
        Paragraph(
            (
                fmt("تقرير تقييم أداء القطيع — مزرعة جليلة")
                if is_ar
                else "FLOCK PERFORMANCE EVALUATION REPORT"
            ),
            title_style,
        ),
        Paragraph(
            (
                fmt(
                    "تقييم خط الأساس لشهر ديسمبر 2026، فئات القطيع المشمول بالعليقة، وجاهزية أرصدة 2027"
                )
                if is_ar
                else "December 2026 Baseline Evaluation, Ration-Eligible Cohorts & 2027 Opening-Stock Readiness"
            ),
            sub_style,
        ),
        HRFlowable(width="100%", thickness=1.2, color=NAVY, spaceAfter=6),
    ]

    # Section 1: KPI Table
    story.append(
        Paragraph(
            (
                fmt("1. الملخص التنفيذي ومؤشرات الأداء الرئيسية")
                if is_ar
                else "1. Executive Summary & Key Performance Indicators"
            ),
            h1_style,
        )
    )
    kpi_rows = KPI_ROWS_AR if is_ar else KPI_ROWS_EN
    kpi_headers = (
        [
            Paragraph(fmt(h), tbl_hdr)
            for h in ["ملاحظة تشغيلية", "النتيجة", "المؤشر", "المجال"]
        ]
        if is_ar
        else [
            Paragraph(h, tbl_hdr)
            for h in ["Domain", "Key Metric", "Result", "Operational Assessment"]
        ]
    )
    kpi_data = [kpi_headers]
    for row in kpi_rows:
        cells = list(reversed(row)) if is_ar else list(row)
        kpi_data.append(
            [
                Paragraph(fmt(cells[i]), tbl_cell_ctr if i in (1, 2) else tbl_cell)
                for i in range(4)
            ]
        )

    kpi_widths = (
        [3.1 * inch, 1.2 * inch, 1.6 * inch, 1.6 * inch]
        if is_ar
        else [1.6 * inch, 1.6 * inch, 1.2 * inch, 3.1 * inch]
    )
    kpi_table = Table(kpi_data, colWidths=kpi_widths, repeatRows=1)
    kpi_table.setStyle(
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
    story.append(kpi_table)
    story.append(Spacer(1, 8))

    # Section 2: Category Table
    story.append(
        Paragraph(
            (
                fmt("2. توزيع القطيع النشط المشمول بالعليقة (161 رأس)")
                if is_ar
                else "2. Live Active/Healthy Ration-Eligible Breakdown (161 Head)"
            ),
            h1_style,
        )
    )
    cat_rows = CATEGORY_ROWS_AR if is_ar else CATEGORY_ROWS_EN
    cat_headers = (
        [
            Paragraph(fmt(h), tbl_hdr)
            for h in ["الحالة في العليقة", "العدد الحي", "الفئة"]
        ]
        if is_ar
        else [
            Paragraph(h, tbl_hdr)
            for h in ["Category", "Live Headcount", "Ration Status"]
        ]
    )
    cat_data = [cat_headers]
    for row in cat_rows:
        cells = list(reversed(row)) if is_ar else list(row)
        cat_data.append(
            [
                Paragraph(
                    fmt(cells[i]),
                    (
                        tbl_cell_ctr
                        if (i == 1 or (not is_ar and i == 2) or (is_ar and i == 0))
                        else tbl_cell
                    ),
                )
                for i in range(3)
            ]
        )
    cat_widths = (
        [2.7 * inch, 1.8 * inch, 3.0 * inch]
        if is_ar
        else [3.0 * inch, 1.8 * inch, 2.7 * inch]
    )
    cat_table = Table(cat_data, colWidths=cat_widths, repeatRows=1)
    cat_table.setStyle(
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
    story.append(cat_table)

    def make_canvas(*args, **kwargs):
        return NumberedCanvas(*args, is_arabic=is_ar, font_name=font_name, **kwargs)

    doc.build(story, canvasmaker=make_canvas)
    print(f"Successfully generated PDF document: {filename}")


if __name__ == "__main__":
    # Generate English editions
    create_report_1_docx(lang="en")
    create_report_1_pdf(lang="en")

    # Generate Arabic RTL editions
    create_report_1_docx(lang="ar")
    create_report_1_pdf(lang="ar")
