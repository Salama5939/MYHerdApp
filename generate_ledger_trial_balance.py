import os
import tomllib
from datetime import datetime
import pandas as pd
import psycopg2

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
    PageBreak,
)
from reportlab.pdfgen import canvas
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
    if not text or not ARABIC_LIBS_OK:
        return str(text)
    if arabic_reshaper is None or get_display is None:
        return str(text)
    return str(get_display(arabic_reshaper.reshape(str(text))))


def register_arabic_font() -> str:
    for path in [
        "NotoNaskhArabic-Regular.ttf",
        "Cairo-Regular.ttf",
        "Amiri-Regular.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\tahoma.ttf",
    ]:
        if os.path.exists(path):
            if "ArabicFont" not in pdfmetrics.getRegisteredFontNames():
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
        raise ValueError("Database connection string not found in secrets.toml")
    return psycopg2.connect(db_url)


class FooterCanvas(canvas.Canvas):
    def __init__(
        self, *args, is_arabic=False, font_name="Helvetica", as_of="", **kwargs
    ):
        super().__init__(*args, **kwargs)
        self._pages = []
        self._is_arabic = is_arabic
        self._font_name = font_name
        self._as_of = as_of

    def showPage(self):
        self._pages.append(dict(self.__dict__))
        self._startPage()  # type: ignore[attr-defined]

    def save(self):
        total = len(self._pages)
        for state in self._pages:
            self.__dict__.update(state)
            self.saveState()
            fn = self._font_name if self._is_arabic else "Helvetica"
            self.setFont(fn, 7.5)
            self.setFillColor(colors.HexColor("#4A5568"))
            self.setStrokeColor(colors.HexColor("#CBD5E0"))
            self.line(30, 30, 8.5 * inch - 30, 30)
            pnum = getattr(self, "_pageNumber", 1)
            if self._is_arabic:
                self.drawString(30, 18, ar(f"صفحة {pnum} من {total}"))
                self.drawRightString(
                    8.5 * inch - 30,
                    18,
                    ar(f"ميزان المراجعة ودفتر الأستاذ - ج.م | {self._as_of}"),
                )
            else:
                self.drawString(
                    30,
                    18,
                    f"General Ledger & Trial Balance (EGP) | As of: {self._as_of}",
                )
                self.drawRightString(8.5 * inch - 30, 18, f"Page {pnum} of {total}")
            self.restoreState()
            super().showPage()
        super().save()


def fetch_ledger_data():
    conn = get_db_connection()
    try:
        df_tx = pd.read_sql(
            "SELECT * FROM financial_transactions ORDER BY date, tx_id;",
            conn,  # type: ignore[arg-type]
        )
        df_coa = pd.read_sql(
            "SELECT * FROM chart_of_accounts ORDER BY account_code;",
            conn,  # type: ignore[arg-type]
        )
    finally:
        conn.close()

    df_tx["amount"] = pd.to_numeric(df_tx["amount"], errors="coerce").fillna(0.0)
    df_tx["tx_flow_u"] = df_tx["tx_flow"].astype(str).str.upper().str.strip()
    df_tx["debit"] = df_tx.apply(
        lambda r: r["amount"] if r["tx_flow_u"] == "DEBIT" else 0.0, axis=1
    )
    df_tx["credit"] = df_tx.apply(
        lambda r: r["amount"] if r["tx_flow_u"] == "CREDIT" else 0.0, axis=1
    )
    df_tx["batch_clean"] = (
        df_tx["batch_id_tag"].fillna("UNASSIGNED").astype(str).str.strip()
    )

    # Trial Balance grouped by account_code
    tb = df_tx.groupby("account_code", as_index=False).agg(
        total_debit=("debit", "sum"),
        total_credit=("credit", "sum"),
        tx_count=("tx_id", "count"),
    )
    tb = df_coa.merge(tb, on="account_code", how="left")
    tb[["total_debit", "total_credit", "tx_count"]] = tb[
        ["total_debit", "total_credit", "tx_count"]
    ].fillna(0)
    tb["net_dr_minus_cr"] = tb["total_debit"] - tb["total_credit"]

    # Batch variance check
    batches = df_tx.groupby(["date", "batch_clean"], as_index=False).agg(
        line_count=("tx_id", "count"),
        total_debit=("debit", "sum"),
        total_credit=("credit", "sum"),
    )
    batches["variance"] = batches["total_debit"] - batches["total_credit"]
    imbalanced_batches = batches[batches["variance"].abs() > 0.005].copy()

    # Cash 1010 audit
    cash_df = df_tx[df_tx["account_code"] == 1010].copy()

    totals = {
        "debit": float(df_tx["debit"].sum()),
        "credit": float(df_tx["credit"].sum()),
        "variance": float(df_tx["debit"].sum() - df_tx["credit"].sum()),
        "cash_dr": float(cash_df["debit"].sum()),
        "cash_cr": float(cash_df["credit"].sum()),
        "cash_net": float(cash_df["debit"].sum() - cash_df["credit"].sum()),
        "imbalanced_count": len(imbalanced_batches),
    }
    return df_tx, tb, cash_df, imbalanced_batches, totals


