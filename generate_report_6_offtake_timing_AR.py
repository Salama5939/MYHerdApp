import os
import tomllib
import time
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
    arabic_reshaper = None
    get_display = None
    ARABIC_LIBS_OK = False


def ar(text: str) -> str:
    if not text or not ARABIC_LIBS_OK or arabic_reshaper is None or get_display is None:
        return str(text)

    rendered = get_display(arabic_reshaper.reshape(str(text)))
    if isinstance(rendered, bytes):
        return rendered.decode("utf-8")
    return str(rendered)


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


def generate_timing_report_ar():
    print("جاري الاتصال بقاعدة بيانات Supabase الحية لتحسين توقيت البيع...")
    conn = get_db_connection()
    try:
        df = pd.read_sql("SELECT * FROM view_offtake_timing_optimization;", conn)
    finally:
        conn.close()

    if df.empty:
        print("تنبيه: لا توجد بيانات في view_offtake_timing_optimization.")
        return

    num_cols = [
        "days_on_feed",
        "start_weight",
        "end_weight",
        "total_gain_kg",
        "adg_grams_per_day",
        "feed_cost_per_kg_gain",
    ]
    for col in num_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    avg_days = float(df["days_on_feed"].mean())
    avg_adg = float(df["adg_grams_per_day"].mean())
    avg_gain = float(df["total_gain_kg"].mean())
    avg_cost_gain = float(df["feed_cost_per_kg_gain"].mean())

    base_filename = "Report_6_Offtake_Timing_Calculator_AR.pdf"
    pdf_filename = base_filename
    try:
        with open(pdf_filename, "ab"):
            pass
    except PermissionError:
        pdf_filename = f"Report_6_Offtake_Timing_Calculator_AR_{int(time.time())}.pdf"

    font_name = register_arabic_font()

    doc = SimpleDocTemplate(
        pdf_filename,
        pagesize=letter,
        rightMargin=30,
        leftMargin=30,
        topMargin=26,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleAR",
        parent=styles["Title"],
        fontName=font_name,
        fontSize=15,
        textColor=colors.HexColor("#1A365D"),
        alignment=1,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "SubtitleAR",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9,
        textColor=colors.HexColor("#4A5568"),
        alignment=1,
        spaceAfter=8,
    )
    heading_style = ParagraphStyle(
        "H2AR",
        parent=styles["Heading2"],
        fontName=font_name,
        fontSize=11,
        textColor=colors.HexColor("#2B6CB0"),
        alignment=2,
        spaceAfter=4,
        spaceBefore=6,
        keepWithNext=True,  # Prevents orphaned Section 2 heading
    )
    sub_heading_style = ParagraphStyle(
        "H3AR",
        parent=styles["Heading3"],
        fontName=font_name,
        fontSize=9.5,
        textColor=colors.HexColor("#1A365D"),
        alignment=2,
        spaceBefore=4,
        spaceAfter=2,
        keepWithNext=True,  # Keeps status title attached to its table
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
        fontSize=8,
        textColor=colors.white,
        alignment=1,
    )
    tc_style = ParagraphStyle(
        "TCAR",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=7.8,
        textColor=colors.HexColor("#2D3748"),
        alignment=1,
    )
    tc_ctr = ParagraphStyle(
        "TCCAR",
        parent=tc_style,
        alignment=1,
    )
    subtotal_style = ParagraphStyle(
        "SubTotAR",
        parent=tc_style,
        textColor=colors.HexColor("#1A365D"),
        alignment=1,
    )

    story = [
        Paragraph(
            ar(
                "مزرعة جليلة — التقرير الاستراتيجي رقم 6: حاسبة نقطة التعادل والتوقيت الأمثل للبيع"
            ),
            title_style,
        ),
        Paragraph(
            ar(
                "تحليل مباشر من Supabase (ج.م) | سرعة النمو، أيام التغذية، ونافذة البيع المثلى"
            ),
            subtitle_style,
        ),
        HRFlowable(
            width="100%",
            thickness=1.5,
            color=colors.HexColor("#2B6CB0"),
            spaceAfter=8,
        ),
    ]

    # Section 1: KPI Summary
    story.append(Paragraph(ar("1. الملخص التنفيذي ومؤشرات سرعة النمو"), heading_style))
    story.append(
        Paragraph(
            ar(
                "يحدد هذا التقرير التوقيت الأمثل لخروج دفعات التسمين قبل تراجع الكفاءة الغذائية، وجميع التكاليف بالجنيه المصري (ج.م)."
            ),
            body_style,
        )
    )

    kpi_data = [
        [
            Paragraph(ar(h), th_style)
            for h in ["الدلالة التشغيلية", "المتوسط القياسي", "مؤشر الأداء"]
        ],
        [
            Paragraph(ar("المدة من دخول العلف حتى البيع"), tc_style),
            Paragraph(ar(f"{avg_days:.1f} يوم"), tc_style),
            Paragraph(ar("متوسط أيام التغذية (DOF)"), tc_style),
        ],
        [
            Paragraph(ar("معدل الزيادة اليومية في الوزن"), tc_style),
            Paragraph(ar(f"{avg_adg:.1f} جم / يوم"), tc_style),
            Paragraph(ar("متوسط الزيادة اليومية (ADG)"), tc_style),
        ],
        [
            Paragraph(ar("صافي الوزن المكتسب في الدورة"), tc_style),
            Paragraph(ar(f"{avg_gain:.1f} كجم / رأس"), tc_style),
            Paragraph(ar("متوسط إجمالي الزيادة"), tc_style),
        ],
        [
            Paragraph(ar("تكلفة العلف المباشرة لكل كجم زيادة"), tc_style),
            Paragraph(ar(f"{avg_cost_gain:,.2f} ج.م / كجم"), tc_style),
            Paragraph(ar("متوسط تكلفة الكجم المكتسب"), tc_style),
        ],
    ]
    t1 = Table(kpi_data, colWidths=[230, 140, 170], repeatRows=1)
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

    # Section 2: Segregated Status by Status
    story.append(
        Paragraph(
            ar("2. تفصيل سرعة النمو لجميع سجلات التسمين (مقسم حسب الحالة)"),
            heading_style,
        )
    )

    df_grouped = df.copy()
    df_grouped["status_clean"] = (
        df_grouped["status"]
        .fillna("غير محدد (Unspecified)")
        .astype(str)
        .str.strip()
        .replace("", "غير محدد (Unspecified)")
    )

    status_order = df_grouped["status_clean"].value_counts().index.tolist()
    col_widths = [95, 72, 52, 62, 62, 50, 72, 55]
    headers_ar = [
        "تكلفة/كجم (ج.م)",
        "الزيادة اليومية",
        "الزيادة",
        "الوزن النهائي",
        "وزن البداية",
        "أيام التغذية",
        "الحالة",
        "رقم البطاقة",
    ]

    for status_name in status_order:
        grp = df_grouped[df_grouped["status_clean"] == status_name].sort_values(
            by="tag_no", ascending=True
        )
        story.append(
            Paragraph(ar(f"الحالة: {status_name} ({len(grp)} رأس)"), sub_heading_style)
        )

        group_rows = [[Paragraph(ar(h), th_style) for h in headers_ar]]
        for _, row in grp.iterrows():
            cost_val = (
                f"{row['feed_cost_per_kg_gain']:,.2f}"
                if pd.notna(row["feed_cost_per_kg_gain"])
                else "-"
            )
            adg_val = (
                f"{row['adg_grams_per_day']:.1f}"
                if pd.notna(row["adg_grams_per_day"])
                else "-"
            )
            gain_val = (
                f"{row['total_gain_kg']:.1f}" if pd.notna(row["total_gain_kg"]) else "-"
            )
            end_val = f"{row['end_weight']:.1f}" if pd.notna(row["end_weight"]) else "-"
            start_val = (
                f"{row['start_weight']:.1f}" if pd.notna(row["start_weight"]) else "-"
            )
            dof_val = (
                f"{int(row['days_on_feed'])}" if pd.notna(row["days_on_feed"]) else "-"
            )

            group_rows.append(
                [
                    Paragraph(ar(cost_val), tc_ctr),
                    Paragraph(ar(adg_val), tc_ctr),
                    Paragraph(ar(gain_val), tc_ctr),
                    Paragraph(ar(end_val), tc_ctr),
                    Paragraph(ar(start_val), tc_ctr),
                    Paragraph(ar(dof_val), tc_ctr),
                    Paragraph(ar(status_name), tc_ctr),
                    Paragraph(ar(str(row["tag_no"])), tc_ctr),
                ]
            )

        # Group average / subtotal row
        grp_cost = grp["feed_cost_per_kg_gain"].mean()
        grp_adg = grp["adg_grams_per_day"].mean()
        grp_gain = grp["total_gain_kg"].mean()
        grp_end = grp["end_weight"].mean()
        grp_start = grp["start_weight"].mean()
        grp_dof = grp["days_on_feed"].mean()

        group_rows.append(
            [
                Paragraph(
                    ar(f"{grp_cost:,.2f}" if pd.notna(grp_cost) else "-"),
                    subtotal_style,
                ),
                Paragraph(
                    ar(f"{grp_adg:.1f}" if pd.notna(grp_adg) else "-"), subtotal_style
                ),
                Paragraph(
                    ar(f"{grp_gain:.1f}" if pd.notna(grp_gain) else "-"), subtotal_style
                ),
                Paragraph(
                    ar(f"{grp_end:.1f}" if pd.notna(grp_end) else "-"), subtotal_style
                ),
                Paragraph(
                    ar(f"{grp_start:.1f}" if pd.notna(grp_start) else "-"),
                    subtotal_style,
                ),
                Paragraph(
                    ar(f"{grp_dof:.1f}" if pd.notna(grp_dof) else "-"), subtotal_style
                ),
                Paragraph(ar("متوسط المجموعة"), subtotal_style),
                Paragraph(ar(f"{len(grp)}"), subtotal_style),
            ]
        )

        t_grp = Table(group_rows, colWidths=col_widths, repeatRows=1)
        t_grp.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B6CB0")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -2),
                        [colors.white, colors.HexColor("#F7FAFC")],
                    ),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#EDF2F7")),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        story.append(t_grp)
        story.append(Spacer(1, 6))

    # Section 3: Strategic Recommendations
    story.append(Paragraph(ar("3. توصيات توقيت البيع الاستراتيجية"), heading_style))
    story.append(
        Paragraph(
            ar(
                "• نافذة التسمين المستهدفة: تقييم البيع بين 90 و110 أيام تغذية قبل تسطح كفاءة التحويل."
            ),
            body_style,
        )
    )
    story.append(
        Paragraph(
            ar(
                "• مراجعة الشذوذ الوزني: فحص سجلات weight_logs في صفحة 6 قبل إغلاق الدفعات."
            ),
            body_style,
        )
    )
    story.append(
        Paragraph(
            ar(
                "• مطابقة أسعار العلف: إبقاء خطط صفحة 5 متوافقة مع أسعار feed_ingredients (الشعير مثبت عند 19.00 ج.م/كجم)."
            ),
            body_style,
        )
    )

    doc.build(story)
    print(f"تم إنشاء التقرير العربي بنجاح: {pdf_filename}")


if __name__ == "__main__":
    generate_timing_report_ar()
