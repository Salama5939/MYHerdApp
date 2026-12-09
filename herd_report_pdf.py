from io import BytesIO
import os
import pandas as pd  # type: ignore[import]
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.pdfgen import canvas

try:
    import arabic_reshaper
    from bidi.algorithm import get_display

    _HAS_ARABIC_SHAPER = True
except Exception:
    _HAS_ARABIC_SHAPER = False


def _register_font() -> str:
    font_candidates = [
        ("ArialUni", r"C:\Windows\Fonts\arial.ttf"),
        ("SegoeUI", r"C:\Windows\Fonts\segoeui.ttf"),
        ("DejaVuSans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for fname, fpath in font_candidates:
        if os.path.exists(fpath):
            try:
                pdfmetrics.registerFont(TTFont(fname, fpath))
                return fname
            except Exception:
                continue
    return "Helvetica"


_FONT_NAME = _register_font()


def _shape_text(text: str, is_arabic: bool) -> str:
    s = str(text if text is not None else "")
    if not is_arabic or not _HAS_ARABIC_SHAPER:
        return s
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display

        reshaped = arabic_reshaper.reshape(s)
        displayed = get_display(reshaped)
        return (
            displayed.decode("utf-8", errors="replace")
            if isinstance(displayed, bytes)
            else displayed
        )
    except Exception:
        return s


def _build_table_pdf(
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list],
    is_arabic: bool = False,
) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=24,
        rightMargin=24,
        topMargin=24,
        bottomMargin=24,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontName=_FONT_NAME,
        fontSize=14,
        leading=18,
        alignment=2 if is_arabic else 0,
    )
    sub_style = ParagraphStyle(
        "ReportSub",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#4A5568"),
        alignment=2 if is_arabic else 0,
    )
    cell_style = ParagraphStyle(
        "CellText",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=8,
        leading=10,
        alignment=2 if is_arabic else 0,
    )

    story = [
        Paragraph(_shape_text(title, is_arabic), title_style),
        Spacer(1, 4),
        Paragraph(_shape_text(subtitle, is_arabic), sub_style),
        Spacer(1, 10),
    ]

    display_headers = list(reversed(headers)) if is_arabic else headers
    table_data = [
        [Paragraph(_shape_text(h, is_arabic), cell_style) for h in display_headers]
    ]

    for r_vals in rows:
        row_items = list(reversed(r_vals)) if is_arabic else r_vals
        table_data.append(
            [Paragraph(_shape_text(val, is_arabic), cell_style) for val in row_items]
        )

    avail_w = landscape(A4)[0] - 48
    col_w = avail_w / max(len(display_headers), 1)
    tbl = Table(table_data, colWidths=[col_w] * len(display_headers), repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(tbl)
    doc.build(story)
    return buf.getvalue()


def _pick_first_col_pdf(df: pd.DataFrame, candidates: list[str]) -> str | None:
    for c in candidates:
        if c in df.columns:
            return c
    return None


def _fmt_sync_pdf(val, is_arabic: bool) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "غير محدد" if is_arabic else "N/A"
    if isinstance(val, bool):
        return ("نعم" if val else "لا") if is_arabic else ("Yes" if val else "No")
    s = str(val).strip().lower()
    if s in ("true", "t", "1", "yes", "y"):
        return "نعم" if is_arabic else "Yes"
    if s in ("false", "f", "0", "no", "n"):
        return "لا" if is_arabic else "No"
    return str(val).strip()


def _age_mo_str_pdf(row) -> str:
    bdt = row.get("birth_dt")
    if pd.isna(bdt):
        return ""
    end_dt = (
        row.get("sale_dt")
        if row.get("status_clean")
        in ("Sold", "Slaughtered", "Died", "Zakate", "Donate")
        and pd.notna(row.get("sale_dt"))
        else pd.Timestamp.today().normalize()
    )
    days = max(0, int((end_dt - bdt).days))
    return f"{round(days / 30.4375, 1):.1f}"


def _make_styled_table(
    headers: list[str],
    rows: list[list],
    is_arabic: bool,
    avail_w: float,
    cell_style: ParagraphStyle,
    header_style: ParagraphStyle,
    col_weights: list[float] | None = None,
) -> Table:
    disp_h = list(reversed(headers)) if is_arabic else headers
    data = [[Paragraph(_shape_text(h, is_arabic), header_style) for h in disp_h]]
    for r_vals in rows:
        r_disp = list(reversed(r_vals)) if is_arabic else r_vals
        data.append([Paragraph(_shape_text(v, is_arabic), cell_style) for v in r_disp])
    if col_weights and len(col_weights) == len(disp_h):
        w_src = list(reversed(col_weights)) if is_arabic else col_weights
        tot_w = sum(w_src)
        col_widths = [avail_w * (w / tot_w) for w in w_src]
    else:
        col_widths = [avail_w / max(len(disp_h), 1)] * len(disp_h)

    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tbl


_PDF_CAT_ORDER = [
    "Ewes",
    "Pregnant",
    "(Small) (Female)",
    "(Small) (Male)",
    "Fattening",
    "Permanent Sire",
]

_PDF_STATUS_ORDER = [
    "Active/Healthy",
    "Slaughtered",
    "Sold",
    "LostTag#",
    "Died",
    "Zakate",
    "Donate",
]


class _NumberedLandscapeCanvas(canvas.Canvas):
    def __init__(self, *args, footer_left: str = "", is_arabic: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
        self._footer_left = footer_left
        self._is_arabic = is_arabic

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        getattr(self, "_startPage")()

    def save(self):
        num_pages = len(self._saved_page_states)
        for page_number, state in enumerate(self._saved_page_states, start=1):
            self.__dict__.update(state)
            self._draw_footer(num_pages, page_number)
            super().showPage()
        super().save()

    def _draw_footer(self, page_count: int, page_number: int):
        page_w, _ = landscape(A4)
        self.saveState()
        self.setStrokeColor(colors.HexColor("#CBD5E0"))
        self.setLineWidth(0.5)
        self.line(20, 22, page_w - 20, 22)
        self.setFont(_FONT_NAME, 7.5)
        self.setFillColor(colors.HexColor("#4A5568"))

        page_label = (
            f"صفحة {page_number} من {page_count}"
            if self._is_arabic
            else f"Page {page_number} of {page_count}"
        )
        left_txt = _shape_text(self._footer_left, self._is_arabic)
        right_txt = _shape_text(page_label, self._is_arabic)

        if self._is_arabic:
            self.drawString(22, 12, right_txt)
            self.drawRightString(page_w - 22, 12, left_txt)
        else:
            self.drawString(22, 12, left_txt)
            self.drawRightString(page_w - 22, 12, right_txt)
        self.restoreState()


def _is_unsynced_val(val) -> bool:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return False
    if isinstance(val, bool):
        return not val
    return str(val).strip().lower() in ("false", "f", "0", "no", "n")


def _age_months_float_pdf(row, cutoff_ts: pd.Timestamp) -> float | None:
    bdt = row.get("birth_dt")
    if pd.isna(bdt):
        return None
    end_dt = (
        row.get("sale_dt")
        if row.get("status_clean")
        in ("Sold", "Slaughtered", "Died", "Zakate", "Donate")
        and pd.notna(row.get("sale_dt"))
        else cutoff_ts
    )
    days = max(0, int((end_dt - bdt).days))
    return round(days / 30.4375, 1)


def _format_tag_list_preview(tags: list[str], limit: int = 8) -> str:
    formatted = [f"#{str(t).lstrip('#')}" for t in tags]
    if len(formatted) <= limit:
        return ", ".join(formatted)
    return f"{', '.join(formatted[:limit])} (+{len(formatted) - limit})"


def _build_grouped_audit_rows(
    df_live: pd.DataFrame,
    sync_col: str | None,
    cutoff_ts: pd.Timestamp,
    is_arabic: bool,
) -> list[list[str]]:
    rows: list[list[str]] = []

    # 1. Missing Exit Financials (Slaughtered / Sold missing sale_price or sale_date)
    miss_exit = df_live[
        df_live["status_clean"].isin(["Slaughtered", "Sold"])
        & (df_live["sp_raw_is_null"] | df_live["sale_dt"].isna())
    ]
    if not miss_exit.empty:
        tags_str = _format_tag_list_preview(miss_exit["tag_clean"].tolist(), limit=8)
        cats_str = " / ".join(dict.fromkeys(miss_exit["category_clean"].tolist()))
        rows.append(
            [
                "بيانات خروج مالية ناقصة" if is_arabic else "Missing Exit Financials",
                tags_str,
                f"{cats_str} — Slaughtered/Sold",
                (
                    "سجلات خروج بدون سعر بيع أو تاريخ بيع مسجل. يلزم استكمال إيصالات البيع/الذبح."
                    if is_arabic
                    else "Exited record(s) carry blank sale_price or sale_date. Post abattoir/sale receipts."
                ),
            ]
        )

    # 2. Ghost Sale Date on Active/Healthy
    ghost_sale = df_live[
        (df_live["status_clean"] == "Active/Healthy")
        & (
            df_live["sale_dt"].notna()
            | (~df_live["sp_raw_is_null"] & (df_live["sp_num"].fillna(0.0) > 0))
        )
    ]
    if not ghost_sale.empty:
        tags_str = _format_tag_list_preview(ghost_sale["tag_clean"].tolist(), limit=8)
        cats_str = " / ".join(dict.fromkeys(ghost_sale["category_clean"].tolist()))
        rows.append(
            [
                "تاريخ بيع على حالة نشطة" if is_arabic else "Ghost Sale Date on Active",
                tags_str,
                f"{cats_str} — Active/Healthy",
                (
                    "سجل نشط يحمل تاريخ بيع مسجل. يرجى التحقق من الوجود الفعلي مقابل البيع."
                    if is_arabic
                    else "Active/Healthy record carries a populated sale_date. Verify physical presence vs. exit."
                ),
            ]
        )

    # 3. Category / Age Mismatch (Young Ewes < 6m or aged > 12m still in Small)
    age_series = pd.Series(
        [_age_months_float_pdf(row, cutoff_ts) for _, row in df_live.iterrows()],
        index=df_live.index,
        dtype="float64",
    )
    young_ewes = df_live[
        (df_live["category_clean"] == "Ewes")
        & (age_series.notna())
        & (age_series < 6.0)
    ]
    old_small = df_live[
        df_live["category_clean"].isin(["(Small) (Female)", "(Small) (Male)"])
        & (df_live["status_clean"] == "Active/Healthy")
        & (age_series.notna())
        & (age_series >= 12.0)
    ]
    mismatch_df = pd.DataFrame(pd.concat([young_ewes, old_small])).drop_duplicates(
        subset=["tag_clean"]
    )
    if not mismatch_df.empty:
        tags_str = _format_tag_list_preview(mismatch_df["tag_clean"].tolist(), limit=8)
        rows.append(
            [
                "عدم تطابق الفئة والعمر" if is_arabic else "Category / Age Mismatch",
                tags_str,
                "Ewes / (Small) — Active/Healthy",
                (
                    f"عدد {len(mismatch_df)} رأس يحتاج مراجعة تصنيف العمر (نعاج صغيرة العمر أو مواليد تجاوزت 12 شهراً في فئة Small)."
                    if is_arabic
                    else f"{len(mismatch_df)} record(s) show age/category mismatch (under-age Ewes or 12m+ active lambs in Small)."
                ),
            ]
        )

    # 4. Pending Ledger Sync (ledger_synced == False)
    if sync_col:
        unsynced = df_live[df_live[sync_col].map(_is_unsynced_val)]
        if not unsynced.empty:
            tags_str = _format_tag_list_preview(unsynced["tag_clean"].tolist(), limit=8)
            rows.append(
                [
                    (
                        f"قيود غير متزامنة ({len(unsynced)})"
                        if is_arabic
                        else f"Pending Ledger Sync ({len(unsynced)})"
                    ),
                    tags_str,
                    "All Categories / Active",
                    (
                        f"عدد {len(unsynced)} سجل حالته ledger_synced = False في النظام المحاسبي ويحتاج مزامنة."
                        if is_arabic
                        else f"{len(unsynced)} record(s) remain ledger_synced = False in the accounting system and require batch sync."
                    ),
                ]
            )

    # 5. Any explicit PENDING/HELD items from data_audit_clearances not already covered
    explicit_audit = df_live[
        df_live["audit_status_flag"].map(str).str.startswith(("PENDING [", "HELD ["))
    ]
    if not explicit_audit.empty:
        tags_str = _format_tag_list_preview(
            explicit_audit["tag_clean"].tolist(), limit=8
        )
        rows.append(
            [
                (
                    f"تنبيهات تدقيق معلقة ({len(explicit_audit)})"
                    if is_arabic
                    else f"Data Audit Clearances ({len(explicit_audit)})"
                ),
                tags_str,
                "data_audit_clearances",
                (
                    "سجلات معلقة في جدول مراجعة البيانات وتنتظر الاعتماد."
                    if is_arabic
                    else "Record(s) flagged PENDING/HELD in data_audit_clearances awaiting review."
                ),
            ]
        )

    return rows


def build_master_pdf(df_live: pd.DataFrame, is_arabic: bool = False) -> bytes:
    buf = BytesIO()
    cutoff_ts = pd.Timestamp.today().normalize()
    cutoff_str = cutoff_ts.strftime("%d-%m-%Y")

    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=20,
        rightMargin=20,
        topMargin=18,
        bottomMargin=30,
    )
    avail_w = landscape(A4)[0] - 40
    styles = getSampleStyleSheet()
    align_code = 2 if is_arabic else 0

    banner_main_style = ParagraphStyle(
        "MasterBannerMain",
        parent=styles["Heading1"],
        fontName=_FONT_NAME,
        fontSize=12.5,
        leading=15,
        textColor=colors.white,
        alignment=align_code,
    )
    banner_sub_style = ParagraphStyle(
        "MasterBannerSub",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=9.5,
        leading=12.5,
        textColor=colors.HexColor("#E2E8F0"),
        alignment=align_code,
    )
    meta_style = ParagraphStyle(
        "MasterMeta",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#2D3748"),
        alignment=align_code,
    )
    callout_style = ParagraphStyle(
        "MasterCallout",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=8.0,
        leading=11.0,
        textColor=colors.HexColor("#1A202C"),
        alignment=align_code,
    )
    sec_style = ParagraphStyle(
        "MasterSec",
        parent=styles["Heading2"],
        fontName=_FONT_NAME,
        fontSize=10.0,
        leading=13,
        textColor=colors.HexColor("#1B365D"),
        alignment=align_code,
    )
    hdr_cell_style = ParagraphStyle(
        "MasterHdrCell",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.2,
        leading=9.0,
        textColor=colors.white,
        alignment=align_code,
    )
    cell_style = ParagraphStyle(
        "MasterCell",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.0,
        leading=8.8,
        textColor=colors.HexColor("#1A202C"),
        alignment=align_code,
    )
    cohort_bar_style = ParagraphStyle(
        "MasterCohortBar",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.4,
        leading=9.5,
        textColor=colors.HexColor("#1B365D"),
        alignment=align_code,
    )
    sub_row_style = ParagraphStyle(
        "MasterSubRow",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.2,
        leading=9.0,
        textColor=colors.HexColor("#1B365D"),
        alignment=align_code,
    )
    grand_row_style = ParagraphStyle(
        "MasterGrandRow",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.5,
        leading=9.5,
        textColor=colors.white,
        alignment=align_code,
    )

    # Order cohorts
    cat_rank_map = {c: i for i, c in enumerate(_PDF_CAT_ORDER)}
    st_rank_map = {s: i for i, s in enumerate(_PDF_STATUS_ORDER)}

    ordered_indices = sorted(
        range(len(df_live)),
        key=lambda pos: (
            cat_rank_map.get(df_live.iloc[pos]["category_clean"], 999),
            st_rank_map.get(df_live.iloc[pos]["status_clean"], 999),
            0 if pd.notna(df_live.iloc[pos]["tag_num"]) else 1,
            (
                float(df_live.iloc[pos]["tag_num"])
                if pd.notna(df_live.iloc[pos]["tag_num"])
                else 0.0
            ),
            str(df_live.iloc[pos]["tag_clean"]),
        ),
    )
    df_ordered = df_live.iloc[ordered_indices]

    cats = list(
        dict.fromkeys(
            [c for c in _PDF_CAT_ORDER if c in df_ordered["category_clean"].values]
            + [
                c
                for c in df_ordered["category_clean"].unique()
                if c not in _PDF_CAT_ORDER
            ]
        )
    )
    cohorts: list[tuple[str, str, pd.DataFrame]] = []
    for c_name in cats:
        c_df = df_ordered[df_ordered["category_clean"] == c_name]
        for s_name in list(
            dict.fromkeys(
                [s for s in _PDF_STATUS_ORDER if s in c_df["status_clean"].values]
                + [
                    s
                    for s in c_df["status_clean"].unique()
                    if s not in _PDF_STATUS_ORDER
                ]
            )
        ):
            s_df = c_df[c_df["status_clean"] == s_name]
            if not s_df.empty:
                cohorts.append((c_name, s_name, s_df))

    # Executive metrics
    active_df = df_live[df_live["status_clean"] == "Active/Healthy"]
    active_unpriced = int(active_df["pp_zero_or_empty"].sum())
    active_cost = float(active_df["pp_num"].fillna(0.0).sum())
    tot_cost = float(df_live["pp_num"].fillna(0.0).sum())

    exits_df = df_live[df_live["status_clean"].isin(["Sold", "Slaughtered"])]
    priced_exits_df = exits_df[~exits_df["sp_raw_is_null"]]
    slaughtered_priced = int((priced_exits_df["status_clean"] == "Slaughtered").sum())
    sold_priced = int((priced_exits_df["status_clean"] == "Sold").sum())
    tot_sales = float(df_live["sp_num"].fillna(0.0).sum())
    exits_cost = float(exits_df["pp_num"].fillna(0.0).sum())
    realized_gm = tot_sales - exits_cost

    lost_df = df_live[df_live["status_clean"] == "LostTag#"]
    lost_cost = float(lost_df["pp_num"].fillna(0.0).sum())
    lost_priced_cnt = int((lost_df["pp_num"].fillna(0.0) > 0).sum())

    died_df = df_live[df_live["status_clean"] == "Died"]
    died_cost = float(died_df["pp_num"].fillna(0.0).sum())
    died_priced_cnt = int((died_df["pp_num"].fillna(0.0) > 0).sum())

    # Top Navy Banner Table
    top_title = (
        "السجل الشامل للقطيع والتقييم ودورة الحياة"
        if is_arabic
        else "MASTER LIVESTOCK INVENTORY, VALUATION & LIFECYCLE REGISTER"
    )
    sub_title = (
        "تقرير القطيع الكامل (مصنف حسب الفئة + الحالة)"
        if is_arabic
        else "Full-Picture Master Herd Report (Categorized by Category + Status)"
    )
    banner_tbl = Table(
        [
            [Paragraph(_shape_text(top_title, is_arabic), banner_main_style)],
            [Paragraph(_shape_text(sub_title, is_arabic), banner_sub_style)],
        ],
        colWidths=[avail_w],
    )
    banner_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#1B365D")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (0, 0), 8),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                ("TOPPADDING", (0, 1), (0, 1), 1),
                ("BOTTOMPADDING", (0, 1), (0, 1), 8),
            ]
        )
    )

    meta_txt = (
        f"المصدر: قاعدة بيانات Supabase (public.herd) | تاريخ القطع: {cutoff_str} | إجمالي السجل: {len(df_live)} رأس ({len(cohorts)} مجموعة نشطة) | الترتيب: الفئة ← الحالة ← رقم التاج تصاعدياً"
        if is_arabic
        else f"Source: Supabase (public.herd) | Valuation Cut-Off Date: {cutoff_str} | Total Register: {len(df_live)} Head ({len(cohorts)} Active Category + Status Cohorts) | Sorting: Lifecycle Category -> Operational Status -> Tag # Ascending"
    )

    snap_txt = (
        f"الملخص التنفيذي والمالي للقطيع: يبلغ القطيع النشط بالمزرعة {len(active_df)} رأس بتكلفة شراء مسجلة {active_cost:,.0f} ج.م (بالإضافة إلى {active_unpriced} رأس مولود بالمزرعة / غير مسعّر). بلغ إجمالي إيرادات الخروج المحققة عبر {len(priced_exits_df)} رأس مسعّر ({slaughtered_priced} مذبوح + {sold_priced} مباع) مبلغ {tot_sales:,.0f} ج.م مقابل تكلفة شراء {exits_cost:,.0f} ج.م للرؤوس الخارجة (مجمل ربح +{realized_gm:,.0f} ج.م). تبلغ تكلفة الرؤوس مفقودة الأرقام {lost_cost:,.0f} ج.م ({lost_priced_cnt} رأس مسعّر) والنافق {died_cost:,.0f} ج.م ({died_priced_cnt} رأس مسعّر)."
        if is_arabic
        else f"Executive Financial & Inventory Snapshot: Active on-farm biological inventory stands at {len(active_df)} head with a recorded purchase cost basis of {active_cost:,.0f} EGP (plus {active_unpriced} unpriced/farm-born active animals). Cumulative realized revenue across {len(priced_exits_df)} priced exits ({slaughtered_priced} Slaughtered + {sold_priced} Sold) totals {tot_sales:,.0f} EGP against {exits_cost:,.0f} EGP purchase cost on exited stock (+{realized_gm:,.0f} EGP gross margin). Capital exposure sits at {lost_cost:,.0f} EGP across {lost_priced_cnt} priced LostTag# records and {died_cost:,.0f} EGP across {died_priced_cnt} priced mortality losses."
    )
    callout_tbl = Table(
        [[Paragraph(_shape_text(snap_txt, is_arabic), callout_style)]],
        colWidths=[avail_w],
    )
    callout_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EDF2F7")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )

    story = [
        banner_tbl,
        Spacer(1, 3),
        Paragraph(_shape_text(meta_txt, is_arabic), meta_style),
        Spacer(1, 5),
        callout_tbl,
        Spacer(1, 8),
        Paragraph(
            _shape_text(
                (
                    f"1. مصفوفة توزيع الفئات والحالة والتقييم المالي ({len(df_live)} رأس)"
                    if is_arabic
                    else f"1. Master Herd Matrix: Category x Status Distribution & Financial Valuation ({len(df_live)} Head)"
                ),
                is_arabic,
            ),
            sec_style,
        ),
        Spacer(1, 4),
    ]

    # Section 1: Category x Status Matrix
    m_headers = (
        [
            "الفئة",
            "نشط/سليم",
            "مذبوح",
            "مباع",
            "فقد تاج",
            "نافق",
            "زكاة",
            "الإجمالي",
            "تكلفة النشط (ج.م)",
            "إجمالي الشراء (ج.م)",
            "المبيعات (ج.م)",
        ]
        if is_arabic
        else [
            "Herd Category",
            "Active / Healthy",
            "Slaughtered",
            "Sold",
            "LostTag#",
            "Died",
            "Zakate",
            "Total Head",
            "Active Cost Basis (EGP)",
            "Total Purchase Cost (EGP)",
            "Realized Sales (EGP)",
        ]
    )
    m_weights = [1.55, 0.85, 0.85, 0.65, 0.8, 0.65, 0.65, 0.75, 1.15, 1.15, 1.1]
    disp_mh = list(reversed(m_headers)) if is_arabic else m_headers
    w_m = list(reversed(m_weights)) if is_arabic else m_weights
    tot_wm = sum(w_m)
    m_col_widths = [avail_w * (w / tot_wm) for w in w_m]

    m_data = [[Paragraph(_shape_text(h, is_arabic), hdr_cell_style) for h in disp_mh]]
    for cat_n in cats:
        c_sub = df_live[df_live["category_clean"] == cat_n]
        c_act = c_sub[c_sub["status_clean"] == "Active/Healthy"]
        r_vals = [
            cat_n,
            f"{int((c_sub['status_clean'] == 'Active/Healthy').sum()):,}",
            f"{int((c_sub['status_clean'] == 'Slaughtered').sum()):,}",
            f"{int((c_sub['status_clean'] == 'Sold').sum()):,}",
            f"{int((c_sub['status_clean'] == 'LostTag#').sum()):,}",
            f"{int((c_sub['status_clean'] == 'Died').sum()):,}",
            f"{int((c_sub['status_clean'] == 'Zakate').sum()):,}",
            f"{len(c_sub):,}",
            f"{float(c_act['pp_num'].fillna(0.0).sum()):,.0f}",
            f"{float(c_sub['pp_num'].fillna(0.0).sum()):,.0f}",
            f"{float(c_sub['sp_num'].fillna(0.0).sum()):,.0f}",
        ]
        r_disp = list(reversed(r_vals)) if is_arabic else r_vals
        m_data.append(
            [Paragraph(_shape_text(v, is_arabic), cell_style) for v in r_disp]
        )

    m_tot_vals = [
        "إجمالي سجل القطيع" if is_arabic else "TOTAL HERD REGISTER",
        f"{int((df_live['status_clean'] == 'Active/Healthy').sum()):,}",
        f"{int((df_live['status_clean'] == 'Slaughtered').sum()):,}",
        f"{int((df_live['status_clean'] == 'Sold').sum()):,}",
        f"{int((df_live['status_clean'] == 'LostTag#').sum()):,}",
        f"{int((df_live['status_clean'] == 'Died').sum()):,}",
        f"{int((df_live['status_clean'] == 'Zakate').sum()):,}",
        f"{len(df_live):,}",
        f"{active_cost:,.0f}",
        f"{tot_cost:,.0f}",
        f"{tot_sales:,.0f}",
    ]
    m_tot_disp = list(reversed(m_tot_vals)) if is_arabic else m_tot_vals
    m_data.append(
        [Paragraph(_shape_text(v, is_arabic), sub_row_style) for v in m_tot_disp]
    )

    m_tbl = Table(m_data, colWidths=m_col_widths, repeatRows=1)
    m_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -2),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#D9E1F2")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(m_tbl)
    story.append(Spacer(1, 8))

    # Section 2: Grouped Priority Data Hygiene & Operational Control Flags
    sync_col = _pick_first_col_pdf(df_live, ["ledger_synced", "is_synced"])
    reg_col = _pick_first_col_pdf(
        df_live, ["reg_date", "registration_date", "created_at"]
    )

    story.append(
        Paragraph(
            _shape_text(
                (
                    "2. تنبيهات جودة البيانات والرقابة التشغيلية ذات الأولوية"
                    if is_arabic
                    else "2. Priority Data Hygiene & Operational Control Flags"
                ),
                is_arabic,
            ),
            sec_style,
        )
    )
    story.append(Spacer(1, 4))

    audit_rows = _build_grouped_audit_rows(df_live, sync_col, cutoff_ts, is_arabic)
    if not audit_rows:
        story.append(
            Paragraph(
                _shape_text(
                    (
                        "لا توجد تنبيهات تدقيق نشطة."
                        if is_arabic
                        else "No active operational audit flags."
                    ),
                    is_arabic,
                ),
                callout_style,
            )
        )
    else:
        a_headers = (
            [
                "نوع التنبيه",
                "أرقام التاج المتأثرة",
                "الفئة + الحالة",
                "الملاحظة التشغيلية والإجراء المطلوب",
            ]
            if is_arabic
            else [
                "Audit Flag",
                "Affected Tag #(s)",
                "Category + Status",
                "Operational Observation & Recommended Action",
            ]
        )
        a_weights = [1.35, 1.45, 1.55, 3.65]
        disp_ah = list(reversed(a_headers)) if is_arabic else a_headers
        w_a = list(reversed(a_weights)) if is_arabic else a_weights
        tot_wa = sum(w_a)
        a_col_widths = [avail_w * (w / tot_wa) for w in w_a]

        a_data = [
            [Paragraph(_shape_text(h, is_arabic), hdr_cell_style) for h in disp_ah]
        ]
        for ar in audit_rows:
            ar_disp = list(reversed(ar)) if is_arabic else ar
            a_data.append(
                [Paragraph(_shape_text(v, is_arabic), cell_style) for v in ar_disp]
            )

        a_tbl = Table(a_data, colWidths=a_col_widths, repeatRows=1)
        a_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#FFFBEB")],
                    ),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E0")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        story.append(a_tbl)

    story.append(Spacer(1, 8))

    # Section 3: Complete One-by-One Master Register with Cohort Banners & Subtotals
    story.append(
        Paragraph(
            _shape_text(
                (
                    "3. السجل التفصيلي الكامل — مصنف حسب (الفئة + الحالة) ومرتب تصاعدياً برقم التاج"
                    if is_arabic
                    else "3. Complete One-by-One Master Register - Categorized by (Category + Status) & Sorted Ascending by Tag #"
                ),
                is_arabic,
            ),
            sec_style,
        )
    )
    story.append(
        Paragraph(
            _shape_text(
                (
                    f"كل رأس في السجل البالغ {len(df_live)} رأس مدرج أدناه ضمن {len(cohorts)} مجموعة (فئة + حالة)، مع حساب العمر حتى {cutoff_str} (أو تاريخ الخروج) ومجمل الربح للرؤوس المباعة/المذبوحة."
                    if is_arabic
                    else f"Every animal in the {len(df_live)}-head register is listed below across all {len(cohorts)} active (Category + Status) cohorts, with age calculated to {cutoff_str} (or exit date) and gross margin shown for realized exits."
                ),
                is_arabic,
            ),
            meta_style,
        )
    )
    story.append(Spacer(1, 4))

    reg_headers = (
        [
            "م",
            "رقم التاج",
            "الفئة",
            "الحالة",
            "تاريخ الميلاد",
            "تاريخ التسجيل",
            "العمر (شهر)",
            "الشراء (ج.م)",
            "البيع (ج.م)",
            "تاريخ البيع",
            "الهامش (ج.م)",
            "مزامنة",
        ]
        if is_arabic
        else [
            "#",
            "Tag #",
            "Category",
            "Status",
            "Birth Date",
            "Reg. Date",
            "Age (Mo)",
            "Purchase (EGP)",
            "Sale Price (EGP)",
            "Sale Date",
            "Margin (EGP)",
            "Sync",
        ]
    )
    reg_weights = [
        0.42,
        0.72,
        1.35,
        1.15,
        0.92,
        0.92,
        0.65,
        0.88,
        0.88,
        0.92,
        0.82,
        0.55,
    ]
    disp_rh = list(reversed(reg_headers)) if is_arabic else reg_headers
    w_r = list(reversed(reg_weights)) if is_arabic else reg_weights
    tot_wr = sum(w_r)
    r_col_widths = [avail_w * (w / tot_wr) for w in w_r]

    r_data = [[Paragraph(_shape_text(h, is_arabic), hdr_cell_style) for h in disp_rh]]
    extra_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E0")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]

    seq = 0
    for cohort_idx, (c_name, s_name, grp) in enumerate(cohorts, start=1):
        grp_pp = float(grp["pp_num"].fillna(0.0).sum())
        grp_sp = float(grp["sp_num"].fillna(0.0).sum())
        grp_gm = 0.0
        has_gm = False

        # Cohort Banner Row (spanned across all 12 columns)
        if s_name in ("Sold", "Slaughtered"):
            cohort_fin_txt = (
                f"تكلفة الشراء: {grp_pp:,.0f} ج.م | إيراد البيع: {grp_sp:,.0f} ج.م"
                if is_arabic
                else f"Purchase Cost: {grp_pp:,.0f} EGP | Sale Revenue: {grp_sp:,.0f} EGP"
            )
        elif s_name == "LostTag#":
            cohort_fin_txt = (
                f"تكلفة شراء معرضة للخطر: {grp_pp:,.0f} ج.م"
                if is_arabic
                else f"At-Risk Purchase Cost: {grp_pp:,.0f} EGP"
            )
        else:
            cohort_fin_txt = (
                f"تكلفة الشراء المسجلة: {grp_pp:,.0f} ج.م"
                if is_arabic
                else f"Recorded Purchase Cost: {grp_pp:,.0f} EGP"
            )

        banner_line = (
            f"مجموعة {cohort_idx}: {c_name} — {s_name} ({len(grp)} رأس | {cohort_fin_txt})"
            if is_arabic
            else f"COHORT {cohort_idx}: {c_name.upper()} — {s_name.upper()} ({len(grp)} Head | {cohort_fin_txt})"
        )
        banner_row_idx = len(r_data)
        banner_cells = [
            Paragraph(_shape_text(banner_line, is_arabic), cohort_bar_style)
        ] + [Paragraph("", cohort_bar_style) for _ in range(len(disp_rh) - 1)]
        r_data.append(banner_cells)
        extra_styles.append(("SPAN", (0, banner_row_idx), (-1, banner_row_idx)))
        extra_styles.append(
            (
                "BACKGROUND",
                (0, banner_row_idx),
                (-1, banner_row_idx),
                colors.HexColor("#D9E1F2"),
            )
        )

        # Cohort Animal Rows
        for local_i, (_, r) in enumerate(grp.iterrows()):
            seq += 1
            pp_val = float(r["pp_num"]) if pd.notna(r.get("pp_num")) else 0.0
            pp_disp = (
                ("فارغ" if is_arabic else "Blank")
                if r.get("pp_raw_is_null", False)
                else f"{pp_val:,.0f}"
            )

            sp_val = float(r["sp_num"]) if pd.notna(r.get("sp_num")) else 0.0
            if r["status_clean"] in ("Sold", "Slaughtered") and r.get(
                "sp_raw_is_null", True
            ):
                sp_disp = "فارغ" if is_arabic else "Blank"
            elif not r.get("sp_raw_is_null", True):
                sp_disp = f"{sp_val:,.0f}"
            else:
                sp_disp = ""

            bdt_str = (
                r["birth_dt"].strftime("%Y-%m-%d")
                if pd.notna(r.get("birth_dt"))
                else ""
            )
            reg_str = ""
            reg_value = r.get(reg_col) if reg_col else None
            if reg_value is not None and pd.notna(reg_value):
                reg_dt = pd.to_datetime(str(reg_value), errors="coerce")
                reg_str = (
                    reg_dt.strftime("%Y-%m-%d")
                    if isinstance(reg_dt, pd.Timestamp)
                    else str(reg_value)
                )

            sale_str = (
                r["sale_dt"].strftime("%Y-%m-%d") if pd.notna(r.get("sale_dt")) else ""
            )
            if r["status_clean"] in ("Sold", "Slaughtered") and not sale_str:
                sale_str = "فارغ" if is_arabic else "Blank"

            age_f = _age_months_float_pdf(r, cutoff_ts)
            age_str = f"{age_f:.1f}" if age_f is not None else ""

            margin_str = ""
            if r["status_clean"] in ("Sold", "Slaughtered") and not r.get(
                "sp_raw_is_null", True
            ):
                gm_val = sp_val - pp_val
                grp_gm += gm_val
                has_gm = True
                margin_str = f"{gm_val:,.0f}"

            sync_str = _fmt_sync_pdf(r.get(sync_col) if sync_col else None, is_arabic)

            row_vals = [
                str(seq),
                f"#{str(r['tag_clean']).lstrip('#')}",
                c_name,
                s_name,
                bdt_str,
                reg_str,
                age_str,
                pp_disp,
                sp_disp,
                sale_str,
                margin_str,
                sync_str,
            ]
            row_disp = list(reversed(row_vals)) if is_arabic else row_vals
            row_idx = len(r_data)
            r_data.append(
                [Paragraph(_shape_text(v, is_arabic), cell_style) for v in row_disp]
            )
            if local_i % 2 == 1:
                extra_styles.append(
                    (
                        "BACKGROUND",
                        (0, row_idx),
                        (-1, row_idx),
                        colors.HexColor("#F7FAFC"),
                    )
                )

        # Cohort Subtotal Row
        sub_label = (
            f"إجمالي فرعي — {c_name} + {s_name} ({len(grp)} رأس)"
            if is_arabic
            else f"Subtotal - {c_name} + {s_name} ({len(grp)} Head)"
        )
        sub_vals = [
            "",
            "",
            sub_label,
            "",
            "",
            "",
            "",
            f"{grp_pp:,.0f}",
            f"{grp_sp:,.0f}",
            "",
            f"{grp_gm:,.0f}" if has_gm else "",
            "",
        ]
        sub_disp = list(reversed(sub_vals)) if is_arabic else sub_vals
        sub_row_idx = len(r_data)
        r_data.append(
            [Paragraph(_shape_text(v, is_arabic), sub_row_style) for v in sub_disp]
        )
        if is_arabic:
            extra_styles.append(("SPAN", (5, sub_row_idx), (9, sub_row_idx)))
        else:
            extra_styles.append(("SPAN", (2, sub_row_idx), (6, sub_row_idx)))
        extra_styles.append(
            (
                "BACKGROUND",
                (0, sub_row_idx),
                (-1, sub_row_idx),
                colors.HexColor("#EDF2F7"),
            )
        )

    # Grand Total Row
    grand_label = (
        f"الإجمالي العام — جميع السجلات ({len(df_live)} رأس | {len(cohorts)} مجموعة)"
        if is_arabic
        else f"GRAND TOTAL - ALL {len(df_live)} HERD RECORDS ({len(cohorts)} COHORTS)"
    )
    grand_vals = [
        "",
        "",
        grand_label,
        "",
        "",
        "",
        "",
        f"{tot_cost:,.0f}",
        f"{tot_sales:,.0f}",
        "",
        f"{realized_gm:,.0f}",
        "",
    ]
    grand_disp = list(reversed(grand_vals)) if is_arabic else grand_vals
    grand_row_idx = len(r_data)
    r_data.append(
        [Paragraph(_shape_text(v, is_arabic), grand_row_style) for v in grand_disp]
    )
    if is_arabic:
        extra_styles.append(("SPAN", (5, grand_row_idx), (9, grand_row_idx)))
    else:
        extra_styles.append(("SPAN", (2, grand_row_idx), (6, grand_row_idx)))
    extra_styles.append(
        (
            "BACKGROUND",
            (0, grand_row_idx),
            (-1, grand_row_idx),
            colors.HexColor("#1B365D"),
        )
    )

    reg_tbl = Table(r_data, colWidths=r_col_widths, repeatRows=1)
    reg_tbl.setStyle(TableStyle(extra_styles))
    story.append(reg_tbl)

    footer_txt = (
        f"التقرير الشامل للقطيع ({len(df_live)} رأس) — المصدر: Supabase (public.herd)"
        if is_arabic
        else f"Full-Picture Master Herd Report (Categorized by Category + Status | {len(df_live)} Head) — Source: Supabase (public.herd)"
    )
    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedLandscapeCanvas(
            *args, footer_left=footer_txt, is_arabic=is_arabic, **kwargs
        ),
    )
    return buf.getvalue()


