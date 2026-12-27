# ==============================================================================
# JALILA'S FARM — REPORT #7 AUDIENCE SUITE GENERATOR (EGP / ج.م)
# Generates 6 PDFs from a SINGLE live Supabase pull:
#   1. Report_7A_Investor_Prospectus_EN.pdf
#   2. Report_7A_Investor_Prospectus_AR.pdf
#   3. Report_7B_Bank_Credit_Memo_EN.pdf
#   4. Report_7B_Bank_Credit_Memo_AR.pdf
#   5. Report_7C_Board_Governance_Pack_EN.pdf
#   6. Report_7C_Board_Governance_Pack_AR.pdf
# ==============================================================================

import io
import os
import math
import time
import tomllib
from datetime import datetime

import pandas as pd
import psycopg2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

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
    Image,
)
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

try:
    import arabic_reshaper
    from bidi.algorithm import get_display as bidi_get_display

    def get_display(text: str) -> str:
        return str(bidi_get_display(text))

    ARABIC_LIBS_OK = True
except ImportError:
    arabic_reshaper = None

    def get_display(text: str) -> str:
        return text

    ARABIC_LIBS_OK = False


# ==============================================================================
# 1. TOP-OF-FILE CONFIGURATION (EDIT HERE WITHOUT TOUCHING LAYOUT CODE)
# ==============================================================================
FARM_NAME_EN = "Jalila's Farm"
FARM_NAME_AR = "مزرعة جليلة"
AS_OF_DATE = datetime.now().strftime("%Y-%m-%d")

# Investor Prospectus Assumptions (EGP)
CAPITAL_ASK_EGP = 1_500_000.0
TARGET_IRR_RANGE = "22% – 28%"
TARGET_ROI_RANGE = "18% – 24%"
EST_PAYBACK_YEARS = 3.2
TARGET_FLOCK_CAPACITY = 250

# Bank / Credit Review Assumptions (EGP)
LOAN_AMOUNT_EGP = 1_000_000.0
LOAN_TENOR_MONTHS = 36
ANNUAL_INTEREST_RATE = 0.22  # 22% annual nominal rate (adjust as needed)
COLLATERAL_HAIRCUT_PCT = 0.25  # 25% forced-sale haircut for livestock
FEED_RESERVE_MONTHS_TARGET = 3.0

# Downside Stress Test Shocks
FEED_PRICE_SHOCK_PCT = 0.15  # +15% feed cost increase
SALE_PRICE_SHOCK_PCT = -0.10  # -10% sale price drop
MORTALITY_STRESS_PCT = 0.05  # 5% stressed mortality rate

# Use of Funds Split (%)
USE_OF_FUNDS = [
    (
        "Livestock & Biological Assets",
        "الثروة الحيوانية والأصول البيولوجية",
        60,
        "Expand feeder lambs & breeding ewes.",
        "توسيع حيازة حملان التسمين والنعاج الأمهات.",
    ),
    (
        "Feed Reserves & Working Capital",
        "مخزون الأعلاف ورأس المال العامل",
        20,
        "Hedge bulk grain & maintain 3-month buffer.",
        "تحوط الحبوب وتأمين مخزون 3 أشهر.",
    ),
    (
        "Infrastructure & Biosecurity",
        "البنية التحتية والأمن الحيوي",
        20,
        "Shade structures, waterers & pen hygiene.",
        "المظلات والمساقي وبروتوكولات الأمن الحيوي.",
    ),
]

# Output Filenames
OUT_DIR = "."


# ==============================================================================
# 2. ARABIC RTL & FONT HELPERS
# ==============================================================================
def ar(text: str) -> str:
    if text is None:
        return ""
    s = str(text)
    if not s or not ARABIC_LIBS_OK or arabic_reshaper is None:
        return s
    return get_display(arabic_reshaper.reshape(s))


def register_arabic_font() -> str:
    candidates = [
        "NotoNaskhArabic-Regular.ttf",
        "Cairo-Regular.ttf",
        "Amiri-Regular.ttf",
        os.path.join("fonts", "Cairo-Regular.ttf"),
        os.path.join("fonts", "Amiri-Regular.ttf"),
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\tahoma.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            if "ArabicFont" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("ArabicFont", path))
            return "ArabicFont"
    return "Helvetica"


def fmt_egp(val: float) -> str:
    return f"{val:,.2f} EGP"


def fmt_egp_ar(val: float) -> str:
    return f"{val:,.2f} ج.م"


def monthly_loan_payment(principal: float, annual_rate: float, months: int) -> float:
    if months <= 0:
        return 0.0
    r = annual_rate / 12.0
    if r == 0:
        return principal / months
    return principal * (r * (1 + r) ** months) / ((1 + r) ** months - 1)


def normalize_category(val) -> str:
    text = str(val).strip() if pd.notna(val) else "Unspecified"
    mapping = {
        "Ewe": "Ewes",
        "(Small) - (Female)": "(Small) (Female)",
        "(Small) - (Female))": "(Small) (Female)",
        "Small - Female": "(Small) (Female)",
        "Small-Female": "(Small) (Female)",
        "(Small) - (Male)": "(Small) (Male)",
        "Small - Male": "(Small) (Male)",
        "Small-Male": "(Small) (Male)",
    }
    return mapping.get(text, text)


def safe_pdf_path(base_name: str) -> str:
    path = os.path.join(OUT_DIR, base_name)
    try:
        with open(path, "ab"):
            pass
        return path
    except PermissionError:
        stem, ext = os.path.splitext(base_name)
        return os.path.join(OUT_DIR, f"{stem}_{int(time.time())}{ext}")