def export_excel(
    df_tx, tb, cash_df, imbalanced_batches, path="Ledger_Trial_Balance_EGP.xlsx"
):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        tb.to_excel(writer, sheet_name="Trial Balance", index=False)
        cash_df.to_excel(writer, sheet_name="Cash 1010 Audit", index=False)
        imbalanced_batches.to_excel(
            writer, sheet_name="Batch Variance Check", index=False
        )
        df_tx.to_excel(writer, sheet_name="Full General Ledger", index=False)
    print(f"✅ Excel Workbook generated: {path}")


def append_live_explanation_page(story, tb, totals, is_ar, as_of, styles):
    """Appends Page 2: Plain-language Live Explanation Report driven by live Supabase data."""
    T = ar if is_ar else (lambda s: str(s))
    title_st = styles["title"]
    sub_st = styles["sub"]
    h2_st = styles["h2"]
    body_st = styles["body"]
    th_st = styles["th"]
    tc_st = styles["tc"]
    tcc_st = styles["tcc"]

    story.append(PageBreak())
    story.append(
        Paragraph(
            T(
                "الشرح المبسط لتقرير ميزان المراجعة ودفتر الأستاذ"
                if is_ar
                else "Plain-Language Guide: Live Ledger Explanation"
            ),
            title_st,
        )
    )
    story.append(
        Paragraph(
            T(
                f"ملخص تلقائي لغير المحاسبين | جميع القيم بالجنيه المصري - ج.م | التاريخ: {as_of}"
                if is_ar
                else f"Auto-Generated Non-Accountant Summary | All Values in EGP | As of: {as_of}"
            ),
            sub_st,
        )
    )
    story.append(
        HRFlowable(
            width="100%", thickness=1.4, color=colors.HexColor("#2B6CB0"), spaceAfter=6
        )
    )

    is_balanced = abs(totals["variance"]) < 0.005

    # Section A: What This Report Means Today
    story.append(
        Paragraph(
            T(
                "1. ما معنى هذا التقرير اليوم؟"
                if is_ar
                else "1. What This Report Means Today"
            ),
            h2_st,
        )
    )
    if is_ar:
        meaning_txt = f"هذا التقرير هو فحص سلامة لحسابات مزرعة جليلة حتى تاريخ {as_of}. " + (
            f"الدفاتر حالياً متوازنة تماماً (الفرق 0.00) بإجمالي {totals['debit']:,.2f} ج.م مدين ودائن، ولا توجد أي دفعات ناقصة."
            if is_balanced
            else f"تنبيه: يوجد فرق غير متوازن قدره {totals['variance']:,.2f} ج.م وعدد الدفعات غير المتوازنة {totals['imbalanced_count']}."
        )
    else:
        meaning_txt = (
            f"This report is a live health check of Jalila's Farm accounts as of {as_of}. "
            + (
                f"Your books are fully BALANCED (0.00 variance) at {totals['debit']:,.2f} EGP on both Debit and Credit sides, with 0 imbalanced batches."
                if is_balanced
                else f"Alert: The ledger has an out-of-balance variance of {totals['variance']:,.2f} EGP across {totals['imbalanced_count']} imbalanced batch(es)."
            )
        )
    story.append(Paragraph(T(meaning_txt), body_st))

    # Section B: Simple Meaning of Debit & Credit
    story.append(
        Paragraph(
            T(
                "2. معنى المدين والدائن ببساطة"
                if is_ar
                else "2. Simple Meaning of Debit & Credit"
            ),
            h2_st,
        )
    )
    dc_txt = (
        "• المدين: فلوس دخلت الخزنة أو أشياء اشتريناها/صرفنا عليها (مثل الأعلاف والعمالة والأغنام).\n"
        "• الدائن: فلوس خرجت من الخزنة أو مصدر للفلوس (مثل رأس المال أو إيرادات المبيعات).\n"
        "• القاعدة: كل عملية لها طرفان متساويان، لذا يجب أن يتساوى إجمالي المدين مع إجمالي الدائن."
        if is_ar
        else "• Debit: Money coming in, or assets/expenses we paid for (e.g., feed, labor, livestock).\n"
        "• Credit: Money going out, or sources of money (e.g., owner capital, sales revenue).\n"
        "• Rule: Every transaction has two equal sides, so Total Debit must always equal Total Credit."
    )
    for line in dc_txt.split("\n"):
        story.append(Paragraph(T(line), body_st))

    # Section C: Cash 1010 Check
    story.append(
        Paragraph(
            T(
                "3. فحص حساب النقدية - 1010"
                if is_ar
                else "3. Cash Account (1010) Check"
            ),
            h2_st,
        )
    )
    cap_row = tb[tb["account_code"] == 3010]
    cap_val = float(cap_row["total_credit"].sum()) if not cap_row.empty else 0.0
    if totals["cash_net"] < 0:
        cash_txt = (
            f"صافي حساب النقدية بالسالب ({totals['cash_net']:,.2f} ج.م): "
            f"المصروفات المسجلة ({totals['cash_cr']:,.2f} ج.م) أكبر من الوارد ({totals['cash_dr']:,.2f} ج.م). "
            f"في الواقع لا يمكن للخزنة أن تكون بالسالب؛ السبب المعتاد هو ضخ أموال شخصية لم تُسجّل بعد في رأس المال "
            f"(المسجل حالياً في حساب 3010 هو {cap_val:,.2f} ج.م)."
            if is_ar
            else f"Cash (1010) shows a negative net balance ({totals['cash_net']:,.2f} EGP): "
            f"recorded outflows ({totals['cash_cr']:,.2f} EGP) exceed inflows ({totals['cash_dr']:,.2f} EGP). "
            f"A real cash box cannot go below zero—this usually means owner-funded cash outlays haven't been logged "
            f"as additional capital yet (Account 3010 currently shows {cap_val:,.2f} EGP)."
        )
        box_bg = "#FFF5F5"
    else:
        cash_txt = (
            f"حساب النقدية سليم وموجب: صافي الرصيد المتاح ({totals['cash_net']:,.2f} ج.م) "
            f"بإجمالي وارد {totals['cash_dr']:,.2f} ج.م مقابل منصرف {totals['cash_cr']:,.2f} ج.م."
            if is_ar
            else f"Cash (1010) is healthy and positive: net balance is {totals['cash_net']:,.2f} EGP "
            f"(inflows {totals['cash_dr']:,.2f} EGP vs. outflows {totals['cash_cr']:,.2f} EGP)."
        )
        box_bg = "#E6FFFA"
    t_cash = Table([[Paragraph(T(cash_txt), body_st)]], colWidths=[552])
    t_cash.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(box_bg)),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E0")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.extend([t_cash, Spacer(1, 5)])

    # Section D: 4 Simple Groups (Live Rollup)
    story.append(
        Paragraph(
            T(
                "4. أين ذهبت الفلوس ومن أين جاءت؟"
                if is_ar
                else "4. Where Did the Money Come From & Go?"
            ),
            h2_st,
        )
    )
    grp_hdr = (
        ["المبلغ (ج.م)", "التفاصيل", "المجموعة"]
        if is_ar
        else ["Group", "Details / Key Accounts", "Total (EGP)"]
    )
    grp_rows = [[Paragraph(T(h), th_st) for h in grp_hdr]]

    def sum_type(acct_type, side="net"):
        sub = tb[tb["account_type"].astype(str).str.lower() == acct_type.lower()]
        if side == "debit":
            return float(sub["total_debit"].sum())
        if side == "credit":
            return float(sub["total_credit"].sum())
        return float(sub["net_dr_minus_cr"].sum())

    bio_val = float(tb.loc[tb["account_code"] == 1200, "total_debit"].sum())
    sales_val = float(tb.loc[tb["account_code"] == 4010, "total_credit"].sum())
    exp_total = sum_type("Expense", "debit")

    exp_df = tb[tb["account_type"].astype(str).str.lower() == "expense"].sort_values(
        by="total_debit", ascending=False
    )
    top_exp = exp_df[exp_df["total_debit"] > 0].head(3)
    top_exp_str = ", ".join(
        [
            f"{r['account_name']} ({r['total_debit']:,.0f})"
            for _, r in top_exp.iterrows()
        ]
    )
    zero_exp = (
        exp_df[exp_df["total_debit"] == 0]["account_code"]
        .astype(int)
        .astype(str)
        .tolist()
    )
    zero_exp_note = (
        f" | بنود صفرية: {', '.join(zero_exp)}"
        if (is_ar and zero_exp)
        else (f" | Zero activity: {', '.join(zero_exp)}" if zero_exp else "")
    )

    summary_items = [
        (
            "Assets (1010, 1200)",
            f"Cash net: {totals['cash_net']:,.2f} | Biological Assets: {bio_val:,.2f}",
            f"{totals['cash_net'] + bio_val:,.2f}",
            "الأصول (النقدية والأغنام)",
            f"صافي النقدية: {totals['cash_net']:,.2f} | الأغنام: {bio_val:,.2f}",
            f"{totals['cash_net'] + bio_val:,.2f}",
        ),
        (
            "Owner's Capital (3010)",
            "Starting investment recorded in ledger.",
            f"{cap_val:,.2f}",
            "رأس المال (3010)",
            "الاستثمار المبدئي المسجل في النظام.",
            f"{cap_val:,.2f}",
        ),
        (
            "Revenue / Sales (4010)",
            f"Livestock sales revenue (4200 Births: 0.00 unless valued).",
            f"{sales_val:,.2f}",
            "الإيرادات والمبيعات (4010)",
            "إيرادات مبيعات الأغنام.",
            f"{sales_val:,.2f}",
        ),
        (
            "Total Expenses (5xxx)",
            f"Top: {top_exp_str}{zero_exp_note}",
            f"{exp_total:,.2f}",
            "إجمالي المصروفات (5xxx)",
            f"الأعلى: {top_exp_str}{zero_exp_note}",
            f"{exp_total:,.2f}",
        ),
    ]
    for it in summary_items:
        vals = [it[5], it[4], it[3]] if is_ar else [it[0], it[1], it[2]]
        grp_rows.append(
            [
                Paragraph(T(vals[0]), tcc_st if is_ar else tc_st),
                Paragraph(T(vals[1]), tc_st),
                Paragraph(T(vals[2]), tc_st if is_ar else tcc_st),
            ]
        )

    t_grp = Table(
        grp_rows, colWidths=[110, 312, 130] if is_ar else [130, 312, 110], repeatRows=1
    )
    t_grp.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F497D")),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#CBD5E0")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("PADDING", (0, 0), (-1, -1), 4),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.extend([t_grp, Spacer(1, 6)])

    # Section E: Bottom-Line Next Action
    story.append(
        Paragraph(
            T("5. الخلاصة والخطوة القادمة" if is_ar else "5. Bottom-Line Next Action"),
            h2_st,
        )
    )
    if is_balanced and totals["cash_net"] < 0:
        next_txt = (
            "الدفاتر سليمة تقنياً ومتوازنة (0.00). الخطوة العملية التالية: مراجعة النقدية السالبة "
            f"({totals['cash_net']:,.2f} ج.م) وتسجيل أي مبالغ شخصية أو رأس مال إضافي في حساب 3010."
            if is_ar
            else f"Your books are technically balanced (0.00). Next practical step: review negative Cash 1010 ({totals['cash_net']:,.2f} EGP) and post any unrecorded owner funding to Account 3010."
        )
    elif not is_balanced:
        next_txt = (
            f"يوجد فرق غير متوازن ({totals['variance']:,.2f} ج.م). راجع ورقة Batch Variance Check في ملف Excel قبل اتخاذ قرارات مالية."
            if is_ar
            else f"Resolve the {totals['variance']:,.2f} EGP imbalance using the Batch Variance Check sheet in Excel before making financial decisions."
        )
    else:
        next_txt = (
            "الدفاتر متوازنة وحساب النقدية موجب وسليم. يمكنك الاعتماد على التقرير للمراجعة الدورية."
            if is_ar
            else "Books are balanced and Cash (1010) is positive. Ready for routine operational review."
        )
    story.append(Paragraph(T(next_txt), body_st))