_ZERO_PP_PDF_STATUS_ORDER = ["Active/Healthy", "Slaughtered", "Sold"]


def _zero_pp_pdf_sort_df(df_sub: pd.DataFrame) -> pd.DataFrame:
    cat_rank = {c: i for i, c in enumerate(_PDF_CAT_ORDER)}
    st_rank = {s: i for i, s in enumerate(_ZERO_PP_PDF_STATUS_ORDER)}
    cond_rank = {"Empty (Blank)": 0, "Zero (0 EGP)": 1}

    ordered_pos = sorted(
        range(len(df_sub)),
        key=lambda pos: (
            st_rank.get(df_sub["status_clean"].iloc[pos], 999),
            cat_rank.get(df_sub["category_clean"].iloc[pos], 999),
            cond_rank.get(df_sub["pp_condition"].iloc[pos], 9),
            0 if pd.notna(df_sub["tag_num"].iloc[pos]) else 1,
            (
                float(df_sub["tag_num"].iloc[pos])
                if pd.notna(df_sub["tag_num"].iloc[pos])
                else 0.0
            ),
            str(df_sub["tag_clean"].iloc[pos]),
        ),
    )
    return df_sub.iloc[ordered_pos].reset_index(drop=True)


def _zero_pp_pdf_note(r: pd.Series, is_arabic: bool) -> str:
    st = r["status_clean"]
    cat = r["category_clean"]
    is_empty = bool(r["pp_raw_is_null"])
    sp_null = bool(r.get("sp_raw_is_null", True))
    sale_dt = r.get("sale_dt")
    sp_val = float(r["sp_num"]) if pd.notna(r.get("sp_num")) else 0.0
    sync_col = _pick_first_col_pdf(pd.DataFrame([r]), ["ledger_synced", "is_synced"])
    is_unsynced = _is_unsynced_val(r.get(sync_col)) if sync_col else False

    if st == "Active/Healthy":
        if is_empty:
            if cat == "Ewes":
                return (
                    "تنبيه: مولود بتاريخ 2026-10-05 ومصنف Ewes — حمل مولود بالمزرعة"
                    " (سعر شراء فارغ)"
                    if is_arabic
                    else (
                        'FLAG: Born/Reg 2026-10-05 labeled "Ewes" (likely lamb) |'
                        " Farm-born lamb (blank purchase price)"
                    )
                )
            return (
                "حمل مولود بالمزرعة (سعر شراء فارغ)"
                if is_arabic
                else "Farm-born lamb (blank purchase price)"
            )

        base_note = (
            "إنتاج المزرعة / غير مسعّر (تكلفة شراء 0 ج.م)"
            if is_arabic
            else "Home-bred / unpriced stock (0 EGP cost basis)"
        )
        if is_unsynced:
            prefix = (
                "تنبيه: ledger_synced = False (بانتظار المزامنة المحاسبية) | "
                if is_arabic
                else "FLAG: ledger_synced = False (pending accounting sync) | "
            )
            return prefix + base_note
        return base_note

    if st == "Slaughtered":
        if sp_null or pd.isna(sale_dt):
            return (
                "حرج: مذبوح بدون سعر بيع أو تاريخ بيع مسجل"
                if is_arabic
                else "CRITICAL: Slaughtered missing sale_price & sale_date"
            )
        dt_s = sale_dt.strftime("%Y-%m-%d")
        return (
            f"ذبح بتكلفة شراء صفرية بتاريخ {dt_s} بقيمة {sp_val:,.0f} ج.م"
            if is_arabic
            else f"Zero-cost slaughter on {dt_s} for {sp_val:,.0f} EGP"
        )

    if st == "Sold":
        if sp_null or pd.isna(sale_dt):
            return (
                "حرج: مباع بدون سعر بيع أو تاريخ بيع مسجل"
                if is_arabic
                else "CRITICAL: Sold missing sale_price & sale_date"
            )
        dt_s = sale_dt.strftime("%Y-%m-%d")
        return (
            f"بيع بتكلفة شراء صفرية بتاريخ {dt_s} بقيمة {sp_val:,.0f} ج.م"
            if is_arabic
            else f"Zero-cost sale on {dt_s} for {sp_val:,.0f} EGP"
        )

    return str(r.get("audit_status_flag", "Clean"))