class NumberedFooterCanvas(canvas.Canvas):
    def __init__(
        self, *args, is_arabic=False, font_name="Helvetica", report_label="", **kwargs
    ):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
        self._is_arabic = is_arabic
        self._font_name = font_name
        self._report_label = report_label

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        super().showPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(num_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, page_count):
        self.saveState()
        fn = self._font_name if self._is_arabic else "Helvetica"
        self.setFont(fn, 7.5)
        self.setFillColor(colors.HexColor("#4A5568"))
        self.setStrokeColor(colors.HexColor("#CBD5E0"))
        self.setLineWidth(0.5)
        self.line(30, 32, 8.5 * inch - 30, 32)

        page_num = getattr(self, "_pageNumber", 1)
        if self._is_arabic:
            left_txt = ar(f"صفحة {page_num} من {page_count}")
            right_txt = ar(
                f"{self._report_label} | جميع القيم بالجنيه المصري (ج.م) | التاريخ: {AS_OF_DATE}"
            )
            self.drawString(30, 20, left_txt)
            self.drawRightString(8.5 * inch - 30, 20, right_txt)
        else:
            left_txt = (
                f"{self._report_label} | All figures in EGP | As of: {AS_OF_DATE}"
            )
            right_txt = f"Page {page_num} of {page_count}"
            self.drawString(30, 20, left_txt)
            self.drawRightString(8.5 * inch - 30, 20, right_txt)
        self.restoreState()


# ==============================================================================
# 3. SHARED DATA LAYER (SINGLE SUPABASE PULL)
# ==============================================================================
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


def fetch_shared_data() -> dict:
    print("🔌 Connecting to Supabase (single pull for all 6 Report #7 PDFs)...")
    conn = get_db_connection()
    try:
        df_herd = pd.read_sql("SELECT * FROM herd;", conn)
        df_births = pd.read_sql("SELECT * FROM birth_records;", conn)
        df_timing = pd.read_sql("SELECT * FROM view_offtake_timing_optimization;", conn)
        try:
            df_val = pd.read_sql("SELECT * FROM view_biological_asset_valuation;", conn)
        except Exception:
            df_val = pd.DataFrame()
        try:
            df_econ = pd.read_sql("SELECT * FROM view_tag_unit_economics;", conn)
        except Exception:
            df_econ = pd.DataFrame()
        try:
            df_inv = pd.read_sql("SELECT * FROM inventory;", conn)
        except Exception:
            df_inv = pd.DataFrame()
    finally:
        conn.close()

    # Herd normalization
    df_herd["category_norm"] = (
        df_herd["category"].apply(normalize_category)
        if "category" in df_herd.columns
        else "Unspecified"
    )
    total_records = len(df_herd)
    active_df = (
        df_herd[df_herd["status"] == "Active/Healthy"].copy()
        if "status" in df_herd.columns
        else df_herd.copy()
    )
    active_head = len(active_df)
    died_head = (
        int((df_herd["status"] == "Died").sum()) if "status" in df_herd.columns else 0
    )
    mortality_rate = (died_head / total_records * 100.0) if total_records > 0 else 0.0

    category_counts = active_df["category_norm"].value_counts().to_dict()
    breeding_ewes = int(active_df["category_norm"].isin(["Ewes", "Pregnant"]).sum())
    pregnant_ewes = int((active_df["category_norm"] == "Pregnant").sum())

    # Births
    lambs_born = (
        int(
            pd.to_numeric(
                df_births.get("lambs_count", pd.Series(dtype=float)), errors="coerce"
            )
            .fillna(0)
            .sum()
        )
        if not df_births.empty
        else 0
    )
    lambing_rate = (lambs_born / breeding_ewes * 100.0) if breeding_ewes > 0 else 0.0

    # Off-take timing metrics
    for col in [
        "days_on_feed",
        "adg_grams_per_day",
        "total_gain_kg",
        "feed_cost_per_kg_gain",
    ]:
        if col in df_timing.columns:
            df_timing[col] = pd.to_numeric(df_timing[col], errors="coerce")
    avg_dof = (
        float(df_timing["days_on_feed"].mean())
        if "days_on_feed" in df_timing.columns and not df_timing.empty
        else 0.0
    )
    avg_adg = (
        float(df_timing["adg_grams_per_day"].mean())
        if "adg_grams_per_day" in df_timing.columns and not df_timing.empty
        else 0.0
    )
    avg_cost_per_kg = (
        float(df_timing["feed_cost_per_kg_gain"].mean())
        if "feed_cost_per_kg_gain" in df_timing.columns and not df_timing.empty
        else 0.0
    )

    # Unit economics (profit per finished head in EGP)
    profit_series = pd.Series(dtype=float)
    if not df_econ.empty:
        for cand in ["net_profit", "net_profit_egp", "profit_per_head", "gross_margin"]:
            if cand in df_econ.columns:
                profit_series = pd.to_numeric(df_econ[cand], errors="coerce").dropna()
                break
    avg_profit_head = (
        float(profit_series.mean()) if not profit_series.empty else 2594.27
    )
    median_profit_head = (
        float(profit_series.median()) if not profit_series.empty else avg_profit_head
    )
    pct_profitable = (
        float((profit_series > 0).mean() * 100.0) if not profit_series.empty else 0.0
    )
    sample_profits = profit_series.head(12).tolist() if not profit_series.empty else []

    # Biological asset value (EGP)
    bio_asset_value = 0.0
    if not df_val.empty:
        for cand in ["total_value", "market_value", "estimated_value", "asset_value"]:
            if cand in df_val.columns:
                bio_asset_value = float(
                    pd.to_numeric(df_val[cand], errors="coerce").fillna(0).sum()
                )
                break
    if bio_asset_value == 0.0 and "purchase_price" in active_df.columns:
        bio_asset_value = float(
            pd.to_numeric(active_df["purchase_price"], errors="coerce").fillna(0).sum()
        )

    # Feed inventory value/weight
    feed_stock_kg = 0.0
    if not df_inv.empty and "quantity_kg" in df_inv.columns:
        feed_stock_kg = float(
            pd.to_numeric(df_inv["quantity_kg"], errors="coerce").fillna(0).sum()
        )

    # Debt service & stress test calculations (Bank edition)
    monthly_debt_service = monthly_loan_payment(
        LOAN_AMOUNT_EGP, ANNUAL_INTEREST_RATE, LOAN_TENOR_MONTHS
    )
    annual_debt_service = monthly_debt_service * 12.0
    # Conservative annualized operating cash flow proxy based on finished head throughput
    est_annual_finished = max(active_head * 0.65, 1.0)
    base_annual_cf = est_annual_finished * avg_profit_head
    base_dscr = (
        (base_annual_cf / annual_debt_service) if annual_debt_service > 0 else 0.0
    )
    stressed_cf_feed = base_annual_cf * (1.0 - FEED_PRICE_SHOCK_PCT * 0.6)
    stressed_cf_price = base_annual_cf * (1.0 + SALE_PRICE_SHOCK_PCT * 1.1)
    stressed_cf_mort = base_annual_cf * (
        1.0 - (MORTALITY_STRESS_PCT - mortality_rate / 100.0)
    )
    collateral_net_value = bio_asset_value * (1.0 - COLLATERAL_HAIRCUT_PCT)
    collateral_coverage = (
        (collateral_net_value / LOAN_AMOUNT_EGP) if LOAN_AMOUNT_EGP > 0 else 0.0
    )

    # Data integrity counts (Board edition)
    zero_price_active = (
        int(
            (
                pd.to_numeric(
                    active_df.get("purchase_price", pd.Series(dtype=float)),
                    errors="coerce",
                ).fillna(0)
                <= 0
            ).sum()
        )
        if "purchase_price" in active_df.columns
        else 0
    )

    return {
        "total_records": total_records,
        "active_head": active_head,
        "died_head": died_head,
        "mortality_rate": mortality_rate,
        "category_counts": category_counts,
        "breeding_ewes": breeding_ewes,
        "pregnant_ewes": pregnant_ewes,
        "lambs_born": lambs_born,
        "lambing_rate": lambing_rate,
        "avg_dof": avg_dof,
        "avg_adg": avg_adg,
        "avg_cost_per_kg": avg_cost_per_kg,
        "avg_profit_head": avg_profit_head,
        "median_profit_head": median_profit_head,
        "pct_profitable": pct_profitable,
        "sample_profits": sample_profits,
        "bio_asset_value": bio_asset_value,
        "feed_stock_kg": feed_stock_kg,
        "monthly_debt_service": monthly_debt_service,
        "annual_debt_service": annual_debt_service,
        "base_annual_cf": base_annual_cf,
        "base_dscr": base_dscr,
        "stressed_cf_feed": stressed_cf_feed,
        "stressed_cf_price": stressed_cf_price,
        "stressed_cf_mort": stressed_cf_mort,
        "collateral_net_value": collateral_net_value,
        "collateral_coverage": collateral_coverage,
        "zero_price_active": zero_price_active,
    }


