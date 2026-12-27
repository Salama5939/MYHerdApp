import os
import tomllib
import pandas as pd
import psycopg2
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

try:
    import arabic_reshaper
    from bidi.algorithm import get_display

    ARABIC_LIBS_OK = True
except ImportError:
    ARABIC_LIBS_OK = False


def ar(text: str) -> str:
    if not text or not ARABIC_LIBS_OK:
        return str(text)
    return get_display(arabic_reshaper.reshape(str(text)))


def register_arabic_font() -> str:
    candidates = [
        "NotoNaskhArabic-Regular.ttf",
        "Cairo-Regular.ttf",
        "Amiri-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\tahoma.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            pdfmetrics.registerFont(TTFont("ArabicFont", path))
            return "ArabicFont"
    return "Helvetica"


def get_db_connection():
    secrets_path = os.path.join(".streamlit", "secrets.toml")
    if not os.path.exists(secrets_path):
        secrets_path = os.path.join("..", ".streamlit", "secrets.toml")

    with open(secrets_path, "rb") as f:
        secrets = tomllib.load(f)

    db_url = secrets.get("FINANCE_DB_URL") or secrets.get("CONNECTION_STRING")
    if not db_url:
        raise ValueError(
            "لم يتم العثور على سلسلة الاتصال بقاعدة البيانات في secrets.toml"
        )
    return psycopg2.connect(db_url)


def normalize_category_ar(val) -> str:
    text = str(val).strip() if pd.notna(val) else ""
    mapping = {
        "Ewe": "نعاج (Ewes)",
        "Ewes": "نعاج (Ewes)",
        "Pregnant": "حامل (Pregnant)",
        "Fattening": "تسمين (Fattening)",
        "Permanent Sire": "كبش رئيسي (Sire)",
        "(Small) (Female)": "صغير - أنثى",
        "(Small) - (Female)": "صغير - أنثى",
        "(Small) (Male)": "صغير - ذكر",
        "(Small) - (Male)": "صغير - ذكر",
    }
    return mapping.get(text, text)


def generate_reproduction_report_ar():
    print("جاري الاتصال بقاعدة بيانات Supabase الحية لتقرير الإنجاب والنفوق...")
    conn = get_db_connection()
    try:
        df_herd = pd.read_sql("SELECT * FROM herd;", conn)
        df_births = pd.read_sql("SELECT * FROM birth_records;", conn)
        df_audit = pd.read_sql("SELECT * FROM view_reproductive_mortality_audit;", conn)
    finally:
        conn.close()

    df_herd["category_norm"] = (
        df_herd["category"].apply(normalize_category_ar)
        if (not df_herd.empty and "category" in df_herd.columns)
        else ""
    )
    if not df_births.empty and "lambs_count" in df_births.columns:
        df_births["lambs_count"] = pd.to_numeric(
            df_births["lambs_count"], errors="coerce"
        ).fillna(0)

    total_head = len(df_herd)
    active_head = (
        int((df_herd["status"] == "Active/Healthy").sum())
        if "status" in df_herd.columns
        else 0
    )
    died_head = (
        int((df_herd["status"] == "Died").sum()) if "status" in df_herd.columns else 0
    )
    mortality_rate = (died_head / total_head * 100) if total_head > 0 else 0.0

    total_birth_events = len(df_births)
    total_lambs_born = int(df_births["lambs_count"].sum()) if not df_births.empty else 0
    breeding_ewes = int(
        df_herd["category_norm"].isin(["نعاج (Ewes)", "حامل (Pregnant)"]).sum()
    )
    pregnant_count = (
        int(
            (
                (df_herd["category_norm"] == "حامل (Pregnant)")
                & (df_herd["status"] == "Active/Healthy")
            ).sum()
        )
        if "status" in df_herd.columns
        else int((df_herd["category_norm"] == "حامل (Pregnant)").sum())
    )
    lambing_rate = (
        (total_lambs_born / breeding_ewes * 100) if breeding_ewes > 0 else 0.0
    )

    font_name = register_arabic_font()
    pdf_filename = "Report_5_Reproductive_Mortality_Dashboard_AR.pdf"
    doc = SimpleDocTemplate(
        pdf_filename,
        pagesize=letter,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36,
    )
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "TitleAR",
        parent=styles["Heading1"],
        fontName=font_name,
        fontSize=15,
        textColor=colors.HexColor("#1A365D"),
        alignment=2,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "SubAR",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9,
        textColor=colors.HexColor("#4A5568"),
        alignment=2,
        spaceAfter=10,
    )
    heading_style = ParagraphStyle(
        "H2AR",
        parent=styles["Heading2"],
        fontName=font_name,
        fontSize=11,
        textColor=colors.HexColor("#2B6CB0"),
        alignment=2,
        spaceAfter=6,
        spaceBefore=10,
    )
    body_style = ParagraphStyle(
        "BodyAR",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=8.5,
        textColor=colors.HexColor("#2D3748"),
        alignment=2,
        leading=13,
        spaceAfter=6,
    )
    th_style = ParagraphStyle(
        "THAR",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=8.5,
        textColor=colors.white,
        alignment=1,
    )
    tc_style = ParagraphStyle(
        "TCAR",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=8,
        textColor=colors.HexColor("#2D3748"),
        alignment=2,
    )
    tc_ctr = ParagraphStyle("TCCAR", parent=tc_style, alignment=1)

    story = [
        Paragraph(
            ar("مزرعة جليلة — التقرير الاستراتيجي رقم 5: لوحة الإنجاب ومعدلات النفوق"),
            title_style,
        ),
        Paragraph(
            ar(
                "تحليل مباشر من Supabase | توحيد الفئات، كفاءة الولادات، ومراجعة النفوق"
            ),
            subtitle_style,
        ),
        HRFlowable(
            width="100%", thickness=1.5, color=colors.HexColor("#2B6CB0"), spaceAfter=8
        ),
    ]

    story.append(
        Paragraph(ar("1. الملخص التنفيذي ومؤشرات الكفاءة الحيوية"), heading_style)
    )
    story.append(
        Paragraph(
            ar(
                f"يتابع هذا التقرير إنتاجية الأمهات ومعدلات النفوق عبر {total_head} سجل مسجل "
                f"({active_head} نشط/سليم) بعد توحيد مسميات الفئات."
            ),
            body_style,
        )
    )

    kpi_data = [
        [
            Paragraph(ar(h), th_style)
            for h in ["التقييم التشغيلي", "القيمة", "مؤشر الأداء"]
        ],
        [
            Paragraph(ar("المحرك الأساسي للقطيع بعد التوحيد"), tc_style),
            Paragraph(ar(f"{breeding_ewes} رأس"), tc_ctr),
            Paragraph(ar("إجمالي الأمهات (نعاج + حامل)"), tc_style),
        ],
        [
            Paragraph(ar("إمداد داخلي لدعم خط الإحلال"), tc_style),
            Paragraph(
                ar(f"{total_lambs_born} حمل ({total_birth_events} ولادة)"), tc_ctr
            ),
            Paragraph(ar("إجمالي الحملان المسجلة"), tc_style),
        ],
        [
            Paragraph(ar("نسبة الحملان بالنسبة للأمهات"), tc_style),
            Paragraph(ar(f"{lambing_rate:.1f}%"), tc_ctr),
            Paragraph(ar("معدل الولادات التقديري"), tc_style),
        ],
        [
            Paragraph(ar("مراجعة تواريخ الخروج في صفحة 6"), tc_style),
            Paragraph(ar(f"{mortality_rate:.2f}% ({died_head} نافق)"), tc_ctr),
            Paragraph(ar("معدل نفوق القطيع"), tc_style),
        ],
    ]
    t1 = Table(kpi_data, colWidths=[240, 130, 170], repeatRows=1)
    t1.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B6CB0")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(t1)
    story.append(Spacer(1, 8))

    story.append(Paragraph(ar("2. تفصيل حالة المخزون ومعدلات التسرب"), heading_style))
    audit_data = [
        [
            Paragraph(ar(h), th_style)
            for h in ["نسبة القطيع (%)", "العدد", "الحالة", "فئة الحيوان"]
        ]
    ]
    for _, row in df_audit.iterrows():
        pct = pd.to_numeric(row.get("percentage_of_total", 0), errors="coerce") or 0.0
        audit_data.append(
            [
                Paragraph(ar(f"{pct:.2f}%"), tc_ctr),
                Paragraph(ar(f"{row.get('headcount', 0)}"), tc_ctr),
                Paragraph(ar(str(row.get("animal_status", ""))), tc_ctr),
                Paragraph(
                    ar(normalize_category_ar(row.get("animal_category", ""))), tc_style
                ),
            ]
        )
    t2 = Table(audit_data, colWidths=[110, 100, 130, 160], repeatRows=1)
    t2.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B6CB0")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("PADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(t2)
    story.append(Spacer(1, 8))

    story.append(
        Paragraph(ar("3. توصيات الأمن الحيوي والإدارة الإنجابية"), heading_style)
    )
    story.append(
        Paragraph(
            ar(
                f"• فحص النفوق: النسبة الحالية {mortality_rate:.2f}% ({died_head} خسائر)؛ راجع تواريخ الخروج في صفحة 6 تبويب 1."
            ),
            body_style,
        )
    )
    story.append(
        Paragraph(
            ar(
                f"• التوسع الإنجابي: متابعة {pregnant_count} نعجة حاملة نشطة لتجهيز حظائر الولادة والفطام."
            ),
            body_style,
        )
    )
    story.append(
        Paragraph(
            ar(
                "• انضباط سجلات الولادة: مطابقة birth_records في صفحة 6 تبويب 2 مع أرقام البطاقات."
            ),
            body_style,
        )
    )

    doc.build(story)
    print(f"تم إنشاء التقرير العربي بنجاح: {pdf_filename}")


if __name__ == "__main__":
    generate_reproduction_report_ar()