def _build_zero_pp_flag_rows(
    sub: pd.DataFrame, sync_col: str | None, is_arabic: bool
) -> list[list[str]]:
    flag_rows: list[list[str]] = []

    miss_exit = sub[
        sub["status_clean"].isin(["Slaughtered", "Sold"])
        & (sub["sp_raw_is_null"] | sub["sale_dt"].isna())
    ]
    if not miss_exit.empty:
        tags_s = ", ".join(f"#{t}" for t in miss_exit["tag_clean"].tolist())
        cats_s = " / ".join(dict.fromkeys(miss_exit["category_clean"].tolist()))
        st_s = " / ".join(dict.fromkeys(miss_exit["status_clean"].tolist()))
        flag_rows.append(
            [
                "حرج" if is_arabic else "CRITICAL",
                tags_s,
                f"{st_s} ({cats_s})",
                (
                    "السجلات تحمل سعر شراء 0 ج.م وتفتقد سعر البيع وتاريخ الخروج."
                    " يلزم إحضار إيصالات الذبح/البيع لاستكمال الإيراد والتاريخ."
                    if is_arabic
                    else (
                        "Records have 0 EGP purchase price and are missing sale_price"
                        " and sale_date. Retrieve slaughterhouse/sale receipts to"
                        " complete revenue and exit dates."
                    )
                ),
            ]
        )

    young_ewes = sub[
        (sub["status_clean"] == "Active/Healthy")
        & (sub["category_clean"] == "Ewes")
        & (sub["pp_raw_is_null"])
    ]
    if not young_ewes.empty:
        tags_s = ", ".join(f"#{t}" for t in young_ewes["tag_clean"].tolist())
        flag_rows.append(
            [
                "تنبيه" if is_arabic else "FLAG",
                tags_s,
                "Active/Healthy (Ewes - Empty PP)",
                (
                    "مسجل بتاريخ ميلاد/تسجيل حديث مع سعر شراء فارغ (شبيه بالحملان"
                    " الجديدة) ولكنه مصنف تحت فئة Ewes. يرجى التحقق من العمر"
                    " والفئة."
                    if is_arabic
                    else (
                        "Born/registered recently with blank purchase price (matching"
                        ' newborn lambs), but categorized as "Ewes" instead of'
                        ' "(Small) (Female)". Verify physical age/category.'
                    )
                ),
            ]
        )

    if sync_col:
        unsynced = sub[sub[sync_col].map(_is_unsynced_val)]
        if not unsynced.empty:
            zero_unsynced = unsynced[~unsynced["pp_raw_is_null"]]
            empty_unsynced = unsynced[unsynced["pp_raw_is_null"]]
            z_tags = ", ".join(f"#{t}" for t in zero_unsynced["tag_clean"].tolist())
            flag_rows.append(
                [
                    "تنبيه" if is_arabic else "FLAG",
                    z_tags if z_tags else f"{len(zero_unsynced)} head",
                    "Active/Healthy (Zero / Empty PP)",
                    (
                        f"عدد ({len(zero_unsynced)}) رأس بتكلفة صفرية غير متزامنة"
                        f" ({z_tags or 'لا يوجد'}) وعدد ({len(empty_unsynced)}) سجل"
                        " بسعر شراء فارغ حالته ledger_synced = False."
                        if is_arabic
                        else (
                            f"{len(zero_unsynced)} zero-cost record(s) ({z_tags or 'none'}) and "
                            f"{len(empty_unsynced)} blank-PP record(s) have"
                            " ledger_synced = False (pending accounting sync)."
                        )
                    ),
                ]
            )

    return flag_rows