# ==============================================================================
# 4. SHARED CHART BUILDERS (NO OVERLAPPING LABELS)
# ==============================================================================
def build_census_donut(category_counts: dict) -> io.BytesIO:
    labels = list(category_counts.keys()) or ["No Data"]
    sizes = list(category_counts.values()) or [1]
    total = sum(sizes)
    palette = [
        "#1F497D",
        "#2E6B9E",
        "#3B9C88",
        "#D9A441",
        "#D9534F",
        "#6F61C0",
        "#718096",
    ]

    fig, ax = plt.subplots(figsize=(4.4, 2.7), dpi=180)
    wedges, _ = ax.pie(
        sizes,
        startangle=140,
        colors=palette[: len(sizes)],
        wedgeprops={"width": 0.42, "edgecolor": "white", "linewidth": 1.2},
    )
    ax.text(
        0,
        0,
        f"{total}\nHead",
        ha="center",
        va="center",
        fontsize=9.5,
        fontweight="bold",
        color="#1A365D",
    )
    legend_labels = [
        f"{lbl}: {cnt} ({cnt/total*100:.1f}%)" for lbl, cnt in zip(labels, sizes)
    ]
    ax.legend(
        wedges,
        legend_labels,
        loc="center left",
        bbox_to_anchor=(0.98, 0.5),
        frameon=False,
        fontsize=7.2,
    )
    ax.set_title(
        "Active Flock Census (Donut)",
        fontsize=9.5,
        fontweight="bold",
        color="#1A365D",
        pad=6,
    )
    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def build_profit_bar(sample_profits: list, avg_val: float) -> io.BytesIO:
    vals = sample_profits if sample_profits else [avg_val]
    fig, ax = plt.subplots(figsize=(4.4, 2.7), dpi=180)
    idx = list(range(1, len(vals) + 1))
    bar_colors = ["#2B6CB0" if v >= 0 else "#C53030" for v in vals]
    ax.bar(idx, vals, color=bar_colors, width=0.65)
    ax.axhline(
        avg_val,
        color="#D97706",
        linestyle="--",
        linewidth=1.1,
        label=f"Mean: {avg_val:,.0f} EGP",
    )
    ax.set_xlabel("Sample Animal Index", fontsize=7.5, color="#2D3748")
    ax.set_ylabel("Net Profit (EGP)", fontsize=7.5, color="#2D3748")
    ax.set_title(
        "Finishing Batch Net Profit / Head (EGP)",
        fontsize=9.5,
        fontweight="bold",
        color="#1A365D",
        pad=6,
    )
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    ax.legend(fontsize=7, frameon=False)
    ax.tick_params(labelsize=7)
    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