def build_pdf(tb, totals, imbalanced_batches, lang="en", as_of=""):
    is_ar = lang == "ar"
    fn = register_arabic_font() if is_ar else "Helvetica"
    fb = fn if is_ar else "Helvetica-Bold"
    T = ar if is_ar else (lambda s: str(s))
    align = 2 if is_ar else 0
    filename = f"Ledger_Trial_Balance_{lang.upper()}.pdf"

    doc = SimpleDocTemplate(
        filename,
        pagesize=letter,
        leftMargin=30,
        rightMargin=30,
        topMargin=28,
        bottomMargin=38,
    )
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle(
            "T",
            parent=base["Normal"],
            fontName=fb,
            fontSize=14.0,
            textColor=colors.HexColor("#1A365D"),
            alignment=align,
            spaceAfter=2,
        ),
        "sub": ParagraphStyle(
            "S",
            parent=base["Normal"],
            fontName=fn,
            fontSize=8.5,
            textColor=colors.HexColor("#4A5568"),
            alignment=align,
            spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "H2",
            parent=base["Normal"],
            fontName=fb,
            fontSize=10.5,
            textColor=colors.HexColor("#2B6CB0"),
            alignment=align,
            spaceBefore=7,
            spaceAfter=4,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "B",
            parent=base["Normal"],
            fontName=fn,
            fontSize=8.3,
            leading=12.5,
            textColor=colors.HexColor("#2D3748"),
            alignment=align,
            spaceAfter=4,
        ),
        "th": ParagraphStyle(
            "TH",
            parent=base["Normal"],
            fontName=fb,
            fontSize=8,
            textColor=colors.white,
            alignment=1,
        ),
        "tc": ParagraphStyle(
            "TC",
            parent=base["Normal"],
            fontName=fn,
            fontSize=7.8,
            textColor=colors.HexColor("#2D3748"),
            alignment=align,
        ),
        "tcc": ParagraphStyle(
            "TCC",
            parent=base["Normal"],
            fontName=fn,
            fontSize=7.8,
            textColor=colors.HexColor("#2D3748"),
            alignment=1,
        ),
    }

    status_txt = (
        (
            "متوازن - 0.00"
            if abs(totals["variance"]) < 0.005
            else f"غير متوازن - {totals['variance']:,.2f}"
        )
        if is_ar
        else (
            "BALANCED (0.00)"
            if abs(totals["variance"]) < 0.005
            else f"OUT OF BALANCE ({totals['variance']:,.2f})"
        )
    )
    banner_color = "#E6FFFA" if abs(totals["variance"]) < 0.005 else "#FFF5F5"

    # ---------------- PAGE 1: TECHNICAL AUDIT & TRIAL BALANCE ----------------
    story = [
        Paragraph(
            T(
                "مزرعة جليلة — ميزان المراجعة وتدقيق دفتر الأستاذ"
                if is_ar
                else "Jalila's Farm — General Ledger & Trial Balance"
            ),
            styles["title"],
        ),
        Paragraph(
            T(
                "تحليل مباشر من Supabase | جميع القيم بالجنيه المصري - ج.م"
                if is_ar
                else "Live Supabase Audit | All Values in Egyptian Pounds (EGP)"
            ),
            styles["sub"],
        ),
        HRFlowable(
            width="100%", thickness=1.4, color=colors.HexColor("#1F497D"), spaceAfter=6
        ),
    ]

    banner = [
        [
            Paragraph(
                T(
                    f"إجمالي المدين: {totals['debit']:,.2f}"
                    if is_ar
                    else f"Total Debit: {totals['debit']:,.2f} EGP"
                ),
                styles["tcc"],
            ),
            Paragraph(
                T(
                    f"إجمالي الدائن: {totals['credit']:,.2f}"
                    if is_ar
                    else f"Total Credit: {totals['credit']:,.2f} EGP"
                ),
                styles["tcc"],
            ),
            Paragraph(
                T(f"الحالة: {status_txt}" if is_ar else f"Status: {status_txt}"),
                styles["tcc"],
            ),
        ]
    ]
    t_banner = Table(banner, colWidths=[184, 184, 184])
    t_banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(banner_color)),
                ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#CBD5E0")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend([t_banner, Spacer(1, 6)])

    story.append(
        Paragraph(
            T(
                "1. تدقيق حساب النقدية - 1010 وفحص الدفعات"
                if is_ar
                else "1. Cash (1010) Audit & Batch Variance Gate"
            ),
            styles["h2"],
        )
    )
    chk_hdr = (
        ["الملاحظة", "القيمة - ج.م", "البند"]
        if is_ar
        else ["Audit Check", "Value (EGP)", "Observation"]
    )
    chk_rows = [[Paragraph(T(h), styles["th"]) for h in chk_hdr]]
    checks = [
        (
            "Cash (1010) Net Balance",
            f"{totals['cash_net']:,.2f}",
            (
                "Credit balance indicates missing opening capital/funding."
                if totals["cash_net"] < 0
                else "Normal debit balance."
            ),
            "صافي حساب النقدية - 1010",
            f"{totals['cash_net']:,.2f}",
            (
                "رصيد دائن يشير لنقص قيود رأس المال الافتتاحي."
                if totals["cash_net"] < 0
                else "رصيد مدين طبيعي."
            ),
        ),
        (
            "Imbalanced Batches",
            str(totals["imbalanced_count"]),
            (
                "All batches sum to 0.00."
                if totals["imbalanced_count"] == 0
                else "Review Batch Variance Check sheet in Excel."
            ),
            "الدفعات غير المتوازنة",
            str(totals["imbalanced_count"]),
            (
                "جميع الدفعات متوازنة."
                if totals["imbalanced_count"] == 0
                else "راجع ورقة فحص الدفعات في ملف Excel."
            ),
        ),
    ]
    for c in checks:
        vals = [c[5], c[4], c[3]] if is_ar else [c[0], c[1], c[2]]
        chk_rows.append(
            [
                Paragraph(T(vals[0]), styles["tc"]),
                Paragraph(T(vals[1]), styles["tcc"]),
                Paragraph(T(vals[2]), styles["tc"]),
            ]
        )
    t_chk = Table(
        chk_rows, colWidths=[252, 120, 180] if is_ar else [180, 120, 252], repeatRows=1
    )
    t_chk.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B6CB0")),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#CBD5E0")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("PADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.extend([t_chk, Spacer(1, 6)])

    story.append(
        Paragraph(
            T(
                "2. ميزان المراجعة حسب دليل الحسابات"
                if is_ar
                else "2. Trial Balance by Chart of Accounts"
            ),
            styles["h2"],
        )
    )
    tb_hdr = (
        ["صافي مدين-دائن", "إجمالي الدائن", "إجمالي المدين", "اسم الحساب", "الكود"]
        if is_ar
        else ["Code", "Account Name", "Total Debit", "Total Credit", "Net (Dr−Cr)"]
    )
    tb_rows = [[Paragraph(T(h), styles["th"]) for h in tb_hdr]]
    for _, r in tb.iterrows():
        code = str(int(r["account_code"]))
        name = str(r.get("account_name", ""))
        dr = f"{r['total_debit']:,.2f}"
        cr = f"{r['total_credit']:,.2f}"
        net = f"{r['net_dr_minus_cr']:,.2f}"
        vals = [net, cr, dr, name, code] if is_ar else [code, name, dr, cr, net]
        tb_rows.append(
            [
                Paragraph(
                    T(v), styles["tcc"] if i != (3 if is_ar else 1) else styles["tc"]
                )
                for i, v in enumerate(vals)
            ]
        )
    t_tb = Table(
        tb_rows,
        colWidths=[96, 96, 96, 204, 60] if is_ar else [60, 204, 96, 96, 96],
        repeatRows=1,
    )
    t_tb.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F497D")),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#CBD5E0")),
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
    story.append(t_tb)

    # ---------------- PAGE 2: LIVE EXPLANATION REPORT ----------------
    append_live_explanation_page(story, tb, totals, is_ar, as_of, styles)

    doc.build(
        story,
        canvasmaker=lambda *a, **k: FooterCanvas(
            *a, is_arabic=is_ar, font_name=fn, as_of=as_of, **k
        ),
    )
    print(f"✅ PDF generated (with Page 2 Live Explanation): {filename}")


def main():
    as_of = datetime.now().strftime("%Y-%m-%d")
    df_tx, tb, cash_df, imbalanced_batches, totals = fetch_ledger_data()
    export_excel(df_tx, tb, cash_df, imbalanced_batches)
    build_pdf(tb, totals, imbalanced_batches, lang="en", as_of=as_of)
    build_pdf(tb, totals, imbalanced_batches, lang="ar", as_of=as_of)
    print(
        f"\n🎉 Done! Variance = {totals['variance']:,.2f} EGP | Imbalanced batches = {totals['imbalanced_count']}"
    )


if __name__ == "__main__":
    main()