def build_zero_pp_pdf(df_live: pd.DataFrame, is_arabic: bool = False) -> bytes:
    buf = BytesIO()
    cutoff_str = pd.Timestamp.today().strftime("%d-%m-%Y")

    sub = df_live[
        df_live["status_clean"].isin(_ZERO_PP_PDF_STATUS_ORDER)
        & df_live["pp_zero_or_empty"]
    ].copy()
    sub = _zero_pp_pdf_sort_df(sub)

    reg_col = _pick_first_col_pdf(
        df_live, ["reg_date", "registration_date", "created_at"]
    )
    sync_col = _pick_first_col_pdf(df_live, ["ledger_synced", "is_synced"])

    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=20,
        rightMargin=20,
        topMargin=18,
        bottomMargin=30,
    )
    avail_w = landscape(A4)[0] - 40
    styles = getSampleStyleSheet()
    align_code = 2 if is_arabic else 0

    banner_main_style = ParagraphStyle(
        "ZeroBannerMain",
        parent=styles["Heading1"],
        fontName=_FONT_NAME,
        fontSize=12.0,
        leading=14.5,
        textColor=colors.white,
        alignment=align_code,
    )
    banner_sub_style = ParagraphStyle(
        "ZeroBannerSub",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=8.8,
        leading=11.5,
        textColor=colors.HexColor("#E2E8F0"),
        alignment=align_code,
    )
    sec_style = ParagraphStyle(
        "ZeroSec",
        parent=styles["Heading2"],
        fontName=_FONT_NAME,
        fontSize=9.8,
        leading=12.5,
        textColor=colors.HexColor("#1B365D"),
        alignment=align_code,
    )
    hdr_style = ParagraphStyle(
        "ZeroHdr",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.2,
        leading=9.0,
        textColor=colors.white,
        alignment=align_code,
    )
    cell_style = ParagraphStyle(
        "ZeroCell",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=6.9,
        leading=8.6,
        textColor=colors.HexColor("#1A202C"),
        alignment=align_code,
    )
    tot_style = ParagraphStyle(
        "ZeroTot",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.2,
        leading=9.0,
        textColor=colors.HexColor("#1B365D"),
        alignment=align_code,
    )

    top_title = (
        f"تقرير تدقيق أسعار الشراء الصفرية والفارغة ({cutoff_str})"
        if is_arabic
        else f"HERD ZERO & EMPTY PURCHASE PRICE AUDIT REPORT ({cutoff_str})"
    )
    sub_title = (
        f"معايير الفلترة: سعر الشراء = 0 ج.م أو فارغ | الحالة = نشط/سليم أو"
        f" مذبوح أو مباع ({len(sub)} رأس محدد برقم التاج)"
        if is_arabic
        else (
            "Filter Criteria: Purchase Price = 0 EGP or Empty (Blank) | Status ="
            f" Active/Healthy, Slaughtered, or Sold ({len(sub)} Head Identified by"
            " Tag #)"
        )
    )
    banner_tbl = Table(
        [
            [Paragraph(_shape_text(top_title, is_arabic), banner_main_style)],
            [Paragraph(_shape_text(sub_title, is_arabic), banner_sub_style)],
        ],
        colWidths=[avail_w],
    )
    banner_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#1B365D")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (0, 0), 7),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                ("TOPPADDING", (0, 1), (0, 1), 1),
                ("BOTTOMPADDING", (0, 1), (0, 1), 7),
            ]
        )
    )

    story = [
        banner_tbl,
        Spacer(1, 7),
        Paragraph(
            _shape_text(
                (
                    "1. التفصيل التنفيذي حسب الحالة والفئة وأرقام التاج الدقيقة"
                    f" ({len(sub)} رأس)"
                    if is_arabic
                    else (
                        "1. EXECUTIVE BREAKDOWN BY STATUS, CATEGORY & EXACT TAG"
                        f" NUMBERS ({len(sub)} HEAD)"
                    )
                ),
                is_arabic,
            ),
            sec_style,
        ),
        Spacer(1, 3),
    ]

    # Section 1: Executive Breakdown by Status & Category
    cat_rank = {c: i for i, c in enumerate(_PDF_CAT_ORDER)}
    st_rank = {s: i for i, s in enumerate(_ZERO_PP_PDF_STATUS_ORDER)}
    combos = sorted(
        sub[["status_clean", "category_clean"]]
        .drop_duplicates()
        .itertuples(index=False, name=None),
        key=lambda pair: (
            st_rank.get(pair[0], 999),
            cat_rank.get(pair[1], 999),
            pair[1],
        ),
    )

    s1_headers = (
        [
            "الحالة",
            "الفئة",
            "فارغ (Empty)",
            "صفر (0 EGP)",
            "إجمالي الرؤوس",
            "إيراد المبيعات (ج.م)",
            "أرقام التاج الدقيقة (tag_no)",
        ]
        if is_arabic
        else [
            "Status",
            "Category",
            "Empty (Blank)",
            "Zero (0 EGP)",
            "Total Head",
            "Sale Revenue (EGP)",
            "Exact Tag Numbers (tag_no)",
        ]
    )
    s1_weights = [1.1, 1.25, 0.75, 0.75, 0.75, 0.95, 3.65]
    disp_s1h = list(reversed(s1_headers)) if is_arabic else s1_headers
    w_s1 = list(reversed(s1_weights)) if is_arabic else s1_weights
    tot_ws1 = sum(w_s1)
    s1_widths = [avail_w * (w / tot_ws1) for w in w_s1]

    s1_data = [[Paragraph(_shape_text(h, is_arabic), hdr_style) for h in disp_s1h]]
    for st_v, cat_v in combos:
        c_grp = sub[(sub["status_clean"] == st_v) & (sub["category_clean"] == cat_v)]
        emp_n = int(c_grp["pp_raw_is_null"].sum())
        zer_n = int((~c_grp["pp_raw_is_null"]).sum())
        rev_n = float(c_grp["sp_num"].fillna(0.0).sum())
        tags_s = ", ".join(f"#{t}" for t in c_grp["tag_clean"].tolist())
        r_vals = [
            st_v,
            cat_v,
            f"{emp_n:,}",
            f"{zer_n:,}",
            f"{len(c_grp):,}",
            f"{rev_n:,.0f}",
            tags_s,
        ]
        r_disp = list(reversed(r_vals)) if is_arabic else r_vals
        s1_data.append(
            [Paragraph(_shape_text(v, is_arabic), cell_style) for v in r_disp]
        )

    act_c = int((sub["status_clean"] == "Active/Healthy").sum())
    sl_c = int((sub["status_clean"] == "Slaughtered").sum())
    so_c = int((sub["status_clean"] == "Sold").sum())
    sl_rev = float(
        sub[sub["status_clean"] == "Slaughtered"]["sp_num"].fillna(0.0).sum()
    )
    so_rev = float(sub[sub["status_clean"] == "Sold"]["sp_num"].fillna(0.0).sum())
    tot_emp = int(sub["pp_raw_is_null"].sum())
    tot_zer = int((~sub["pp_raw_is_null"]).sum())
    tot_rev = float(sub["sp_num"].fillna(0.0).sum())

    s1_tot_vals = [
        "إجمالي المجموعة المستهدفة" if is_arabic else "TOTAL TARGET COHORT",
        "جميع الفئات" if is_arabic else "All Categories",
        f"{tot_emp:,}",
        f"{tot_zer:,}",
        f"{len(sub):,}",
        f"{tot_rev:,.0f}",
        (
            f"{act_c} نشط/سليم | {sl_c} مذبوح ({sl_rev:,.0f} ج.م) | {so_c} مباع"
            f" ({so_rev:,.0f} ج.م)"
            if is_arabic
            else (
                f"{act_c} Active/Healthy | {sl_c} Slaughtered ({sl_rev:,.0f}"
                f" EGP) | {so_c} Sold ({so_rev:,.0f} EGP)"
            )
        ),
    ]
    s1_tot_disp = list(reversed(s1_tot_vals)) if is_arabic else s1_tot_vals
    s1_data.append(
        [Paragraph(_shape_text(v, is_arabic), tot_style) for v in s1_tot_disp]
    )

    s1_tbl = Table(s1_data, colWidths=s1_widths, repeatRows=1)
    s1_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -2),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#D9E1F2")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    story.append(s1_tbl)
    story.append(Spacer(1, 7))

    # Section 2: Key Audit Flags
    flag_rows = _build_zero_pp_flag_rows(sub, sync_col, is_arabic)
    if flag_rows:
        story.append(
            Paragraph(
                _shape_text(
                    (
                        f"2. أبرز تنبيهات التدقيق في هذه المجموعة ({len(sub)} رأس)"
                        if is_arabic
                        else (
                            f"2. KEY AUDIT FLAGS IDENTIFIED IN THIS {len(sub)}-HEAD"
                            " COHORT"
                        )
                    ),
                    is_arabic,
                ),
                sec_style,
            )
        )
        story.append(Spacer(1, 3))

        f_headers = (
            [
                "الأولوية",
                "رقم التاج",
                "الحالة / الفئة",
                "نتيجة التدقيق والإجراء المطلوب",
            ]
            if is_arabic
            else [
                "Priority",
                "Tag #",
                "Status / Category",
                "Audit Finding & Action Required",
            ]
        )
        f_weights = [0.85, 1.25, 1.85, 4.05]
        disp_fh = list(reversed(f_headers)) if is_arabic else f_headers
        w_f = list(reversed(f_weights)) if is_arabic else f_weights
        tot_wf = sum(w_f)
        f_widths = [avail_w * (w / tot_wf) for w in w_f]

        f_data = [[Paragraph(_shape_text(h, is_arabic), hdr_style) for h in disp_fh]]
        for fr in flag_rows:
            fr_disp = list(reversed(fr)) if is_arabic else fr
            f_data.append(
                [Paragraph(_shape_text(v, is_arabic), cell_style) for v in fr_disp]
            )

        f_tbl = Table(f_data, colWidths=f_widths, repeatRows=1)
        f_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#FFFBEB")],
                    ),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E0")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        story.append(f_tbl)
        story.append(Spacer(1, 7))

    # Section 3: Complete Itemized Register
    story.append(
        Paragraph(
            _shape_text(
                (
                    f"3. السجل التفصيلي الكامل — جميع السجلات ({len(sub)} رأس)"
                    " مرتبة واحداً تلو الآخر"
                    if is_arabic
                    else (
                        "3. COMPLETE ITEMIZED REGISTER — ALL"
                        f" {len(sub)} TAGS SORTED ONE BY ONE"
                    )
                ),
                is_arabic,
            ),
            sec_style,
        )
    )
    story.append(Spacer(1, 3))

    r_headers = (
        [
            "م",
            "رقم التاج",
            "الحالة",
            "الفئة",
            "حالة الشراء",
            "تاريخ الميلاد",
            "تاريخ التسجيل",
            "سعر البيع",
            "تاريخ البيع",
            "مزامنة",
            "ملاحظات التدقيق والتشغيل",
        ]
        if is_arabic
        else [
            "#",
            "Tag #",
            "Status",
            "Category",
            "PP Condition",
            "Birth Date",
            "Reg. Date",
            "Sale Price",
            "Sale Date",
            "Synced",
            "Audit & Operational Notes",
        ]
    )
    r_weights = [0.38, 0.62, 0.92, 1.05, 0.92, 0.82, 0.82, 0.72, 0.82, 0.55, 2.54]
    disp_rh = list(reversed(r_headers)) if is_arabic else r_headers
    w_r = list(reversed(r_weights)) if is_arabic else r_weights
    tot_wr = sum(w_r)
    r_widths = [avail_w * (w / tot_wr) for w in w_r]

    r_data = [[Paragraph(_shape_text(h, is_arabic), hdr_style) for h in disp_rh]]
    for row_num, (_, r) in enumerate(sub.iterrows(), start=1):
        bdt_s = (
            r["birth_dt"].strftime("%Y-%m-%d") if pd.notna(r.get("birth_dt")) else ""
        )
        reg_s = ""
        if reg_col and pd.notna(r.get(reg_col)):
            reg_dt = pd.to_datetime(str(r.get(reg_col)), errors="coerce")
            reg_s = (
                reg_dt.strftime("%Y-%m-%d")
                if isinstance(reg_dt, pd.Timestamp)
                else str(r.get(reg_col))
            )
        sp_s = (
            f"{float(r['sp_num']):,.0f}"
            if (not r.get("sp_raw_is_null", True) and pd.notna(r.get("sp_num")))
            else ""
        )
        sale_s = r["sale_dt"].strftime("%Y-%m-%d") if pd.notna(r.get("sale_dt")) else ""
        sync_s = _fmt_sync_pdf(r.get(sync_col) if sync_col else None, is_arabic)
        note_s = _zero_pp_pdf_note(r, is_arabic)

        row_vals = [
            str(row_num),
            f"#{str(r['tag_clean']).lstrip('#')}",
            r["status_clean"],
            r["category_clean"],
            r["pp_condition"],
            bdt_s,
            reg_s,
            sp_s,
            sale_s,
            sync_s,
            note_s,
        ]
        row_disp = list(reversed(row_vals)) if is_arabic else row_vals
        r_data.append(
            [Paragraph(_shape_text(v, is_arabic), cell_style) for v in row_disp]
        )

    r_tbl = Table(r_data, colWidths=r_widths, repeatRows=1)
    r_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    story.append(r_tbl)

    footer_txt = (
        f"تقرير تدقيق أسعار الشراء الصفرية والفارغة ({len(sub)} رأس) —"
        " المصدر: Supabase (public.herd)"
        if is_arabic
        else (
            f"Herd Zero & Empty Purchase Price Audit ({len(sub)} Head) — Source:"
            " Supabase (public.herd)"
        )
    )
    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedLandscapeCanvas(
            *args, footer_left=footer_txt, is_arabic=is_arabic, **kwargs
        ),
    )
    return buf.getvalue()