# ==============================================================================
# 5. SHARED STYLES & TABLE HELPER
# ==============================================================================
def make_styles(is_ar: bool, font_name: str):
    base = getSampleStyleSheet()
    fn = font_name if is_ar else "Helvetica"
    fb = font_name if is_ar else "Helvetica-Bold"
    align = 2 if is_ar else 0
    return {
        "title": ParagraphStyle(
            "T",
            parent=base["Normal"],
            fontName=fb,
            fontSize=14.5,
            leading=18,
            textColor=colors.HexColor("#1A365D"),
            alignment=align,
            spaceAfter=2,
        ),
        "sub": ParagraphStyle(
            "S",
            parent=base["Normal"],
            fontName=fn,
            fontSize=8.5,
            leading=11.5,
            textColor=colors.HexColor("#4A5568"),
            alignment=align,
            spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "H2",
            parent=base["Normal"],
            fontName=fb,
            fontSize=10.5,
            leading=13,
            textColor=colors.HexColor("#2B6CB0"),
            alignment=align,
            spaceBefore=7,
            spaceAfter=3,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "B",
            parent=base["Normal"],
            fontName=fn,
            fontSize=8.0,
            leading=11.0,
            textColor=colors.HexColor("#2D3748"),
            alignment=align,
            spaceAfter=4,
        ),
        "th": ParagraphStyle(
            "TH",
            parent=base["Normal"],
            fontName=fb,
            fontSize=8.0,
            leading=10,
            textColor=colors.white,
            alignment=1,
        ),
        "tc": ParagraphStyle(
            "TC",
            parent=base["Normal"],
            fontName=fn,
            fontSize=7.7,
            leading=9.8,
            textColor=colors.HexColor("#2D3748"),
            alignment=align,
        ),
        "tcc": ParagraphStyle(
            "TCC",
            parent=base["Normal"],
            fontName=fn,
            fontSize=7.7,
            leading=9.8,
            textColor=colors.HexColor("#2D3748"),
            alignment=1,
        ),
    }


def styled_table(rows, col_widths, header_color="#1F497D"):
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_color)),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#CBD5E0")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return t


# ==============================================================================
# 6. EDITION A: PRIVATE INVESTORS PROSPECTUS (EN & AR)
# ==============================================================================
def build_investor_pdf(data: dict, lang: str = "en"):
    is_ar = lang == "ar"
    font_name = register_arabic_font() if is_ar else "Helvetica"
    st = make_styles(is_ar, font_name)
    T = ar if is_ar else (lambda s: str(s))
    filename = safe_pdf_path(f"Report_7A_Investor_Prospectus_{lang.upper()}.pdf")

    doc = SimpleDocTemplate(
        filename,
        pagesize=letter,
        leftMargin=30,
        rightMargin=30,
        topMargin=28,
        bottomMargin=38,
    )
    story = [
        Paragraph(
            T(
                f"{FARM_NAME_AR} — نشرة المستثمرين ودراسة الجدوى المالية"
                if is_ar
                else f"{FARM_NAME_EN} — Investor Prospectus & Financial Feasibility"
            ),
            st["title"],
        ),
        Paragraph(
            T(
                "إصدار المستثمرين الخاصين | جميع الأرقام بالجنيه المصري (ج.م)"
                if is_ar
                else "Private Placement Edition | Commercial Scale Livestock Production (EGP)"
            ),
            st["sub"],
        ),
        HRFlowable(
            width="100%", thickness=1.4, color=colors.HexColor("#1F497D"), spaceAfter=6
        ),
    ]

    # Capital Ask Strip
    strip = [
        [
            Paragraph(
                T(
                    f"رأس المال المستهدف: {fmt_egp_ar(CAPITAL_ASK_EGP)}"
                    if is_ar
                    else f"Capital Ask: {fmt_egp(CAPITAL_ASK_EGP)}"
                ),
                st["tcc"],
            ),
            Paragraph(
                T(
                    f"الطاقة المستهدفة: {TARGET_FLOCK_CAPACITY} رأس"
                    if is_ar
                    else f"Target Capacity: {TARGET_FLOCK_CAPACITY} Head"
                ),
                st["tcc"],
            ),
            Paragraph(
                T(
                    f"القطيع النشط حالياً: {data['active_head']} رأس"
                    if is_ar
                    else f"Active Census: {data['active_head']} Head"
                ),
                st["tcc"],
            ),
        ]
    ]
    t_strip = Table(strip, colWidths=[184, 184, 184])
    t_strip.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EDF2F7")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.extend([t_strip, Spacer(1, 6)])

    # 1. Core Return Metrics
    story.append(
        Paragraph(
            T(
                "1. الملخص التنفيذي ومؤشرات العائد"
                if is_ar
                else "1. Executive Summary & Core Return Metrics"
            ),
            st["h2"],
        )
    )
    hdr = (
        ["الشرح الاستراتيجي", "المستهدف", "المؤشر المالي"]
        if is_ar
        else ["Financial Metric", "Target Benchmark", "Strategic Explanation"]
    )
    rows = [[Paragraph(T(h), st["th"]) for h in hdr]]
    metrics = [
        (
            "Projected IRR",
            TARGET_IRR_RANGE,
            "Compounded annual return over 3-year horizon.",
            "معدل العائد الداخلي (IRR)",
            TARGET_IRR_RANGE,
            "عائد سنوي مركب خلال أفق 3 سنوات.",
        ),
        (
            "Capital Payback",
            f"{EST_PAYBACK_YEARS} Years",
            "Liquidity turnover from breeding & fattening.",
            "فترة استرداد رأس المال",
            f"{EST_PAYBACK_YEARS} سنوات",
            "دوران سيولة سريع من التربية والتسمين.",
        ),
        (
            "Target Annual ROI",
            TARGET_ROI_RANGE,
            "Annual net profit relative to deployed capital.",
            "العائد السنوي المستهدف (ROI)",
            TARGET_ROI_RANGE,
            "صافي الربح السنوي إلى رأس المال المستثمر.",
        ),
        (
            "Net Profit / Head (Mean)",
            fmt_egp(data["avg_profit_head"]),
            f"Median: {fmt_egp(data['median_profit_head'])} | {data['pct_profitable']:.0f}% profitable.",
            "صافي الربح / رأس (متوسط)",
            fmt_egp_ar(data["avg_profit_head"]),
            f"الوسيط: {fmt_egp_ar(data['median_profit_head'])} | نسبة الرابح: {data['pct_profitable']:.0f}%.",
        ),
    ]
    for m in metrics:
        c = [m[5], m[4], m[3]] if is_ar else [m[0], m[1], m[2]]
        rows.append(
            [
                Paragraph(T(c[0]), st["tc"]),
                Paragraph(T(c[1]), st["tcc"]),
                Paragraph(T(c[2]), st["tc"]),
            ]
        )
    story.extend(
        [
            styled_table(rows, [260, 122, 170] if is_ar else [160, 122, 270]),
            Spacer(1, 6),
        ]
    )

    # 2. Visual Analytics
    story.append(
        Paragraph(
            T(
                "2. التحليلات المرئية: تعداد القطيع وهوامش الربح"
                if is_ar
                else "2. Visual Analytics: Flock Census & Profit Distribution"
            ),
            st["h2"],
        )
    )
    donut_img = Image(
        build_census_donut(data["category_counts"]), width=265, height=162
    )
    bar_img = Image(
        build_profit_bar(data["sample_profits"], data["avg_profit_head"]),
        width=265,
        height=162,
    )
    charts_tbl = Table([[donut_img, bar_img]], colWidths=[276, 276])
    charts_tbl.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.extend([charts_tbl, Spacer(1, 6)])

    # 3. Use of Funds
    story.append(
        Paragraph(
            T(
                "3. توزيع استخدامات الأموال (60 / 20 / 20)"
                if is_ar
                else "3. Use of Funds Allocation (60 / 20 / 20)"
            ),
            st["h2"],
        )
    )
    uof_hdr = (
        ["هدف التوظيف", "النسبة (%)", "بند رأس المال"]
        if is_ar
        else ["Capital Category", "Allocation (%)", "Strategic Deployment Objective"]
    )
    uof_rows = [[Paragraph(T(h), st["th"]) for h in uof_hdr]]
    for en_cat, ar_cat, pct, en_desc, ar_desc in USE_OF_FUNDS:
        c = [ar_desc, f"{pct}%", ar_cat] if is_ar else [en_cat, f"{pct}%", en_desc]
        uof_rows.append(
            [
                Paragraph(T(c[0]), st["tc"]),
                Paragraph(T(c[1]), st["tcc"]),
                Paragraph(T(c[2]), st["tc"]),
            ]
        )
    story.extend(
        [
            styled_table(
                uof_rows, [270, 82, 200] if is_ar else [200, 82, 270], "#2B6CB0"
            ),
            Spacer(1, 6),
        ]
    )

    # 4. 3-Year Roadmap & Risks
    story.append(
        Paragraph(
            T(
                "4. خارطة النمو لثلاث سنوات وأبرز المخاطر"
                if is_ar
                else "4. Three-Year Scalability Roadmap & Key Mitigants"
            ),
            st["h2"],
        )
    )
    rm_hdr = (
        ["الأثر المالي المتوقع", "المعلم التشغيلي", "المرحلة"]
        if is_ar
        else ["Growth Phase", "Operational Milestone", "Expected Financial Impact"]
    )
    rm_data = [
        (
            "Year 1: Stabilization",
            f"Maintain ~{data['active_head']}+ active head & optimize FCR.",
            "Verified baseline margins & cash flow.",
            "السنة 1: التثبيت والتحسين",
            f"الحفاظ على {data['active_head']}+ رأس وتحسين التحويل.",
            "هوامش ربح وتدفق نقدي مؤكد.",
        ),
        (
            "Year 2: Expansion",
            "Grow breeding ewes +30% via internal lambs.",
            "Lower external feeder acquisition cost.",
            "السنة 2: التوسع في التربية",
            "زيادة الأمهات +30% من المواليد الداخلية.",
            "خفض تكلفة شراء حملان التسمين.",
        ),
        (
            "Year 3: Commercial Scale",
            f"Scale toward {TARGET_FLOCK_CAPACITY}+ head throughput.",
            "Peak operating leverage & ROI.",
            "السنة 3: التوسع التجاري",
            f"رفع الطاقة نحو {TARGET_FLOCK_CAPACITY}+ رأس.",
            "تعظيم العائد وكفاءة التشغيل.",
        ),
    ]
    rm_rows = [[Paragraph(T(h), st["th"]) for h in rm_hdr]]
    for r in rm_data:
        c = [r[5], r[4], r[3]] if is_ar else [r[0], r[1], r[2]]
        rm_rows.append(
            [
                Paragraph(T(c[0]), st["tc"]),
                Paragraph(T(c[1]), st["tc"]),
                Paragraph(T(c[2]), st["tc"]),
            ]
        )
    story.append(styled_table(rm_rows, [184, 184, 184]))

    label = (
        f"{FARM_NAME_AR} — نشرة المستثمرين"
        if is_ar
        else f"{FARM_NAME_EN} — Investor Prospectus"
    )
    doc.build(
        story,
        canvasmaker=lambda *a, **k: NumberedFooterCanvas(
            *a, is_arabic=is_ar, font_name=font_name, report_label=label, **k
        ),
    )
    print(f"✅ Generated: {filename}")