_LAMB_PDF_CATEGORIES = ["(Small) (Female)", "(Small) (Male)"]
_LAMB_PDF_AR_MONTHS = {
    1: "يناير",
    2: "فبراير",
    3: "مارس",
    4: "أبريل",
    5: "مايو",
    6: "يونيو",
    7: "يوليو",
    8: "أغسطس",
    9: "سبتمبر",
    10: "أكتوبر",
    11: "نوفمبر",
    12: "ديسمبر",
}


def _lamb_pdf_ensure_month(df: pd.DataFrame, is_arabic: bool = False) -> pd.DataFrame:
    out = df.copy()

    def _fmt_p(p: pd.Period) -> str:
        if p is pd.NaT:
            return ""
        if is_arabic:
            return f"{_LAMB_PDF_AR_MONTHS.get(p.month, str(p.month))} {p.year}"
        return p.strftime("%B %Y")

    dt_series = None
    for col in ("birth_dt", "birth_date", "birth_month"):
        if col in out.columns:
            parsed = pd.to_datetime(out[col], errors="coerce")
            if parsed.notna().any():
                dt_series = parsed
                break

    if dt_series is not None:
        periods = dt_series.dt.to_period("M")
        out["_b_ord"] = [
            int(p.ordinal) if p is not pd.NaT else -999999 for p in periods
        ]
        out["_b_month"] = [_fmt_p(p) if p is not pd.NaT else "" for p in periods]
    else:
        out["_b_ord"] = -999999
        out["_b_month"] = ""
    return out