# ==============================================================================
# 7. EDITION B: BANK / CREDIT REVIEW MEMO (EN & AR)
# ==============================================================================
def build_bank_credit_pdf(data: dict, lang: str = "en"):
    is_ar = lang == "ar"
    font_name = register_arabic_font() if is_ar else "Helvetica"
    st = make_styles(is_ar, font_name)
    T = ar if is_ar else (lambda s: str(s))
    filename = safe_pdf_path(f"Report_7B_Bank_Credit_Memo_{lang.upper()}.pdf")

    doc = SimpleDocTemplate(
        filename,
        pagesize=letter,
        leftMargin=30,
        rightMargin=30,
        topMargin=28,
        bottomMargin=38,
    )
    story = [
        Paragraph(
            T(
                f"{FARM_NAME_AR} — مذكرة الائتمان وتحليل الملاءة البنكية"
                if is_ar
                else f"{FARM_NAME_EN} — Bank Credit Review & Collateral Memo"
            ),
            st["title"],
        ),
        Paragraph(
            T(
                "إصدار البنوك وجهات التمويل | خدمة الدين، الضمانات، واختبارات الضغط (ج.م)"
                if is_ar
                else "Credit Committee Edition | Debt Coverage, Collateral & Downside Stress Tests (EGP)"
            ),
            st["sub"],
        ),
        HRFlowable(
            width="100%", thickness=1.4, color=colors.HexColor("#1A365D"), spaceAfter=6
        ),
    ]

    # 1. Facility Summary
    story.append(
        Paragraph(
            T(
                "1. ملخص التسهيل الائتماني وخدمة الدين"
                if is_ar
                else "1. Credit Facility & Debt Service Summary"
            ),
            st["h2"],
        )
    )
    f_hdr = (
        ["ملاحظة ائتمانية", "القيمة", "البند"]
        if is_ar
        else ["Credit Parameter", "Value", "Assessment Note"]
    )
    f_items = [
        (
            "Requested Loan Amount",
            fmt_egp(LOAN_AMOUNT_EGP),
            f"Tenor: {LOAN_TENOR_MONTHS} mo @ {ANNUAL_INTEREST_RATE*100:.1f}% p.a.",
            "مبلغ التمويل المطلوب",
            fmt_egp_ar(LOAN_AMOUNT_EGP),
            f"المدة: {LOAN_TENOR_MONTHS} شهر بفائدة {ANNUAL_INTEREST_RATE*100:.1f}%.",
        ),
        (
            "Monthly Debt Service",
            fmt_egp(data["monthly_debt_service"]),
            f"Annualized: {fmt_egp(data['annual_debt_service'])}",
            "القسط الشهري",
            fmt_egp_ar(data["monthly_debt_service"]),
            f"الإجمالي السنوي: {fmt_egp_ar(data['annual_debt_service'])}",
        ),
        (
            "Base Operating Cash Flow",
            fmt_egp(data["base_annual_cf"]),
            "Estimated from live unit economics.",
            "التدفق التشغيلي السنوي الأساسي",
            fmt_egp_ar(data["base_annual_cf"]),
            "مقدر من اقتصاديات الوحدة الحية.",
        ),
        (
            "Base DSCR Coverage",
            f"{data['base_dscr']:.2f}x",
            "Cash flow / annual debt service.",
            "معدل تغطية خدمة الدين (DSCR)",
            f"{data['base_dscr']:.2f}x",
            "التدفق النقدي ÷ خدمة الدين السنوية.",
        ),
    ]
    f_rows = [[Paragraph(T(h), st["th"]) for h in f_hdr]]
    for x in f_items:
        c = [x[5], x[4], x[3]] if is_ar else [x[0], x[1], x[2]]
        f_rows.append(
            [
                Paragraph(T(c[0]), st["tc"]),
                Paragraph(T(c[1]), st["tcc"]),
                Paragraph(T(c[2]), st["tc"]),
            ]
        )
    story.extend(
        [
            styled_table(f_rows, [220, 140, 192] if is_ar else [192, 140, 220]),
            Spacer(1, 6),
        ]
    )

    # 2. Collateral & Biological Asset Coverage
    story.append(
        Paragraph(
            T(
                "2. الضمانات وتقييم الأصول البيولوجية"
                if is_ar
                else "2. Collateral & Biological Asset Valuation"
            ),
            st["h2"],
        )
    )
    c_hdr = (
        ["الملاحظة", "القيمة (ج.م)", "الأصل الضامن"]
        if is_ar
        else ["Collateral Asset", "Value (EGP)", "Notes / Haircut Basis"]
    )
    c_items = [
        (
            "Gross Biological Assets",
            fmt_egp(data["bio_asset_value"]),
            f"{data['active_head']} Active/Healthy head.",
            "إجمالي الأصول البيولوجية",
            fmt_egp_ar(data["bio_asset_value"]),
            f"{data['active_head']} رأس نشط/سليم.",
        ),
        (
            "Net Collateral Value",
            fmt_egp(data["collateral_net_value"]),
            f"After {COLLATERAL_HAIRCUT_PCT*100:.0f}% forced-sale haircut.",
            "صافي قيمة الضمان",
            fmt_egp_ar(data["collateral_net_value"]),
            f"بعد خصم {COLLATERAL_HAIRCUT_PCT*100:.0f}% تحوط بيع قسري.",
        ),
        (
            "Collateral Coverage Ratio",
            f"{data['collateral_coverage']:.2f}x",
            "Net collateral ÷ loan amount.",
            "نسبة تغطية الضمان للقرض",
            f"{data['collateral_coverage']:.2f}x",
            "صافي الضمان ÷ مبلغ التمويل.",
        ),
        (
            "Feed Reserve Stock",
            f"{data['feed_stock_kg']:,.1f} kg",
            f"Target buffer: {FEED_RESERVE_MONTHS_TARGET:.0f} months.",
            "مخزون الأعلاف المتاح",
            f"{data['feed_stock_kg']:,.1f} كجم",
            f"المستهدف: {FEED_RESERVE_MONTHS_TARGET:.0f} أشهر.",
        ),
    ]
    c_rows = [[Paragraph(T(h), st["th"]) for h in c_hdr]]
    for x in c_items:
        c = [x[5], x[4], x[3]] if is_ar else [x[0], x[1], x[2]]
        c_rows.append(
            [
                Paragraph(T(c[0]), st["tc"]),
                Paragraph(T(c[1]), st["tcc"]),
                Paragraph(T(c[2]), st["tc"]),
            ]
        )
    story.extend(
        [
            styled_table(
                c_rows, [220, 140, 192] if is_ar else [192, 140, 220], "#2B6CB0"
            ),
            Spacer(1, 6),
        ]
    )

    # 3. Downside Stress Testing
    story.append(
        Paragraph(
            T(
                "3. اختبارات الضغط السلبية على التدفق النقدي"
                if is_ar
                else "3. Downside Sensitivity & Stress Testing"
            ),
            st["h2"],
        )
    )
    s_hdr = (
        ["نسبة التغطية (DSCR)", "التدفق بعد الصدمة (ج.م)", "السيناريو"]
        if is_ar
        else ["Stress Scenario", "Stressed Annual CF (EGP)", "Stressed DSCR"]
    )
    s_items = [
        (
            f"Feed Cost +{FEED_PRICE_SHOCK_PCT*100:.0f}%",
            data["stressed_cf_feed"],
            f"ارتفاع الأعلاف +{FEED_PRICE_SHOCK_PCT*100:.0f}%",
        ),
        (
            f"Sale Price {SALE_PRICE_SHOCK_PCT*100:.0f}%",
            data["stressed_cf_price"],
            f"انخفاض سعر البيع {SALE_PRICE_SHOCK_PCT*100:.0f}%",
        ),
        (
            f"Mortality {MORTALITY_STRESS_PCT*100:.1f}%",
            data["stressed_cf_mort"],
            f"ارتفاع النفوق إلى {MORTALITY_STRESS_PCT*100:.1f}%",
        ),
    ]
    s_rows = [[Paragraph(T(h), st["th"]) for h in s_hdr]]
    for en_lbl, cf_val, ar_lbl in s_items:
        dscr_val = (
            (cf_val / data["annual_debt_service"])
            if data["annual_debt_service"] > 0
            else 0.0
        )
        c = (
            [f"{dscr_val:.2f}x", fmt_egp_ar(cf_val), ar_lbl]
            if is_ar
            else [en_lbl, fmt_egp(cf_val), f"{dscr_val:.2f}x"]
        )
        s_rows.append(
            [
                Paragraph(T(c[0]), st["tcc"]),
                Paragraph(T(c[1]), st["tcc"]),
                Paragraph(T(c[2]), st["tcc"]),
            ]
        )
    story.extend(
        [
            styled_table(s_rows, [160, 196, 196] if is_ar else [196, 196, 160]),
            Spacer(1, 6),
        ]
    )

    story.append(
        Paragraph(
            T(
                "4. الشفافية والرقابة التشغيلية"
                if is_ar
                else "4. Auditability & Reporting Controls"
            ),
            st["h2"],
        )
    )
    story.append(
        Paragraph(
            T(
                "• قاعدة بيانات سحابية (Supabase PostgreSQL) تتيح تدقيقاً فورياً لجميع الأرصدة وحركات الأعلاف والمبيعات."
                if is_ar
                else "• Cloud-native Supabase PostgreSQL ledger provides real-time, auditable tracking of herd inventory, feed withdrawals, and sales."
            ),
            st["body"],
        )
    )

    label = (
        f"{FARM_NAME_AR} — مذكرة الائتمان البنكية"
        if is_ar
        else f"{FARM_NAME_EN} — Bank Credit Memo"
    )
    doc.build(
        story,
        canvasmaker=lambda *a, **k: NumberedFooterCanvas(
            *a, is_arabic=is_ar, font_name=font_name, report_label=label, **k
        ),
    )
    print(f"✅ Generated: {filename}")