def _lamb_pdf_sort_cohort(
    df_sub: pd.DataFrame, is_arabic: bool = False
) -> pd.DataFrame:
    prep = _lamb_pdf_ensure_month(df_sub, is_arabic=is_arabic)
    ordered_pos = sorted(
        range(len(prep)),
        key=lambda pos: (
            -int(prep["_b_ord"].iloc[pos]),
            0 if pd.notna(prep["tag_num"].iloc[pos]) else 1,
            (
                float(prep["tag_num"].iloc[pos])
                if pd.notna(prep["tag_num"].iloc[pos])
                else 0.0
            ),
            str(prep["tag_clean"].iloc[pos]),
        ),
    )
    return prep.iloc[ordered_pos].reset_index(drop=True)


def _lamb_pdf_note(r: pd.Series, is_arabic: bool) -> str:
    st = r["status_clean"]
    is_empty = bool(r["pp_raw_is_null"])
    pp_val = float(r["pp_num"]) if pd.notna(r.get("pp_num")) else 0.0
    b_dt = r.get("birth_dt")
    sale_dt = r.get("sale_dt")

    if st == "Died":
        if pd.notna(sale_dt):
            return (
                f"نفوق ({sale_dt.strftime('%Y-%m-%d')})"
                if is_arabic
                else f"Mortality recorded ({sale_dt.strftime('%Y-%m-%d')})"
            )
        return "نفوق مسجل" if is_arabic else "Mortality recorded"

    if st == "LostTag#":
        return (
            "تاج الأذن مفقود — يلزم فحص فعلي"
            if is_arabic
            else "Ear tag lost; physical check"
        )

    if st == "Slaughtered":
        if pd.isna(sale_dt):
            return (
                "حرج: مذبوح بدون سعر بيع أو تاريخ بيع"
                if is_arabic
                else "Missing sale price & sale date"
            )
        sp_val = float(r["sp_num"]) if pd.notna(r.get("sp_num")) else 0.0
        return (
            f"ذبح {sale_dt.strftime('%Y-%m-%d')} ({sp_val:,.0f} ج.م)"
            if is_arabic
            else f"Slaughtered {sale_dt.strftime('%Y-%m-%d')} ({sp_val:,.0f} EGP)"
        )

    if pd.notna(b_dt) and b_dt.year == 2025:
        return (
            "دفعة 2025 — يرجى التحقق من الفئة"
            if is_arabic
            else "2025 cohort; verify adult status"
        )

    if is_empty:
        return (
            "حمل مولود بالمزرعة (سعر شراء فارغ)"
            if is_arabic
            else "Farm-born lamb (blank PP)"
        )
    if pp_val > 0:
        return (
            f"حمل مشترى ({pp_val:,.0f} ج.م)"
            if is_arabic
            else f"Purchased lamb ({pp_val:,.0f} EGP)"
        )
    return "إنتاج المزرعة (0 ج.م)" if is_arabic else "Home-bred cohort (0 EGP)"