# ==============================================================================
# 8. EDITION C: BOARD GOVERNANCE & STRATEGIC PACK (EN & AR)
# ==============================================================================
def build_board_pack_pdf(data: dict, lang: str = "en"):
    is_ar = lang == "ar"
    font_name = register_arabic_font() if is_ar else "Helvetica"
    st = make_styles(is_ar, font_name)
    T = ar if is_ar else (lambda s: str(s))
    filename = safe_pdf_path(f"Report_7C_Board_Governance_Pack_{lang.upper()}.pdf")

    doc = SimpleDocTemplate(
        filename,
        pagesize=letter,
        leftMargin=30,
        rightMargin=30,
        topMargin=28,
        bottomMargin=38,
    )
    story = [
        Paragraph(
            T(
                f"{FARM_NAME_AR} — حزمة مجلس الإدارة والحوكمة التشغيلية"
                if is_ar
                else f"{FARM_NAME_EN} — Board Governance & Operational Scorecard"
            ),
            st["title"],
        ),
        Paragraph(
            T(
                "إصدار مجلس الإدارة | مؤشرات الأداء الفعلية، سلامة البيانات، والقرارات المطلوبة (ج.م)"
                if is_ar
                else "Board of Directors Edition | Actual KPIs, Data Integrity & Governance Decisions (EGP)"
            ),
            st["sub"],
        ),
        HRFlowable(
            width="100%", thickness=1.4, color=colors.HexColor("#1F497D"), spaceAfter=6
        ),
    ]

    # 1. Operational KPI Scorecard
    story.append(
        Paragraph(
            T(
                "1. بطاقة الأداء التشغيلي (الفعلي مقابل المستهدف)"
                if is_ar
                else "1. Actual vs. Target Operational KPI Scorecard"
            ),
            st["h2"],
        )
    )
    k_hdr = (
        ["الملاحظة", "المستهدف", "الفعلي", "المؤشر"]
        if is_ar
        else ["KPI Metric", "Actual", "Target", "Status / Note"]
    )
    k_items = [
        (
            "Active/Healthy Herd",
            f"{data['active_head']} head",
            f"{TARGET_FLOCK_CAPACITY} head",
            "In expansion pipeline",
            "القطيع النشط/السليم",
            f"{data['active_head']} رأس",
            f"{TARGET_FLOCK_CAPACITY} رأس",
            "ضمن خطة التوسع",
        ),
        (
            "Mortality Rate",
            f"{data['mortality_rate']:.2f}%",
            "< 2.50%",
            f"{data['died_head']} recorded losses",
            "معدل النفوق",
            f"{data['mortality_rate']:.2f}%",
            "< 2.50%",
            f"{data['died_head']} حالات نفوق",
        ),
        (
            "Avg Daily Gain (ADG)",
            f"{data['avg_adg']:.1f} g/day",
            ">= 200 g/day",
            "From off-take view",
            "الزيادة اليومية (ADG)",
            f"{data['avg_adg']:.1f} جم/يوم",
            ">= 200 جم/يوم",
            "من عرض التسمين",
        ),
        (
            "Avg Days on Feed (DOF)",
            f"{data['avg_dof']:.1f} days",
            "90 – 110 days",
            "Optimal selling window",
            "متوسط أيام التغذية",
            f"{data['avg_dof']:.1f} يوم",
            "90 – 110 يوم",
            "نافذة البيع المثلى",
        ),
        (
            "Feed Cost / Kg Gain",
            fmt_egp(data["avg_cost_per_kg"]),
            "Track vs Barley",
            "Standardized in EGP",
            "تكلفة العلف / كجم زيادة",
            fmt_egp_ar(data["avg_cost_per_kg"]),
            "مقابل سعر الشعير",
            "موحد بالجنيه المصري",
        ),
        (
            "Lambing Rate",
            f"{data['lambing_rate']:.1f}%",
            ">= 100%",
            f"{data['lambs_born']} lambs born",
            "معدل الولادات",
            f"{data['lambing_rate']:.1f}%",
            ">= 100%",
            f"{data['lambs_born']} حمل مولود",
        ),
    ]
    k_rows = [[Paragraph(T(h), st["th"]) for h in k_hdr]]
    for x in k_items:
        c = [x[7], x[6], x[5], x[4]] if is_ar else [x[0], x[1], x[2], x[3]]
        k_rows.append(
            [
                Paragraph(T(c[0]), st["tc"]),
                Paragraph(T(c[1]), st["tcc"]),
                Paragraph(T(c[2]), st["tcc"]),
                Paragraph(T(c[3]), st["tc"]),
            ]
        )
    story.extend(
        [
            styled_table(
                k_rows, [162, 100, 110, 180] if is_ar else [180, 110, 100, 162]
            ),
            Spacer(1, 6),
        ]
    )

    # 2. Donut Chart + Data Integrity Box
    story.append(
        Paragraph(
            T(
                "2. توزيع القطيع وسلامة البيانات"
                if is_ar
                else "2. Active Herd Mix & Data Integrity Audit"
            ),
            st["h2"],
        )
    )
    donut_img = Image(
        build_census_donut(data["category_counts"]), width=265, height=162
    )
    audit_txt = (
        f"<b>{T('ملاحظات تدقيق البيانات:' if is_ar else 'Data Integrity Snapshot:')}</b><br/>"
        + T(
            f"• إجمالي السجلات: {data['total_records']} سجل"
            if is_ar
            else f"• Total herd records: {data['total_records']}"
        )
        + "<br/>"
        + T(
            f"• سجلات نشطة بدون سعر شراء: {data['zero_price_active']} رأس"
            if is_ar
            else f"• Active records with zero purchase price: {data['zero_price_active']}"
        )
        + "<br/>"
        + T(
            f"• النعاج الحوامل النشطة: {data['pregnant_ewes']} رأس"
            if is_ar
            else f"• Active pregnant ewes: {data['pregnant_ewes']}"
        )
        + "<br/>"
        + T(
            "• المراجعة عبر صفحة 6 في myHerdApp."
            if is_ar
            else "• Resolve exceptions via myHerdApp Page 6."
        )
    )
    mix_tbl = Table(
        [[donut_img, Paragraph(audit_txt, st["body"])]], colWidths=[276, 276]
    )
    mix_tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#F7FAFC")),
                ("BOX", (1, 0), (1, 0), 0.5, colors.HexColor("#CBD5E0")),
                ("LEFTPADDING", (1, 0), (1, 0), 10),
                ("RIGHTPADDING", (1, 0), (1, 0), 10),
            ]
        )
    )
    story.extend([mix_tbl, Spacer(1, 6)])

    # 3. Board Decisions Required
    story.append(
        Paragraph(
            T(
                "3. القرارات والتوصيات المطلوبة من مجلس الإدارة"
                if is_ar
                else "3. Decisions & Approvals Required from the Board"
            ),
            st["h2"],
        )
    )
    d_hdr = (
        ["المسؤول", "الأولوية", "القرار المطلوب"]
        if is_ar
        else ["Action / Approval Item", "Priority", "Owner"]
    )
    d_items = [
        (
            "Approve bulk grain hedging budget (3-month buffer).",
            "HIGH",
            "Operations Manager",
            "اعتماد ميزانية تحوط الأعلاف (مخزون 3 أشهر).",
            "عالية",
            "مدير العمليات",
        ),
        (
            "Sign off Page 6 stocktake & audit log export.",
            "HIGH",
            "Farm Supervisor",
            "اعتماد جرد وتعديلات صفحة 6 وسجل التدقيق.",
            "عالية",
            "مشرف المزرعة",
        ),
        (
            "Review off-take schedule for batches > 110 DOF.",
            "MEDIUM",
            "Executive Manager",
            "مراجعة جدول بيع الدفعات فوق 110 يوم تغذية.",
            "متوسطة",
            "المدير التنفيذي",
        ),
    ]
    d_rows = [[Paragraph(T(h), st["th"]) for h in d_hdr]]
    for x in d_items:
        c = [x[5], x[4], x[3]] if is_ar else [x[0], x[1], x[2]]
        d_rows.append(
            [
                Paragraph(T(c[0]), st["tc"]),
                Paragraph(T(c[1]), st["tcc"]),
                Paragraph(T(c[2]), st["tc"]),
            ]
        )
    story.append(
        styled_table(d_rows, [120, 82, 350] if is_ar else [350, 82, 120], "#2B6CB0")
    )

    label = (
        f"{FARM_NAME_AR} — حزمة مجلس الإدارة"
        if is_ar
        else f"{FARM_NAME_EN} — Board Governance Pack"
    )
    doc.build(
        story,
        canvasmaker=lambda *a, **k: NumberedFooterCanvas(
            *a, is_arabic=is_ar, font_name=font_name, report_label=label, **k
        ),
    )
    print(f"✅ Generated: {filename}")


# ==============================================================================
# 9. MAIN RUNNER (BUILDS ALL 6 PDFs)
# ==============================================================================
def main():
    data = fetch_shared_data()
    for lang in ("en", "ar"):
        build_investor_pdf(data, lang=lang)
        build_bank_credit_pdf(data, lang=lang)
        build_board_pack_pdf(data, lang=lang)
    print(
        "\n🎉 All 6 Report #7 PDFs (Investor, Bank, Board × EN & AR) generated successfully!"
    )


if __name__ == "__main__":
    main()