def build_lambs_pdf(df_live: pd.DataFrame, is_arabic: bool = False) -> bytes:
    buf = BytesIO()
    cutoff_str = pd.Timestamp.today().strftime("%d-%m-%Y")

    lambs_raw = df_live[df_live["category_clean"].isin(_LAMB_PDF_CATEGORIES)].copy()
    lambs_all = _lamb_pdf_sort_cohort(lambs_raw, is_arabic=is_arabic)
    fem_df = _lamb_pdf_sort_cohort(
        lambs_raw[lambs_raw["category_clean"] == "(Small) (Female)"].copy(),
        is_arabic=is_arabic,
    )
    male_df = _lamb_pdf_sort_cohort(
        lambs_raw[lambs_raw["category_clean"] == "(Small) (Male)"].copy(),
        is_arabic=is_arabic,
    )

    reg_col = _pick_first_col_pdf(
        df_live, ["reg_date", "registration_date", "created_at"]
    )

    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=20,
        rightMargin=20,
        topMargin=18,
        bottomMargin=30,
    )
    avail_w = landscape(A4)[0] - 40
    styles = getSampleStyleSheet()
    align_code = 2 if is_arabic else 0

    banner_main = ParagraphStyle(
        "LambBannerMain",
        parent=styles["Heading1"],
        fontName=_FONT_NAME,
        fontSize=12.0,
        leading=14.5,
        textColor=colors.white,
        alignment=align_code,
    )
    banner_sub = ParagraphStyle(
        "LambBannerSub",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=8.5,
        leading=11.0,
        textColor=colors.HexColor("#E2E8F0"),
        alignment=align_code,
    )
    note_style = ParagraphStyle(
        "LambNoteBox",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=8.2,
        leading=10.8,
        textColor=colors.HexColor("#1E293B"),
        alignment=align_code,
    )
    sec_style = ParagraphStyle(
        "LambSec",
        parent=styles["Heading2"],
        fontName=_FONT_NAME,
        fontSize=9.8,
        leading=12.5,
        textColor=colors.HexColor("#1B365D"),
        alignment=align_code,
    )
    sub_sec_style = ParagraphStyle(
        "LambSubSec",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=8.2,
        leading=10.5,
        textColor=colors.HexColor("#4A5568"),
        alignment=align_code,
    )
    hdr_style = ParagraphStyle(
        "LambHdr",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.2,
        leading=9.0,
        textColor=colors.white,
        alignment=align_code,
    )
    cell_style = ParagraphStyle(
        "LambCell",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.0,
        leading=8.6,
        textColor=colors.HexColor("#1A202C"),
        alignment=align_code,
    )
    tot_style = ParagraphStyle(
        "LambTot",
        parent=styles["Normal"],
        fontName=_FONT_NAME,
        fontSize=7.2,
        leading=9.0,
        textColor=colors.HexColor("#1B365D"),
        alignment=align_code,
    )

    top_title = (
        "تقرير الحملان حديثة الولادة: (Small) (Female) و (Small) (Male)"
        if is_arabic
        else "Newly Born Lambs Report: (Small) (Female) & (Small) (Male)"
    )
    sub_title = (
        f"المصدر: Supabase (public.herd) ({cutoff_str}) | النطاق: جميع سجلات"
        f" الحملان ({len(lambs_all)} رأس) | الترتيب: شهر الميلاد (تنازلي) ← رقم"
        " التاج (تصاعدي)"
        if is_arabic
        else (
            f"Source: Supabase (public.herd) ({cutoff_str}) | Scope: All"
            f" {len(lambs_all)} Lamb Records Across All Statuses | Sorting: Birth"
            " Month (Descending) -> Tag # (Ascending)"
        )
    )
    banner_tbl = Table(
        [
            [Paragraph(_shape_text(top_title, is_arabic), banner_main)],
            [Paragraph(_shape_text(sub_title, is_arabic), banner_sub)],
        ],
        colWidths=[avail_w],
    )
    banner_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#1B365D")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (0, 0), 7),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                ("TOPPADDING", (0, 1), (0, 1), 1),
                ("BOTTOMPADDING", (0, 1), (0, 1), 7),
            ]
        )
    )

    act_n = int((lambs_all["status_clean"] == "Active/Healthy").sum())
    lost_n = int((lambs_all["status_clean"] == "LostTag#").sum())
    died_n = int((lambs_all["status_clean"] == "Died").sum())
    sl_n = int((lambs_all["status_clean"] == "Slaughtered").sum())

    integrity_text = (
        f"ملاحظة النطاق وسلامة البيانات: يغطي هذا التقرير جميع السجلات المصنفة"
        f" (Small) (Female) ({len(fem_df)} رأس) و (Small) (Male) ({len(male_df)}"
        f" رأس)، بإجمالي {len(lambs_all)} رأس وتشمل: نشط/سليم ({act_n})، تاج"
        f" مفقود ({lost_n})، نافق ({died_n})، ومذبوح ({sl_n})."
        if is_arabic
        else (
            "Scope & Data Integrity Note: This report covers all records"
            f" categorized as (Small) (Female) ({len(fem_df)} head) and (Small)"
            f" (Male) ({len(male_df)} head), totaling {len(lambs_all)} head"
            f" across Active/Healthy ({act_n}), LostTag# ({lost_n}), Died"
            f" ({died_n}), and Slaughtered ({sl_n})."
        )
    )
    note_box = Table(
        [[Paragraph(_shape_text(integrity_text, is_arabic), note_style)]],
        colWidths=[avail_w],
    )
    note_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EDF2F7")),
                ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#1B365D")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )

    story = [
        banner_tbl,
        Spacer(1, 5),
        note_box,
        Spacer(1, 7),
        Paragraph(
            _shape_text(
                (
                    "1. ملخص التوزيع الشهري (مرتب تنازلياً حسب شهر الميلاد)"
                    if is_arabic
                    else (
                        "1. Monthly Distribution Summary (Sorted Descending by"
                        " Birth Month)"
                    )
                ),
                is_arabic,
            ),
            sec_style,
        ),
        Spacer(1, 3),
    ]

    # Section 1: Monthly Distribution Summary
    m_headers = (
        [
            "شهر الميلاد",
            "إناث نشط",
            "إناث أخرى*",
            "إجمالي الإناث",
            "ذكور نشط",
            "ذكور أخرى*",
            "إجمالي الذكور",
            "الإجمالي المشترك",
        ]
        if is_arabic
        else [
            "Birth Month",
            "Female Active",
            "Female Other*",
            "Female Total",
            "Male Active",
            "Male Other*",
            "Male Total",
            "Combined Total",
        ]
    )
    m_weights = [1.5, 0.9, 0.9, 0.95, 0.9, 0.9, 0.95, 1.0]
    disp_mh = list(reversed(m_headers)) if is_arabic else m_headers
    w_m = list(reversed(m_weights)) if is_arabic else m_weights
    tot_wm = sum(w_m)
    m_widths = [avail_w * (w / tot_wm) for w in w_m]

    months_desc = [m for m in lambs_all["_b_month"].drop_duplicates().tolist() if m]
    m_data = [[Paragraph(_shape_text(h, is_arabic), hdr_style) for h in disp_mh]]

    for m_lbl in months_desc:
        m_grp = lambs_all[lambs_all["_b_month"] == m_lbl]
        f_grp = m_grp[m_grp["category_clean"] == "(Small) (Female)"]
        m_grp_m = m_grp[m_grp["category_clean"] == "(Small) (Male)"]

        fa = int((f_grp["status_clean"] == "Active/Healthy").sum())
        ft = len(f_grp)
        fo = ft - fa

        ma = int((m_grp_m["status_clean"] == "Active/Healthy").sum())
        mt = len(m_grp_m)
        mo = mt - ma

        comb = ft + mt
        r_vals = [
            m_lbl,
            str(fa),
            str(fo),
            str(ft),
            str(ma),
            str(mo),
            str(mt),
            str(comb),
        ]
        r_disp = list(reversed(r_vals)) if is_arabic else r_vals
        m_data.append(
            [Paragraph(_shape_text(v, is_arabic), cell_style) for v in r_disp]
        )

    fa_tot = int((fem_df["status_clean"] == "Active/Healthy").sum())
    ft_tot = len(fem_df)
    fo_tot = ft_tot - fa_tot
    ma_tot = int((male_df["status_clean"] == "Active/Healthy").sum())
    mt_tot = len(male_df)
    mo_tot = mt_tot - ma_tot
    comb_tot = len(lambs_all)

    m_tot_vals = [
        "إجمالي جميع الدفعات" if is_arabic else "Total All Cohorts",
        str(fa_tot),
        str(fo_tot),
        str(ft_tot),
        str(ma_tot),
        str(mo_tot),
        str(mt_tot),
        str(comb_tot),
    ]
    m_tot_disp = list(reversed(m_tot_vals)) if is_arabic else m_tot_vals
    m_data.append([Paragraph(_shape_text(v, is_arabic), tot_style) for v in m_tot_disp])

    m_tbl = Table(m_data, colWidths=m_widths, repeatRows=1)
    m_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -2),
                    [colors.white, colors.HexColor("#F7FAFC")],
                ),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#D9E1F2")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    story.append(m_tbl)
    story.append(Spacer(1, 3))

    f_lost = int(((fem_df["status_clean"] == "LostTag#")).sum())
    f_died = int((fem_df["status_clean"] == "Died").sum())
    f_sl = int((fem_df["status_clean"] == "Slaughtered").sum())
    m_lost = int((male_df["status_clean"] == "LostTag#").sum())
    m_died = int((male_df["status_clean"] == "Died").sum())
    m_sl = int((male_df["status_clean"] == "Slaughtered").sum())

    foot_note = (
        f"*الحالات الأخرى تشمل: إناث ({f_lost} تاج مفقود، {f_died} نافق،"
        f" {f_sl} مذبوح = {fo_tot}) وذكور ({m_lost} تاج مفقود، {m_died} نافق،"
        f" {m_sl} مذبوح = {mo_tot})."
        if is_arabic
        else (
            "*Other statuses include: Female"
            f" ({f_lost} LostTag#, {f_died} Died, {f_sl} Slaughtered ="
            f" {fo_tot}) and Male ({m_lost} LostTag#, {m_died} Died, {m_sl}"
            f" Slaughtered = {mo_tot})."
        )
    )
    story.append(Paragraph(_shape_text(foot_note, is_arabic), sub_sec_style))
    story.append(Spacer(1, 8))

    def _append_cohort_section(sec_title: str, sec_sub: str, cohort_df: pd.DataFrame):
        story.append(Paragraph(_shape_text(sec_title, is_arabic), sec_style))
        story.append(Paragraph(_shape_text(sec_sub, is_arabic), sub_sec_style))
        story.append(Spacer(1, 3))

        c_headers = (
            [
                "م",
                "رقم التاج",
                "شهر الميلاد",
                "تاريخ الميلاد",
                "تاريخ التسجيل",
                "الحالة",
                "الشراء (ج.م)",
                "ملاحظات / أصل الدفعة",
            ]
            if is_arabic
            else [
                "#",
                "Tag #",
                "Birth Month",
                "Birth Date",
                "Reg. Date",
                "Status",
                "Purchase (EGP)",
                "Notes / Cohort Origin",
            ]
        )
        c_weights = [0.45, 0.75, 1.15, 0.95, 0.95, 1.05, 0.85, 2.10]
        disp_ch = list(reversed(c_headers)) if is_arabic else c_headers
        w_c = list(reversed(c_weights)) if is_arabic else c_weights
        tot_wc = sum(w_c)
        c_widths = [avail_w * (w / tot_wc) for w in w_c]

        c_data = [[Paragraph(_shape_text(h, is_arabic), hdr_style) for h in disp_ch]]
        for row_num, (_, r) in enumerate(cohort_df.iterrows(), start=1):
            bdt_s = (
                r["birth_dt"].strftime("%Y-%m-%d")
                if pd.notna(r.get("birth_dt"))
                else ""
            )
            reg_s = ""
            if reg_col and pd.notna(r.get(reg_col)):
                reg_value = r.get(reg_col)
                reg_dt = (
                    pd.to_datetime(reg_value, errors="coerce")
                    if reg_value is not None
                    else pd.NaT
                )
                reg_s = (
                    reg_dt.strftime("%Y-%m-%d")
                    if isinstance(reg_dt, pd.Timestamp)
                    else str(r.get(reg_col))
                )
            pp_s = (
                ("فارغ" if is_arabic else "Blank")
                if bool(r["pp_raw_is_null"])
                else (
                    f"{float(r['pp_num']):,.0f}" if pd.notna(r.get("pp_num")) else "0"
                )
            )
            note_s = _lamb_pdf_note(r, is_arabic)

            r_vals = [
                str(row_num),
                f"#{str(r['tag_clean']).lstrip('#')}",
                str(r.get("_b_month") or ""),
                bdt_s,
                reg_s,
                r["status_clean"],
                pp_s,
                note_s,
            ]
            r_disp = list(reversed(r_vals)) if is_arabic else r_vals
            c_data.append(
                [Paragraph(_shape_text(v, is_arabic), cell_style) for v in r_disp]
            )

        c_tbl = Table(c_data, colWidths=c_widths, repeatRows=1)
        c_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#F7FAFC")],
                    ),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E0")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                ]
            )
        )
        story.append(c_tbl)
        story.append(Spacer(1, 8))

    _append_cohort_section(
        sec_title=(
            f"2. الفئة أ: (Small) (Female) — جميع السجلات ({len(fem_df)} رأس)"
            if is_arabic
            else f"2. Category A: (Small) (Female) - All {len(fem_df)} Records"
        ),
        sec_sub=(
            "مرتبة تنازلياً حسب شهر الميلاد وتصاعدياً حسب رقم التاج داخل كل شهر."
            if is_arabic
            else (
                "Sorted descending by birth month and ascending by Tag # within"
                " each month."
            )
        ),
        cohort_df=fem_df,
    )

    _append_cohort_section(
        sec_title=(
            f"3. الفئة ب: (Small) (Male) — جميع السجلات ({len(male_df)} رأس)"
            if is_arabic
            else f"3. Category B: (Small) (Male) - All {len(male_df)} Records"
        ),
        sec_sub=(
            "مرتبة تنازلياً حسب شهر الميلاد وتصاعدياً حسب رقم التاج داخل كل شهر."
            if is_arabic
            else (
                "Sorted descending by birth month and ascending by Tag # within"
                " each month."
            )
        ),
        cohort_df=male_df,
    )

    footer_txt = (
        f"تقرير الحملان حديثة الولادة ({len(lambs_all)} رأس) — المصدر:"
        " Supabase (public.herd)"
        if is_arabic
        else (
            f"Newly Born Lambs Report ({len(lambs_all)} Head) — Source:"
            " Supabase (public.herd)"
        )
    )
    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedLandscapeCanvas(
            *args, footer_left=footer_txt, is_arabic=is_arabic, **kwargs
        ),
    )
    return buf.getvalue()
