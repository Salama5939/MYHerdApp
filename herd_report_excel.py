from io import BytesIO
import pandas as pd  # type: ignore[import]
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

NAVY_FILL = PatternFill("solid", fgColor="1B365D")
HEADER_FILL = PatternFill("solid", fgColor="2C5282")
ZEBRA_FILL = PatternFill("solid", fgColor="F7FAFC")
TOTAL_FILL = PatternFill("solid", fgColor="EDF2F7")
WHITE_BOLD = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Calibri", size=10, color="1A202C")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="1A202C")
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1B365D")


def _write_sheet(
    ws,
    title: str,
    headers: list[str],
    rows: list[list],
    totals_row: list | None = None,
    rtl: bool = False,
) -> None:
    ws.views.sheetView[0].rightToLeft = rtl
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws.row_dimensions[1].height = 24

    header_row = 3
    ws.row_dimensions[header_row].height = 22
    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=h)
        cell.fill = HEADER_FILL
        cell.font = WHITE_BOLD
        cell.alignment = Alignment(
            horizontal="right" if rtl else "left",
            vertical="center",
            wrap_text=True,
        )

    for r_offset, r_vals in enumerate(rows):
        row_num = header_row + 1 + r_offset
        ws.row_dimensions[row_num].height = 20
        fill = ZEBRA_FILL if r_offset % 2 == 1 else PatternFill(fill_type=None)
        for c_idx, val in enumerate(r_vals, start=1):
            cell = ws.cell(row=row_num, column=c_idx, value=val)
            cell.font = BODY_FONT
            if fill.fill_type:
                cell.fill = fill
            is_num = isinstance(val, (int, float)) and not isinstance(val, bool)
            cell.alignment = Alignment(
                horizontal="right" if (rtl or is_num) else "left",
                vertical="center",
                wrap_text=True,
            )
            if isinstance(val, float):
                cell.number_format = "#,##0.00"
            elif isinstance(val, int):
                cell.number_format = "#,##0"

    if totals_row is not None:
        tot_num = header_row + 1 + len(rows)
        ws.row_dimensions[tot_num].height = 22
        for c_idx, val in enumerate(totals_row, start=1):
            cell = ws.cell(row=tot_num, column=c_idx, value=val)
            cell.font = BOLD_FONT
            cell.fill = TOTAL_FILL
            is_num = isinstance(val, (int, float)) and not isinstance(val, bool)
            cell.alignment = Alignment(
                horizontal="right" if (rtl or is_num) else "left",
                vertical="center",
                wrap_text=True,
            )
            if isinstance(val, float):
                cell.number_format = "#,##0.00"
            elif isinstance(val, int):
                cell.number_format = "#,##0"

    for col in ws.columns:
        col_letter = col[0].column_letter
        max_len = max(
            (len(str(c.value)) for c in col[2:] if c.value is not None),
            default=10,
        )
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 45)


def _pick_first_col(df: pd.DataFrame, candidates: list[str]) -> str | None:
    for c in candidates:
        if c in df.columns:
            return c
    return None


def _fmt_sync_val(val, is_arabic: bool) -> str:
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


def _is_unsynced_val(val) -> bool:
    if val is None or pd.isna(val):
        return True
    if isinstance(val, bool):
        return not val
    return str(val).strip().lower() in ("", "false", "f", "0", "no", "n")


def _age_months_num(row) -> float | None:
    bdt = row.get("birth_dt")
    if pd.isna(bdt):
        return None
    end_dt = (
        row.get("sale_dt")
        if row.get("status_clean")
        in ("Sold", "Slaughtered", "Died", "Zakate", "Donate")
        and pd.notna(row.get("sale_dt"))
        else pd.Timestamp.today().normalize()
    )
    days = max(0, int((end_dt - bdt).days))
    return round(days / 30.4375, 1)


# from openpyxl.utils import get_column_letter

_MASTER_CAT_ORDER = [
    "Ewes",
    "Pregnant",
    "(Small) (Female)",
    "(Small) (Male)",
    "Fattening",
    "Permanent Sire",
]

_MASTER_STATUS_ORDER = [
    "Active/Healthy",
    "Slaughtered",
    "Sold",
    "LostTag#",
    "Died",
    "Zakate",
    "Donate",
]

_STATUS_COLOR_MAP = {
    "Active/Healthy": PatternFill("solid", fgColor="E6FFFA"),
    "Slaughtered": PatternFill("solid", fgColor="FFF5F5"),
    "Sold": PatternFill("solid", fgColor="EBF8FF"),
    "LostTag#": PatternFill("solid", fgColor="FEFCBF"),
    "Died": PatternFill("solid", fgColor="EDF2F7"),
    "Zakate": PatternFill("solid", fgColor="FAF5FF"),
    "Donate": PatternFill("solid", fgColor="F0FFF4"),
}

_COHORT_BANNER_FILL = PatternFill("solid", fgColor="D9E1F2")
_COHORT_BANNER_FONT = Font(name="Calibri", size=10, bold=True, color="1B365D")
_SUB_BANNER_FILL = PatternFill("solid", fgColor="1B365D")
_SUB_BANNER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")


def _safe_sheet_title(raw_title: str, used_titles: set[str]) -> str:
    cleaned = raw_title
    for ch in ["\\", "/", "?", "*", ":", "[", "]"]:
        cleaned = cleaned.replace(ch, "_")
    cleaned = cleaned.strip("_ ") or "Sheet"
    base = cleaned[:31]
    candidate = base
    counter = 2
    while candidate in used_titles:
        suffix = f"_{counter}"
        candidate = f"{base[: 31 - len(suffix)]}{suffix}"
        counter += 1
    used_titles.add(candidate)
    return candidate


def _style_cell_value(cell, val, rtl: bool = False, bold: bool = False) -> None:
    cell.value = val
    cell.font = BOLD_FONT if bold else BODY_FONT
    is_num = isinstance(val, (int, float)) and not isinstance(val, bool)
    is_formula = isinstance(val, str) and val.startswith("=")
    cell.alignment = Alignment(
        horizontal="right" if (rtl or is_num or is_formula) else "left",
        vertical="center",
        wrap_text=True,
    )
    if isinstance(val, float) or (
        is_formula and "EGP" in str(cell.parent.title if cell.parent else "")
    ):
        cell.number_format = "#,##0.00"
    elif isinstance(val, int) or is_formula:
        cell.number_format = "#,##0"


def _auto_fit_columns(ws, min_w: int = 11, max_w: int = 46) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        longest = 0
        for cell in col:
            v = cell.value
            if v is None or (isinstance(v, str) and v.startswith("=")):
                continue
            longest = max(longest, len(str(v)))
        ws.column_dimensions[col_letter].width = min(max(longest + 4, min_w), max_w)


def _write_register_rows_with_formulas(
    ws,
    title: str,
    subtitle: str,
    df_subset: pd.DataFrame,
    reg_col: str | None,
    sync_col: str | None,
    rtl: bool = False,
    include_category_col: bool = True,
) -> None:
    ws.views.sheetView[0].rightToLeft = rtl

    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws.row_dimensions[1].height = 24

    ws["A2"] = subtitle
    ws["A2"].font = BODY_FONT
    ws["A2"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws.row_dimensions[2].height = 18

    if include_category_col:
        headers = (
            [
                "م",
                "رقم التاج",
                "الفئة",
                "الحالة",
                "تاريخ الميلاد",
                "تاريخ التسجيل",
                "العمر (شهر)",
                "سعر الشراء (ج.م)",
                "سعر البيع (ج.م)",
                "تاريخ البيع",
                "الهامش (ج.م)",
                "مزامنة القيود",
                "ملاحظات التدقيق",
            ]
            if rtl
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
                "Synced",
                "Audit Notes",
            ]
        )
        col_pp = 8
        col_sp = 9
        col_gm = 11
    else:
        headers = (
            [
                "م",
                "رقم التاج",
                "الحالة",
                "تاريخ الميلاد",
                "تاريخ التسجيل",
                "العمر (شهر)",
                "سعر الشراء (ج.م)",
                "سعر البيع (ج.م)",
                "تاريخ البيع",
                "الهامش (ج.م)",
                "مزامنة القيود",
                "ملاحظات التدقيق",
            ]
            if rtl
            else [
                "#",
                "Tag #",
                "Status",
                "Birth Date",
                "Reg. Date",
                "Age (Mo)",
                "Purchase (EGP)",
                "Sale Price (EGP)",
                "Sale Date",
                "Margin (EGP)",
                "Synced",
                "Audit Notes",
            ]
        )
        col_pp = 7
        col_sp = 8
        col_gm = 10

    num_cols = len(headers)
    curr_row = 4

    cat_rank_map = {c: i for i, c in enumerate(_MASTER_CAT_ORDER)}
    st_rank_map = {s: i for i, s in enumerate(_MASTER_STATUS_ORDER)}

    def _row_sort_key(pos: int) -> tuple:
        category = df_subset["category_clean"].iloc[pos]
        status = df_subset["status_clean"].iloc[pos]
        tag_num = df_subset["tag_num"].iloc[pos]
        tag_clean = df_subset["tag_clean"].iloc[pos]

        return (
            cat_rank_map.get(category, 999),
            st_rank_map.get(status, 999),
            0 if pd.notna(tag_num) else 1,
            float(tag_num) if pd.notna(tag_num) else 0.0,
            str(tag_clean),
        )

    ordered_positions = sorted(range(len(df_subset)), key=_row_sort_key)
    df_ordered = df_subset.iloc[ordered_positions]

    groups: list[tuple[str, str, pd.DataFrame]] = []
    for c_name in list(
        dict.fromkeys(
            [c for c in _MASTER_CAT_ORDER if c in df_ordered["category_clean"].values]
            + [
                c
                for c in df_ordered["category_clean"].unique()
                if c not in _MASTER_CAT_ORDER
            ]
        )
    ):
        c_df = df_ordered[df_ordered["category_clean"] == c_name]
        for s_name in list(
            dict.fromkeys(
                [s for s in _MASTER_STATUS_ORDER if s in c_df["status_clean"].values]
                + [
                    s
                    for s in c_df["status_clean"].unique()
                    if s not in _MASTER_STATUS_ORDER
                ]
            )
        ):
            s_df = c_df[c_df["status_clean"] == s_name]
            if not s_df.empty:
                groups.append((c_name, s_name, s_df))

    subtotal_rows: list[int] = []
    seq = 0

    for c_name, s_name, grp in groups:
        grp_pp_sum = float(grp["pp_num"].fillna(0.0).sum())
        grp_sp_sum = float(grp["sp_num"].fillna(0.0).sum())
        tags_preview = ", ".join(f"#{t}" for t in grp["tag_clean"].tolist()[:8])
        if len(grp) > 8:
            tags_preview += f" (+{len(grp) - 8})"

        banner_text = (
            f"مجموعة: {c_name} | الحالة: {s_name} — {len(grp)} رأس | الشراء: {grp_pp_sum:,.0f} ج.م | البيع: {grp_sp_sum:,.0f} ج.م | التاجات: {tags_preview}"
            if rtl
            else f"COHORT: {c_name.upper()} | STATUS: {s_name.upper()} — {len(grp)} Head | Purchase Cost: {grp_pp_sum:,.0f} EGP | Sale Revenue: {grp_sp_sum:,.0f} EGP | Tags: {tags_preview}"
        )
        ws.cell(row=curr_row, column=1, value=banner_text)
        ws.merge_cells(
            start_row=curr_row, start_column=1, end_row=curr_row, end_column=num_cols
        )
        for c_i in range(1, num_cols + 1):
            b_cell = ws.cell(row=curr_row, column=c_i)
            b_cell.fill = _COHORT_BANNER_FILL
            b_cell.font = _COHORT_BANNER_FONT
            b_cell.alignment = Alignment(
                horizontal="right" if rtl else "left", vertical="center"
            )
        ws.row_dimensions[curr_row].height = 20
        curr_row += 1

        ws.row_dimensions[curr_row].height = 22
        for c_i, h in enumerate(headers, start=1):
            h_cell = ws.cell(row=curr_row, column=c_i, value=h)
            h_cell.fill = HEADER_FILL
            h_cell.font = WHITE_BOLD
            h_cell.alignment = Alignment(
                horizontal="right" if rtl else "left",
                vertical="center",
                wrap_text=True,
            )
        curr_row += 1

        data_start_row = curr_row
        for _, r in grp.iterrows():
            seq += 1
            ws.row_dimensions[curr_row].height = 19
            pp_val = round(float(r["pp_num"]), 2) if pd.notna(r.get("pp_num")) else 0.0
            sp_val = (
                round(float(r["sp_num"]), 2)
                if (not r.get("sp_raw_is_null", True) and pd.notna(r.get("sp_num")))
                else None
            )
            bdt_str = (
                r["birth_dt"].strftime("%Y-%m-%d")
                if pd.notna(r.get("birth_dt"))
                else ""
            )
            reg_str = ""
            reg_val = r.get(reg_col) if reg_col else None
            if reg_val is not None and pd.notna(reg_val):
                reg_dt = pd.to_datetime(reg_val, errors="coerce")
                reg_str = (
                    reg_dt.strftime("%Y-%m-%d")
                    if isinstance(reg_dt, pd.Timestamp)
                    else str(r.get(reg_col))
                )
            sale_str = (
                r["sale_dt"].strftime("%Y-%m-%d") if pd.notna(r.get("sale_dt")) else ""
            )
            age_m = _age_months_num(r)
            sync_str = _fmt_sync_val(r.get(sync_col) if sync_col else None, rtl)
            audit_str = str(r.get("audit_notes", r.get("audit_status_flag", "Clean")))

            pp_let = get_column_letter(col_pp)
            sp_let = get_column_letter(col_sp)
            margin_formula = (
                f"={sp_let}{curr_row}-{pp_let}{curr_row}"
                if (r["status_clean"] in ("Sold", "Slaughtered") and sp_val is not None)
                else ""
            )

            if include_category_col:
                row_vals = [
                    seq,
                    f"#{r['tag_clean']}",
                    r["category_clean"],
                    r["status_clean"],
                    bdt_str,
                    reg_str,
                    age_m if age_m is not None else "",
                    pp_val,
                    sp_val if sp_val is not None else "",
                    sale_str,
                    margin_formula,
                    sync_str,
                    audit_str,
                ]
            else:
                row_vals = [
                    seq,
                    f"#{r['tag_clean']}",
                    r["status_clean"],
                    bdt_str,
                    reg_str,
                    age_m if age_m is not None else "",
                    pp_val,
                    sp_val if sp_val is not None else "",
                    sale_str,
                    margin_formula,
                    sync_str,
                    audit_str,
                ]

            st_fill = _STATUS_COLOR_MAP.get(r["status_clean"])
            for c_i, val in enumerate(row_vals, start=1):
                cell = ws.cell(row=curr_row, column=c_i)
                _style_cell_value(cell, val, rtl=rtl, bold=False)
                if st_fill and (
                    (include_category_col and c_i == 4)
                    or (not include_category_col and c_i == 3)
                ):
                    cell.fill = st_fill
                elif seq % 2 == 0:
                    cell.fill = ZEBRA_FILL
            curr_row += 1

        data_end_row = curr_row - 1
        ws.row_dimensions[curr_row].height = 21
        sub_label = (
            f"إجمالي فرعي ({len(grp)}): {c_name} — {s_name}"
            if rtl
            else f"Subtotal ({len(grp)}): {c_name} | {s_name}"
        )
        for c_i in range(1, num_cols + 1):
            c_cell = ws.cell(row=curr_row, column=c_i)
            c_cell.fill = TOTAL_FILL
            c_cell.font = BOLD_FONT

        ws.cell(row=curr_row, column=2, value=sub_label)
        ws.cell(row=curr_row, column=2).alignment = Alignment(
            horizontal="right" if rtl else "left", vertical="center"
        )

        for sum_col_idx in (col_pp, col_sp, col_gm):
            col_let = get_column_letter(sum_col_idx)
            f_cell = ws.cell(
                row=curr_row,
                column=sum_col_idx,
                value=f"=SUM({col_let}{data_start_row}:{col_let}{data_end_row})",
            )
            f_cell.font = BOLD_FONT
            f_cell.number_format = "#,##0.00"
            f_cell.alignment = Alignment(horizontal="right", vertical="center")

        subtotal_rows.append(curr_row)
        curr_row += 1

    # Grand total row summing cohort subtotal cells with Excel SUM
    ws.row_dimensions[curr_row].height = 24
    grand_label = "الإجمالي العام" if rtl else "GRAND TOTAL"
    for c_i in range(1, num_cols + 1):
        g_cell = ws.cell(row=curr_row, column=c_i)
        g_cell.fill = _SUB_BANNER_FILL
        g_cell.font = _SUB_BANNER_FONT

    ws.cell(row=curr_row, column=2, value=grand_label)
    ws.cell(row=curr_row, column=3, value=f"{len(df_subset)} head")

    for sum_col_idx in (col_pp, col_sp, col_gm):
        col_let = get_column_letter(sum_col_idx)
        if subtotal_rows:
            refs = ",".join(f"{col_let}{r_idx}" for r_idx in subtotal_rows)
            formula_str = f"=SUM({refs})"
        else:
            formula_str = "=0"
        g_f_cell = ws.cell(row=curr_row, column=sum_col_idx, value=formula_str)
        g_f_cell.font = _SUB_BANNER_FONT
        g_f_cell.number_format = "#,##0.00"
        g_f_cell.alignment = Alignment(horizontal="right", vertical="center")

    _auto_fit_columns(ws)


def build_master_excel(df_live: pd.DataFrame, rtl: bool = False) -> bytes:
    wb = Workbook()
    used_sheet_titles: set[str] = set()

    # Sheet 1: Executive Matrix & Status Valuation Summary with live SUM formulas
    ws_exec = wb.active
    assert ws_exec is not None
    exec_title = _safe_sheet_title(
        "الملخص_والمصفوفة" if rtl else "Executive_Matrix", used_sheet_titles
    )
    ws_exec.title = exec_title
    ws_exec.views.sheetView[0].rightToLeft = rtl

    ws_exec["A1"] = (
        "التقرير الشامل للقطيع — مصفوفة الفئة × الحالة والملخص التنفيذي"
        if rtl
        else "FULL HERD MASTER REPORT — CATEGORY × STATUS EXECUTIVE MATRIX"
    )
    ws_exec["A1"].font = TITLE_FONT
    ws_exec["A1"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws_exec.row_dimensions[1].height = 24

    ws_exec["A2"] = (
        f"إجمالي السجلات: {len(df_live)} رأس | مصدر البيانات: public.herd (مباشر)"
        if rtl
        else f"Complete {len(df_live)}-Head Register | Categorized by (Category + Status) | Sorted Ascending by Tag # | Currency: EGP"
    )
    ws_exec["A2"].font = BODY_FONT
    ws_exec["A2"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws_exec.row_dimensions[2].height = 18

    sec1_title = (
        "1. مصفوفة أعداد القطيع والبيانات المالية حسب الفئة × الحالة (معادلات إكسل)"
        if rtl
        else "1. HERD HEADCOUNT & FINANCIAL MATRIX BY CATEGORY × STATUS (EXCEL SUM FORMULAS)"
    )
    ws_exec.cell(row=4, column=1, value=sec1_title).font = BOLD_FONT
    ws_exec.row_dimensions[4].height = 20

    m_headers = (
        [
            "الفئة",
            "نشط/سليم",
            "مذبوح",
            "مباع",
            "فقد تاج",
            "نافق",
            "زكاة",
            "إجمالي الرؤوس",
            "تكلفة النشط (ج.م)",
            "إجمالي الشراء (ج.م)",
            "المبيعات المحققة (ج.م)",
        ]
        if rtl
        else [
            "Category",
            "Active/Healthy",
            "Slaughtered",
            "Sold",
            "LostTag#",
            "Died",
            "Zakate",
            "Total Head",
            "Active Cost (EGP)",
            "Total Purchase (EGP)",
            "Realized Sales (EGP)",
        ]
    )
    ws_exec.row_dimensions[5].height = 22
    for c_i, h in enumerate(m_headers, start=1):
        hc = ws_exec.cell(row=5, column=c_i, value=h)
        hc.fill = HEADER_FILL
        hc.font = WHITE_BOLD
        hc.alignment = Alignment(
            horizontal="right" if rtl else "left", vertical="center", wrap_text=True
        )

    cats = list(
        dict.fromkeys(
            [c for c in _MASTER_CAT_ORDER if c in df_live["category_clean"].values]
            + [
                c
                for c in df_live["category_clean"].unique()
                if c not in _MASTER_CAT_ORDER
            ]
        )
    )
    m_start = 6
    for offset, cat_n in enumerate(cats):
        r_num = m_start + offset
        ws_exec.row_dimensions[r_num].height = 20
        c_sub = df_live[df_live["category_clean"] == cat_n]
        c_act = c_sub[c_sub["status_clean"] == "Active/Healthy"]

        ws_exec.cell(row=r_num, column=1, value=cat_n).font = BODY_FONT
        ws_exec.cell(row=r_num, column=1).alignment = Alignment(
            horizontal="right" if rtl else "left", vertical="center"
        )

        status_counts = [
            int((c_sub["status_clean"] == "Active/Healthy").sum()),
            int((c_sub["status_clean"] == "Slaughtered").sum()),
            int((c_sub["status_clean"] == "Sold").sum()),
            int((c_sub["status_clean"] == "LostTag#").sum()),
            int((c_sub["status_clean"] == "Died").sum()),
            int((c_sub["status_clean"] == "Zakate").sum()),
        ]
        for s_idx, cnt_val in enumerate(status_counts, start=2):
            c_cell = ws_exec.cell(row=r_num, column=s_idx, value=cnt_val)
            c_cell.font = BODY_FONT
            c_cell.number_format = "#,##0"
            c_cell.alignment = Alignment(horizontal="right", vertical="center")

        # Total Head formula across status columns B..G (cols 2..7)
        tot_h_cell = ws_exec.cell(row=r_num, column=8, value=f"=SUM(B{r_num}:G{r_num})")
        tot_h_cell.font = BOLD_FONT
        tot_h_cell.number_format = "#,##0"
        tot_h_cell.alignment = Alignment(horizontal="right", vertical="center")

        act_c_cell = ws_exec.cell(
            row=r_num,
            column=9,
            value=round(float(c_act["pp_num"].fillna(0.0).sum()), 2),
        )
        act_c_cell.font = BODY_FONT
        act_c_cell.number_format = "#,##0.00"
        act_c_cell.alignment = Alignment(horizontal="right", vertical="center")

        pur_c_cell = ws_exec.cell(
            row=r_num,
            column=10,
            value=round(float(c_sub["pp_num"].fillna(0.0).sum()), 2),
        )
        pur_c_cell.font = BODY_FONT
        pur_c_cell.number_format = "#,##0.00"
        pur_c_cell.alignment = Alignment(horizontal="right", vertical="center")

        sal_c_cell = ws_exec.cell(
            row=r_num,
            column=11,
            value=round(float(c_sub["sp_num"].fillna(0.0).sum()), 2),
        )
        sal_c_cell.font = BODY_FONT
        sal_c_cell.number_format = "#,##0.00"
        sal_c_cell.alignment = Alignment(horizontal="right", vertical="center")

    m_end = m_start + len(cats) - 1
    m_tot_row = m_end + 1
    ws_exec.row_dimensions[m_tot_row].height = 22
    for c_i in range(1, len(m_headers) + 1):
        t_cell = ws_exec.cell(row=m_tot_row, column=c_i)
        t_cell.fill = TOTAL_FILL
        t_cell.font = BOLD_FONT

    ws_exec.cell(
        row=m_tot_row,
        column=1,
        value="الإجمالي العام" if rtl else "TOTAL HERD REGISTER",
    )
    for sum_c in range(2, len(m_headers) + 1):
        col_let = get_column_letter(sum_c)
        f_cell = ws_exec.cell(
            row=m_tot_row,
            column=sum_c,
            value=f"=SUM({col_let}{m_start}:{col_let}{m_end})",
        )
        f_cell.font = BOLD_FONT
        f_cell.alignment = Alignment(horizontal="right", vertical="center")
        f_cell.number_format = "#,##0" if sum_c <= 8 else "#,##0.00"

    # Section 2: Lifecycle Summary by Status with live SUM formulas
    sec2_title_row = m_tot_row + 2
    ws_exec.row_dimensions[sec2_title_row].height = 20
    ws_exec.cell(
        row=sec2_title_row,
        column=1,
        value=(
            "2. ملخص التقييم ودورة الحياة حسب الحالة"
            if rtl
            else "2. VALUATION & LIFECYCLE SUMMARY BY STATUS"
        ),
    ).font = BOLD_FONT

    s_hdr_row = sec2_title_row + 1
    ws_exec.row_dimensions[s_hdr_row].height = 22
    s_headers = (
        [
            "الحالة",
            "عدد الرؤوس",
            "نسبة السجل",
            "تكلفة الشراء المسجلة (ج.م)",
            "المبيعات المسجلة (ج.م)",
            "الهامش المحقق (ج.م)",
        ]
        if rtl
        else [
            "Status",
            "Head Count",
            "% of Register",
            "Recorded Purchase Cost (EGP)",
            "Recorded Sale Revenue (EGP)",
            "Realized Gross Margin (EGP)",
        ]
    )
    for c_i, h in enumerate(s_headers, start=1):
        sh = ws_exec.cell(row=s_hdr_row, column=c_i, value=h)
        sh.fill = HEADER_FILL
        sh.font = WHITE_BOLD
        sh.alignment = Alignment(
            horizontal="right" if rtl else "left", vertical="center", wrap_text=True
        )

    statuses_present = list(
        dict.fromkeys(
            [s for s in _MASTER_STATUS_ORDER if s in df_live["status_clean"].values]
            + [
                s
                for s in df_live["status_clean"].unique()
                if s not in _MASTER_STATUS_ORDER
            ]
        )
    )
    s_start = s_hdr_row + 1
    for idx_s, st_n in enumerate(statuses_present):
        r_num = s_start + idx_s
        ws_exec.row_dimensions[r_num].height = 20
        s_sub = df_live[df_live["status_clean"] == st_n]
        p_cost = round(float(s_sub["pp_num"].fillna(0.0).sum()), 2)
        s_rev = round(float(s_sub["sp_num"].fillna(0.0).sum()), 2)
        gm_val = round(s_rev - p_cost, 2) if st_n in ("Sold", "Slaughtered") else 0.0

        ws_exec.cell(row=r_num, column=1, value=st_n).font = BODY_FONT
        hc_cell = ws_exec.cell(row=r_num, column=2, value=int(len(s_sub)))
        hc_cell.font = BODY_FONT
        hc_cell.number_format = "#,##0"
        hc_cell.alignment = Alignment(horizontal="right", vertical="center")

        pct_cell = ws_exec.cell(
            row=r_num, column=3, value=f"=B{r_num}/$B${s_start + len(statuses_present)}"
        )
        pct_cell.font = BODY_FONT
        pct_cell.number_format = "0.0%"
        pct_cell.alignment = Alignment(horizontal="right", vertical="center")

        pc_cell = ws_exec.cell(row=r_num, column=4, value=p_cost)
        pc_cell.font = BODY_FONT
        pc_cell.number_format = "#,##0.00"
        pc_cell.alignment = Alignment(horizontal="right", vertical="center")

        sr_cell = ws_exec.cell(row=r_num, column=5, value=s_rev)
        sr_cell.font = BODY_FONT
        sr_cell.number_format = "#,##0.00"
        sr_cell.alignment = Alignment(horizontal="right", vertical="center")

        gm_cell = ws_exec.cell(row=r_num, column=6, value=gm_val)
        gm_cell.font = BODY_FONT
        gm_cell.number_format = "#,##0.00"
        gm_cell.alignment = Alignment(horizontal="right", vertical="center")

    s_end = s_start + len(statuses_present) - 1
    s_tot_row = s_end + 1
    ws_exec.row_dimensions[s_tot_row].height = 22
    for c_i in range(1, len(s_headers) + 1):
        st_cell = ws_exec.cell(row=s_tot_row, column=c_i)
        st_cell.fill = TOTAL_FILL
        st_cell.font = BOLD_FONT

    ws_exec.cell(
        row=s_tot_row,
        column=1,
        value="إجمالي جميع الحالات" if rtl else "TOTAL ALL STATUSES",
    )
    for col_idx in (2, 3, 4, 5, 6):
        col_let = get_column_letter(col_idx)
        f_cell = ws_exec.cell(
            row=s_tot_row,
            column=col_idx,
            value=f"=SUM({col_let}{s_start}:{col_let}{s_end})",
        )
        f_cell.font = BOLD_FONT
        f_cell.alignment = Alignment(horizontal="right", vertical="center")
        if col_idx == 2:
            f_cell.number_format = "#,##0"
        elif col_idx == 3:
            f_cell.number_format = "0.0%"
        else:
            f_cell.number_format = "#,##0.00"

    _auto_fit_columns(ws_exec)

    # Sheet 2: Full Categorized Register across all cohorts
    reg_col = _pick_first_col(df_live, ["reg_date", "registration_date", "created_at"])
    sync_col = _pick_first_col(df_live, ["ledger_synced", "is_synced"])

    ws_full = wb.create_sheet()
    ws_full.title = _safe_sheet_title(
        "سجل_الفئة_والحالة" if rtl else "Full_Herd_By_Cat_Status",
        used_sheet_titles,
    )
    _write_register_rows_with_formulas(
        ws=ws_full,
        title=(
            "السجل الكامل للقطيع — جميع السجلات حسب (الفئة + الحالة)"
            if rtl
            else "COMPLETE HERD REGISTER — ALL HEAD CATEGORIZED BY (CATEGORY + STATUS)"
        ),
        subtitle=(
            "مرتب حسب الفئة والحالة ثم رقم التاج تصاعدياً مع معادلات إكسل للإجماليات"
            if rtl
            else "Grouped by Production / Lifecycle Category & Operational Status | Sorted Ascending by Tag # Within Every Cohort | Live Excel SUM Formulas"
        ),
        df_subset=df_live,
        reg_col=reg_col,
        sync_col=sync_col,
        rtl=rtl,
        include_category_col=True,
    )

    # Sheets 3+: One sheet per Category
    for cat_n in cats:
        cat_df = df_live.loc[df_live["category_clean"] == cat_n]
        if cat_df.empty:
            continue
        short_cat = (
            cat_n.replace("(Small) (Female)", "Small_Female")
            .replace("(Small) (Male)", "Small_Male")
            .replace("Permanent Sire", "Sire")
            .replace(" ", "_")
        )
        tab_label = f"{short_cat}_{len(cat_df)}"
        ws_cat = wb.create_sheet()
        ws_cat.title = _safe_sheet_title(tab_label, used_sheet_titles)
        _write_register_rows_with_formulas(
            ws=ws_cat,
            title=(
                f"سجل الفئة: {cat_n} ({len(cat_df)} رأس)"
                if rtl
                else f"CATEGORY REGISTER: {cat_n} ({len(cat_df)} Head)"
            ),
            subtitle=(
                f"مرتب حسب الحالة ثم رقم التاج تصاعدياً — الفئة: {cat_n}"
                if rtl
                else f"Filtered to Category: {cat_n} | Grouped by Operational Status | Sorted Ascending by Tag # | Live Excel SUM Formulas"
            ),
            df_subset=pd.DataFrame(cat_df),
            reg_col=reg_col,
            sync_col=sync_col,
            rtl=rtl,
            include_category_col=False,
        )

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


_ZERO_PP_STATUS_ORDER = ["Active/Healthy", "Slaughtered", "Sold"]


def _zero_pp_sort_df(df_sub: pd.DataFrame) -> pd.DataFrame:
    cat_rank = {c: i for i, c in enumerate(_MASTER_CAT_ORDER)}
    st_rank = {s: i for i, s in enumerate(_ZERO_PP_STATUS_ORDER)}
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


def _zero_pp_operational_note(r: pd.Series, rtl: bool) -> str:
    st = r["status_clean"]
    cat = r["category_clean"]
    is_empty = bool(r["pp_raw_is_null"])
    sp_null = bool(r.get("sp_raw_is_null", True))
    sale_dt = r.get("sale_dt")
    sp_val = float(r["sp_num"]) if pd.notna(r.get("sp_num")) else 0.0

    if st == "Active/Healthy":
        if is_empty:
            if cat == "Ewes":
                return (
                    "حمل مولود بالمزرعة بدون سعر شراء — يرجى مراجعة تصنيف Ewes"
                    if rtl
                    else (
                        "Farm-born lamb (blank purchase price) — verify Ewes category"
                        " vs. age"
                    )
                )
            return (
                "حمل مولود بالمزرعة (سعر شراء فارغ)"
                if rtl
                else "Farm-born lamb (blank purchase price)"
            )
        return (
            "إنتاج المزرعة / غير مسعّر (تكلفة شراء 0 ج.م)"
            if rtl
            else "Home-bred / unpriced stock (0 EGP cost basis)"
        )

    if st == "Slaughtered":
        if sp_null or pd.isna(sale_dt):
            return (
                "حرج: مذبوح بدون سعر بيع أو تاريخ بيع مسجل"
                if rtl
                else "CRITICAL: Slaughtered missing sale_price & sale_date"
            )
        dt_s = sale_dt.strftime("%Y-%m-%d")
        return (
            f"ذبح بتكلفة شراء صفرية بتاريخ {dt_s} بقيمة {sp_val:,.0f} ج.م"
            if rtl
            else f"Zero-cost slaughter on {dt_s} for {sp_val:,.0f} EGP"
        )

    if st == "Sold":
        if sp_null or pd.isna(sale_dt):
            return (
                "حرج: مباع بدون سعر بيع أو تاريخ بيع مسجل"
                if rtl
                else "CRITICAL: Sold missing sale_price & sale_date"
            )
        dt_s = sale_dt.strftime("%Y-%m-%d")
        return (
            f"بيع بتكلفة شراء صفرية بتاريخ {dt_s} بقيمة {sp_val:,.0f} ج.م"
            if rtl
            else f"Zero-cost sale on {dt_s} for {sp_val:,.0f} EGP"
        )

    return str(r.get("audit_status_flag", "Clean"))


def _write_zero_pp_register_sheet(
    ws,
    title: str,
    subtitle: str,
    df_cohort: pd.DataFrame,
    reg_col: str | None,
    sync_col: str | None,
    rtl: bool = False,
) -> tuple[int, int]:
    ws.views.sheetView[0].rightToLeft = rtl

    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws.row_dimensions[1].height = 24

    ws["A2"] = subtitle
    ws["A2"].font = BODY_FONT
    ws["A2"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws.row_dimensions[2].height = 18

    headers = (
        [
            "م",
            "رقم التاج",
            "الحالة",
            "الفئة",
            "حالة سعر الشراء",
            "سعر الشراء الخام",
            "تاريخ الميلاد",
            "تاريخ التسجيل",
            "سعر البيع (ج.م)",
            "تاريخ البيع",
            "مزامنة القيود",
            "التكلفة المعتمدة / المقترحة (ج.م)",
            "ملاحظات التدقيق والتشغيل",
        ]
        if rtl
        else [
            "#",
            "Tag #",
            "Status",
            "Category",
            "PP Condition",
            "Raw Purchase Price",
            "Birth Date",
            "Registration Date",
            "Sale Price (EGP)",
            "Sale Date",
            "Ledger Synced",
            "Verified / Proposed Cost (EGP)",
            "Audit & Operational Notes",
        ]
    )
    num_cols = len(headers)
    hdr_row = 4
    ws.row_dimensions[hdr_row].height = 22
    for c_i, h in enumerate(headers, start=1):
        hc = ws.cell(row=hdr_row, column=c_i, value=h)
        hc.fill = HEADER_FILL
        hc.font = WHITE_BOLD
        hc.alignment = Alignment(
            horizontal="right" if rtl else "left",
            vertical="center",
            wrap_text=True,
        )

    data_start = 5
    curr_row = data_start
    for row_num, (_, r) in enumerate(df_cohort.iterrows()):
        ws.row_dimensions[curr_row].height = 20
        tag_val = (
            int(r["tag_num"])
            if (pd.notna(r.get("tag_num")) and float(r["tag_num"]).is_integer())
            else f"#{r['tag_clean']}"
        )
        raw_pp_val = (
            ("فارغ" if rtl else "Empty")
            if bool(r["pp_raw_is_null"])
            else (round(float(r["pp_num"]), 2) if pd.notna(r.get("pp_num")) else 0)
        )
        bdt_str = (
            r["birth_dt"].strftime("%Y-%m-%d") if pd.notna(r.get("birth_dt")) else ""
        )
        reg_str = ""
        if reg_col and pd.notna(r.get(reg_col)):
            reg_dt = pd.to_datetime(str(r.get(reg_col)), errors="coerce")
            reg_str = (
                reg_dt.strftime("%Y-%m-%d")
                if isinstance(reg_dt, pd.Timestamp)
                else str(r.get(reg_col))
            )
        sp_val = (
            round(float(r["sp_num"]), 2)
            if (not r.get("sp_raw_is_null", True) and pd.notna(r.get("sp_num")))
            else None
        )
        sale_str = (
            r["sale_dt"].strftime("%Y-%m-%d") if pd.notna(r.get("sale_dt")) else ""
        )
        sync_val = (
            bool(r.get(sync_col))
            if (sync_col and isinstance(r.get(sync_col), bool))
            else _fmt_sync_val(r.get(sync_col) if sync_col else None, rtl)
        )
        note_str = _zero_pp_operational_note(r, rtl)

        row_vals = [
            row_num + 1,
            tag_val,
            r["status_clean"],
            r["category_clean"],
            r["pp_condition"],
            raw_pp_val,
            bdt_str,
            reg_str,
            sp_val,
            sale_str,
            sync_val,
            None,
            note_str,
        ]
        st_fill = _STATUS_COLOR_MAP.get(r["status_clean"])
        for c_i, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=curr_row, column=c_i)
            _style_cell_value(cell, val, rtl=rtl, bold=False)
            if c_i == 2 and isinstance(val, int):
                cell.number_format = "0"
            if c_i == 3 and st_fill:
                cell.fill = st_fill
            elif row_num % 2 == 1:
                cell.fill = ZEBRA_FILL
        curr_row += 1

    data_end = max(data_start, curr_row - 1)
    ws.row_dimensions[curr_row].height = 22
    for c_i in range(1, num_cols + 1):
        t_cell = ws.cell(row=curr_row, column=c_i)
        t_cell.fill = TOTAL_FILL
        t_cell.font = BOLD_FONT

    ws.cell(
        row=curr_row,
        column=2,
        value=(f"الإجمالي ({len(df_cohort)})" if rtl else f"TOTAL ({len(df_cohort)})"),
    )
    sp_tot = ws.cell(
        row=curr_row,
        column=9,
        value=f"=SUM(I{data_start}:I{data_end})" if not df_cohort.empty else "=0",
    )
    sp_tot.font = BOLD_FONT
    sp_tot.number_format = "#,##0.00"
    sp_tot.alignment = Alignment(horizontal="right", vertical="center")

    prop_tot = ws.cell(
        row=curr_row,
        column=12,
        value=f"=SUM(L{data_start}:L{data_end})" if not df_cohort.empty else "=0",
    )
    prop_tot.font = BOLD_FONT
    prop_tot.number_format = "#,##0.00"
    prop_tot.alignment = Alignment(horizontal="right", vertical="center")

    ws.cell(
        row=curr_row,
        column=13,
        value=(
            "أدخل التكلفة المعتمدة في العمود L للاعتماد المحاسبي"
            if rtl
            else "Enter verified cost basis in Column L for accounting sign-off"
        ),
    ).font = BODY_FONT

    _auto_fit_columns(ws)
    return data_start, data_end


def build_zero_pp_excel(df_live: pd.DataFrame, rtl: bool = False) -> bytes:
    sub = df_live[
        df_live["status_clean"].isin(_ZERO_PP_STATUS_ORDER)
        & df_live["pp_zero_or_empty"]
    ].copy()
    sub = _zero_pp_sort_df(sub)

    reg_col = _pick_first_col(df_live, ["reg_date", "registration_date", "created_at"])
    sync_col = _pick_first_col(df_live, ["ledger_synced", "is_synced"])
    today_str = pd.Timestamp.today().strftime("%d-%m-%Y")

    wb = Workbook()
    used_titles: set[str] = set()

    ws_exec = wb.active
    assert ws_exec is not None
    exec_name = _safe_sheet_title(
        "الملخص_التنفيذي" if rtl else "Executive_Summary", used_titles
    )
    ws_exec.title = exec_name
    ws_exec.views.sheetView[0].rightToLeft = rtl

    all_tab_name = _safe_sheet_title(
        f"الكل_{len(sub)}_رأس" if rtl else f"All_{len(sub)}_One_By_One",
        used_titles,
    )
    ws_all = wb.create_sheet(title=all_tab_name)
    data_start, data_end = _write_zero_pp_register_sheet(
        ws=ws_all,
        title=(
            f"السجل التفصيلي الكامل — جميع السجلات ذات سعر الشراء الصفري أو الفارغ ({len(sub)} رأس)"
            if rtl
            else f"COMPLETE ITEMIZED REGISTER — ALL {len(sub)} ZERO & EMPTY PURCHASE PRICE RECORDS"
        ),
        subtitle=(
            "مرتب: الحالة (نشط ← مذبوح ← مباع) ← الفئة ← حالة سعر الشراء ← رقم التاج"
            if rtl
            else "Sorted One-by-One: Status (Active/Healthy -> Slaughtered -> Sold) -> Category -> PP Condition -> Tag #"
        ),
        df_cohort=sub,
        reg_col=reg_col,
        sync_col=sync_col,
        rtl=rtl,
    )

    # Status-specific sheets (Active/Healthy, Slaughtered, Sold)
    status_tabs = [
        ("Active/Healthy", "نشط_سليم", "Active_Healthy"),
        ("Slaughtered", "مذبوح", "Slaughtered"),
        ("Sold", "مباع", "Sold"),
    ]
    for st_val, ar_prefix, en_prefix in status_tabs:
        st_df = sub[sub["status_clean"] == st_val].reset_index(drop=True)
        tab_title = _safe_sheet_title(
            f"{ar_prefix}_{len(st_df)}" if rtl else f"{en_prefix}_{len(st_df)}",
            used_titles,
        )
        ws_st = wb.create_sheet(title=tab_title)
        empty_c = int(st_df["pp_raw_is_null"].sum())
        zero_c = int((~st_df["pp_raw_is_null"]).sum())
        rev_c = float(st_df["sp_num"].fillna(0.0).sum())
        _write_zero_pp_register_sheet(
            ws=ws_st,
            title=(
                f"مجموعة {st_val} — {len(st_df)} رأس بدون سعر شراء"
                if rtl
                else f"{st_val.upper()} COHORT — {len(st_df)} ZERO & EMPTY PURCHASE PRICE HEAD"
            ),
            subtitle=(
                f"{empty_c} فارغ + {zero_c} صفر (0 ج.م) | إيراد المبيعات المسجل: {rev_c:,.0f} ج.م"
                if rtl
                else f"{empty_c} Empty (Blank) + {zero_c} Zero-Cost Stock | Recorded Sale Revenue: {rev_c:,.0f} EGP"
            ),
            df_cohort=st_df,
            reg_col=reg_col,
            sync_col=sync_col,
            rtl=rtl,
        )

    # Populate Sheet 1: Executive_Summary with live COUNTIFS / SUMIFS / SUMIF formulas
    ws_exec["A1"] = (
        f"تدقيق أسعار الشراء الصفرية والفارغة — الملخص التنفيذي ({today_str})"
        if rtl
        else f"HERD ZERO & EMPTY PURCHASE PRICE AUDIT — EXECUTIVE SUMMARY ({today_str})"
    )
    ws_exec["A1"].font = TITLE_FONT
    ws_exec["A1"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws_exec.row_dimensions[1].height = 24

    ws_exec["A2"] = (
        f"معايير الفلترة: سعر الشراء = 0 ج.م أو فارغ | الحالة = Active/Healthy أو Slaughtered أو Sold ({len(sub)} رأس)"
        if rtl
        else f"Filter Criteria: Purchase Price = 0 EGP or Empty (Blank) | Status = Active/Healthy, Slaughtered, or Sold ({len(sub)} Head)"
    )
    ws_exec["A2"].font = BODY_FONT
    ws_exec["A2"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws_exec.row_dimensions[2].height = 18

    ws_exec.cell(
        row=4,
        column=1,
        value=(
            "1. الملخص حسب الحالة والفئة وحالة سعر الشراء (معادلات إكسل ديناميكية)"
            if rtl
            else "1. SUMMARY BY STATUS, CATEGORY & PURCHASE PRICE CONDITION (DYNAMIC FORMULAS)"
        ),
    ).font = BOLD_FONT
    ws_exec.row_dimensions[4].height = 20

    s1_headers = (
        [
            "الحالة",
            "الفئة",
            "عدد الفارغ (Empty)",
            "عدد الصفر (0 EGP)",
            "إجمالي المستهدف",
            "إيراد المبيعات المسجل (ج.م)",
            "أرقام التاج الدقيقة",
        ]
        if rtl
        else [
            "Status",
            "Category",
            "Empty (Blank) Count",
            "Zero (0 EGP) Count",
            "Total Target Head",
            "Recorded Sale Revenue (EGP)",
            "Exact Tag Numbers (tag_no)",
        ]
    )
    ws_exec.row_dimensions[5].height = 22
    for c_i, h in enumerate(s1_headers, start=1):
        hc = ws_exec.cell(row=5, column=c_i, value=h)
        hc.fill = HEADER_FILL
        hc.font = WHITE_BOLD
        hc.alignment = Alignment(
            horizontal="right" if rtl else "left",
            vertical="center",
            wrap_text=True,
        )

    # Build distinct (Status, Category) combinations in canonical order
    cat_rank = {c: i for i, c in enumerate(_MASTER_CAT_ORDER)}
    st_rank = {s: i for i, s in enumerate(_ZERO_PP_STATUS_ORDER)}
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

    s1_start = 6
    ref_sheet = f"'{all_tab_name}'"
    for offset, (st_v, cat_v) in enumerate(combos):
        r_num = s1_start + offset
        ws_exec.row_dimensions[r_num].height = 20
        c_grp = sub[(sub["status_clean"] == st_v) & (sub["category_clean"] == cat_v)]
        tags_str = ", ".join(f"#{t}" for t in c_grp["tag_clean"].tolist())

        ws_exec.cell(row=r_num, column=1, value=st_v).font = BODY_FONT
        ws_exec.cell(row=r_num, column=2, value=cat_v).font = BODY_FONT

        c_empty = ws_exec.cell(
            row=r_num,
            column=3,
            value=f'=COUNTIFS({ref_sheet}!$C${data_start}:$C${data_end}, A{r_num}, {ref_sheet}!$D${data_start}:$D${data_end}, B{r_num}, {ref_sheet}!$E${data_start}:$E${data_end}, "Empty (Blank)")',
        )
        c_empty.font = BODY_FONT
        c_empty.number_format = "#,##0"
        c_empty.alignment = Alignment(horizontal="right", vertical="center")

        c_zero = ws_exec.cell(
            row=r_num,
            column=4,
            value=f'=COUNTIFS({ref_sheet}!$C${data_start}:$C${data_end}, A{r_num}, {ref_sheet}!$D${data_start}:$D${data_end}, B{r_num}, {ref_sheet}!$E${data_start}:$E${data_end}, "Zero (0 EGP)")',
        )
        c_zero.font = BODY_FONT
        c_zero.number_format = "#,##0"
        c_zero.alignment = Alignment(horizontal="right", vertical="center")

        c_tot = ws_exec.cell(row=r_num, column=5, value=f"=C{r_num}+D{r_num}")
        c_tot.font = BOLD_FONT
        c_tot.number_format = "#,##0"
        c_tot.alignment = Alignment(horizontal="right", vertical="center")

        c_rev = ws_exec.cell(
            row=r_num,
            column=6,
            value=f"=SUMIFS({ref_sheet}!$I${data_start}:$I${data_end}, {ref_sheet}!$C${data_start}:$C${data_end}, A{r_num}, {ref_sheet}!$D${data_start}:$D${data_end}, B{r_num})",
        )
        c_rev.font = BODY_FONT
        c_rev.number_format = "#,##0.00"
        c_rev.alignment = Alignment(horizontal="right", vertical="center")

        c_tags = ws_exec.cell(row=r_num, column=7, value=tags_str)
        c_tags.font = BODY_FONT
        c_tags.alignment = Alignment(
            horizontal="right" if rtl else "left", vertical="center", wrap_text=True
        )

    s1_end = max(s1_start, s1_start + len(combos) - 1)
    s1_tot_row = s1_end + 1
    ws_exec.row_dimensions[s1_tot_row].height = 22
    for c_i in range(1, len(s1_headers) + 1):
        tc = ws_exec.cell(row=s1_tot_row, column=c_i)
        tc.fill = TOTAL_FILL
        tc.font = BOLD_FONT

    ws_exec.cell(
        row=s1_tot_row,
        column=1,
        value="إجمالي المجموعة المستهدفة" if rtl else "TOTAL TARGET COHORT",
    )
    ws_exec.cell(
        row=s1_tot_row,
        column=2,
        value="جميع الفئات" if rtl else "All Categories",
    )
    for col_idx in (3, 4, 5, 6):
        col_let = get_column_letter(col_idx)
        fc = ws_exec.cell(
            row=s1_tot_row,
            column=col_idx,
            value=f"=SUM({col_let}{s1_start}:{col_let}{s1_end})" if combos else "=0",
        )
        fc.font = BOLD_FONT
        fc.alignment = Alignment(horizontal="right", vertical="center")
        fc.number_format = "#,##0" if col_idx <= 5 else "#,##0.00"

    act_cnt = int((sub["status_clean"] == "Active/Healthy").sum())
    sl_cnt = int((sub["status_clean"] == "Slaughtered").sum())
    so_cnt = int((sub["status_clean"] == "Sold").sum())
    ws_exec.cell(
        row=s1_tot_row,
        column=7,
        value=(
            f"إجمالي {len(sub)} رأس ({act_cnt} نشط، {sl_cnt} مذبوح، {so_cnt} مباع)"
            if rtl
            else f"{len(sub)} total head ({act_cnt} Active/Healthy, {sl_cnt} Slaughtered, {so_cnt} Sold)"
        ),
    ).font = BOLD_FONT

    # Section 2: Status-Level Roll-Up with SUMIF formulas
    sec2_title_row = s1_tot_row + 2
    ws_exec.row_dimensions[sec2_title_row].height = 20
    ws_exec.cell(
        row=sec2_title_row,
        column=1,
        value=(
            "2. التجميع على مستوى الحالة وأبرز ملاحظات التدقيق"
            if rtl
            else "2. STATUS-LEVEL ROLL-UP & KEY AUDIT OBSERVATIONS"
        ),
    ).font = BOLD_FONT

    s2_hdr_row = sec2_title_row + 1
    ws_exec.row_dimensions[s2_hdr_row].height = 22
    s2_headers = (
        [
            "الحالة",
            "فارغ (Empty)",
            "صفر (0 EGP)",
            "إجمالي الرؤوس",
            "إيراد المبيعات المسجل (ج.م)",
            "أبرز ملاحظات التدقيق والتقييم",
        ]
        if rtl
        else [
            "Status",
            "Empty (Blank)",
            "Zero (0 EGP)",
            "Total Head",
            "Recorded Sale Revenue (EGP)",
            "Audit & Valuation Highlights",
        ]
    )
    for c_i, h in enumerate(s2_headers, start=1):
        hc = ws_exec.cell(row=s2_hdr_row, column=c_i, value=h)
        hc.fill = HEADER_FILL
        hc.font = WHITE_BOLD
        hc.alignment = Alignment(
            horizontal="right" if rtl else "left",
            vertical="center",
            wrap_text=True,
        )

    s2_start = s2_hdr_row + 1
    for idx_s, st_v in enumerate(_ZERO_PP_STATUS_ORDER):
        r_num = s2_start + idx_s
        ws_exec.row_dimensions[r_num].height = 22
        st_sub = sub[sub["status_clean"] == st_v]
        emp_n = int(st_sub["pp_raw_is_null"].sum())
        zer_n = int((~st_sub["pp_raw_is_null"]).sum())
        rev_n = float(st_sub["sp_num"].fillna(0.0).sum())

        if st_v == "Active/Healthy":
            hi_txt = (
                f"{emp_n} مولود بالمزرعة (سعر شراء فارغ) + {zer_n} إنتاج المزرعة / غير مسعّر (تكلفة 0 ج.م)."
                if rtl
                else f"{emp_n} newborn farm lambs (blank PP) + {zer_n} home-bred/unpriced stock (0 PP)."
            )
        elif st_v == "Slaughtered":
            priced_sl = st_sub[~st_sub["sp_raw_is_null"]]
            miss_sl = st_sub[st_sub["sp_raw_is_null"] | st_sub["sale_dt"].isna()]
            miss_tags = (
                ", ".join(f"#{t}" for t in miss_sl["tag_clean"].tolist()) or "None"
            )
            hi_txt = (
                f"{len(st_sub)} رأس بتكلفة صفرية: {len(priced_sl)} حققت {rev_n:,.0f} ج.م؛ {len(miss_sl)} بدون سعر/تاريخ ({miss_tags})."
                if rtl
                else f"{len(st_sub)} zero-cost head: {len(priced_sl)} generated {rev_n:,.0f} EGP revenue; {len(miss_sl)} missing price/date ({miss_tags})."
            )
        else:
            sold_tags = (
                ", ".join(f"#{t}" for t in st_sub["tag_clean"].tolist()) or "None"
            )
            hi_txt = (
                f"{len(st_sub)} رأس بتكلفة صفرية ({sold_tags}) بإجمالي إيراد مبيعات {rev_n:,.0f} ج.م."
                if rtl
                else f"{len(st_sub)} zero-cost head ({sold_tags}) generating {rev_n:,.0f} EGP total revenue."
            )

        ws_exec.cell(row=r_num, column=1, value=st_v).font = BODY_FONT

        c_b = ws_exec.cell(
            row=r_num,
            column=2,
            value=(
                f"=SUMIF($A${s1_start}:$A${s1_end}, A{r_num}, $C${s1_start}:$C${s1_end})"
                if combos
                else "=0"
            ),
        )
        c_b.font = BODY_FONT
        c_b.number_format = "#,##0"
        c_b.alignment = Alignment(horizontal="right", vertical="center")

        c_c = ws_exec.cell(
            row=r_num,
            column=3,
            value=(
                f"=SUMIF($A${s1_start}:$A${s1_end}, A{r_num}, $D${s1_start}:$D${s1_end})"
                if combos
                else "=0"
            ),
        )
        c_c.font = BODY_FONT
        c_c.number_format = "#,##0"
        c_c.alignment = Alignment(horizontal="right", vertical="center")

        c_d = ws_exec.cell(row=r_num, column=4, value=f"=B{r_num}+C{r_num}")
        c_d.font = BOLD_FONT
        c_d.number_format = "#,##0"
        c_d.alignment = Alignment(horizontal="right", vertical="center")

        c_e = ws_exec.cell(
            row=r_num,
            column=5,
            value=(
                f"=SUMIF($A${s1_start}:$A${s1_end}, A{r_num}, $F${s1_start}:$F${s1_end})"
                if combos
                else "=0"
            ),
        )
        c_e.font = BODY_FONT
        c_e.number_format = "#,##0.00"
        c_e.alignment = Alignment(horizontal="right", vertical="center")

        c_f = ws_exec.cell(row=r_num, column=6, value=hi_txt)
        c_f.font = BODY_FONT
        c_f.alignment = Alignment(
            horizontal="right" if rtl else "left", vertical="center", wrap_text=True
        )

    _auto_fit_columns(ws_exec)
    # Cap wide tag-list column on Executive_Summary so it wraps cleanly
    ws_exec.column_dimensions["G"].width = 48

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


_LAMB_CATEGORIES = ["(Small) (Female)", "(Small) (Male)"]
_LAMB_STATUS_COLS = ["Active/Healthy", "LostTag#", "Died", "Slaughtered"]

_ARABIC_MONTH_NAMES = {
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


def _ensure_birth_month_label(df: pd.DataFrame, rtl: bool = False) -> pd.DataFrame:
    out = df.copy()

    def _format_period(p: pd.Period) -> str:
        if p is pd.NaT:
            return ""
        if rtl:
            return f"{_ARABIC_MONTH_NAMES.get(p.month, str(p.month))} {p.year}"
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
        out["_birth_period_ord"] = [
            int(p.ordinal) if p is not pd.NaT else -999999 for p in periods
        ]
        out["birth_month_label"] = [
            _format_period(p) if p is not pd.NaT else "" for p in periods
        ]
    elif "birth_month_label" in out.columns:
        out["birth_month_label"] = out["birth_month_label"].fillna("").astype(str)
        out["_birth_period_ord"] = -999999
    else:
        out["birth_month_label"] = ""
        out["_birth_period_ord"] = -999999

    return out


def _lamb_month_sort_df(df_sub: pd.DataFrame, rtl: bool = False) -> pd.DataFrame:
    df_prep = _ensure_birth_month_label(df_sub, rtl=rtl)

    ordered_pos = sorted(
        range(len(df_prep)),
        key=lambda pos: (
            -int(df_prep["_birth_period_ord"].iloc[pos]),
            0 if pd.notna(df_prep["tag_num"].iloc[pos]) else 1,
            (
                float(df_prep["tag_num"].iloc[pos])
                if pd.notna(df_prep["tag_num"].iloc[pos])
                else 0.0
            ),
            str(df_prep["tag_clean"].iloc[pos]),
        ),
    )
    return df_prep.iloc[ordered_pos].reset_index(drop=True)


def _lamb_operational_note(r: pd.Series, is_unsynced: bool, rtl: bool) -> str:
    st = r["status_clean"]
    is_empty = bool(r["pp_raw_is_null"])
    pp_val = float(r["pp_num"]) if pd.notna(r.get("pp_num")) else 0.0
    sale_dt = r.get("sale_dt")

    if st == "Died":
        if pd.notna(sale_dt):
            dt_s = sale_dt.strftime("%Y-%m-%d")
            return f"نفوق ({dt_s})" if rtl else f"Mortality exit ({dt_s})"
        return "نفوق (التاريخ فارغ)" if rtl else "Mortality exit (date blank)"

    if st == "LostTag#":
        return (
            "تاج مفقود (تكلفة شراء 0 ج.م)"
            if rtl
            else "Missing physical ear tag (0 EGP cost basis)"
        )

    if st == "Slaughtered":
        if pd.isna(sale_dt):
            return (
                "حرج: مذبوح بدون سعر بيع أو تاريخ بيع"
                if rtl
                else "CRITICAL: Slaughtered missing sale_price & sale_date"
            )
        sp_val = float(r["sp_num"]) if pd.notna(r.get("sp_num")) else 0.0
        return (
            f"ذبح بتاريخ {sale_dt.strftime('%Y-%m-%d')} بقيمة {sp_val:,.0f} ج.م"
            if rtl
            else (
                f"Slaughtered on {sale_dt.strftime('%Y-%m-%d')} for"
                f" {sp_val:,.0f} EGP"
            )
        )

    if is_empty:
        note = (
            "حمل مولود بالمزرعة (سعر شراء فارغ)"
            if rtl
            else "Farm-born lamb (blank purchase price)"
        )
    elif pp_val > 0:
        note = (
            f"حمل مشترى ({pp_val:,.0f} ج.م)"
            if rtl
            else f"Purchased lamb ({pp_val:,.0f} EGP)"
        )
    else:
        note = (
            "إنتاج المزرعة / تكلفة شراء 0 ج.م"
            if rtl
            else "Home-bred / 0 EGP cost basis"
        )

    if is_unsynced:
        suffix = " | بانتظار المزامنة المحاسبية" if rtl else " | Ledger sync pending"
        note += suffix
    return note


def _write_lambs_register_sheet(
    ws,
    title: str,
    subtitle: str,
    df_cohort: pd.DataFrame,
    reg_col: str | None,
    sync_col: str | None,
    rtl: bool = False,
) -> tuple[int, int]:
    ws.views.sheetView[0].rightToLeft = rtl

    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws.row_dimensions[1].height = 24

    ws["A2"] = subtitle
    ws["A2"].font = BODY_FONT
    ws["A2"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws.row_dimensions[2].height = 18

    headers = (
        [
            "م",
            "رقم التاج",
            "شهر الميلاد",
            "الفئة",
            "تاريخ الميلاد",
            "الحالة",
            "تاريخ التسجيل",
            "سعر الشراء (ج.م)",
            "سعر البيع (ج.م)",
            "تاريخ البيع",
            "مزامنة القيود",
            "ملاحظات التدقيق والتشغيل",
        ]
        if rtl
        else [
            "#",
            "Tag #",
            "Birth Month",
            "Category",
            "Birth Date",
            "Status",
            "Registration Date",
            "Purchase Price (EGP)",
            "Sale Price (EGP)",
            "Sale Date",
            "Ledger Synced",
            "Audit & Operational Notes",
        ]
    )
    num_cols = len(headers)
    hdr_row = 4
    ws.row_dimensions[hdr_row].height = 22
    for c_i, h in enumerate(headers, start=1):
        hc = ws.cell(row=hdr_row, column=c_i, value=h)
        hc.fill = HEADER_FILL
        hc.font = WHITE_BOLD
        hc.alignment = Alignment(
            horizontal="right" if rtl else "left",
            vertical="center",
            wrap_text=True,
        )

    data_start = 5
    curr_row = data_start
    for row_number, (_, r) in enumerate(df_cohort.iterrows(), start=1):
        ws.row_dimensions[curr_row].height = 20
        tag_val = (
            int(r["tag_num"])
            if (pd.notna(r.get("tag_num")) and float(r["tag_num"]).is_integer())
            else f"#{r['tag_clean']}"
        )
        b_month = str(r.get("birth_month_label") or "")
        bdt_s = (
            r["birth_dt"].strftime("%Y-%m-%d") if pd.notna(r.get("birth_dt")) else ""
        )
        reg_s = ""
        reg_value = r.get(reg_col) if reg_col else None
        if reg_value is not None and pd.notna(reg_value):
            reg_dt = pd.to_datetime(reg_value, errors="coerce")
            reg_s = (
                reg_dt.strftime("%Y-%m-%d")
                if isinstance(reg_dt, pd.Timestamp)
                else str(reg_value)
            )
        pp_val = (
            ("فارغ" if rtl else "Empty")
            if bool(r["pp_raw_is_null"])
            else (round(float(r["pp_num"]), 2) if pd.notna(r.get("pp_num")) else 0)
        )
        sp_val = (
            round(float(r["sp_num"]), 2)
            if (not r.get("sp_raw_is_null", True) and pd.notna(r.get("sp_num")))
            else None
        )
        sale_s = r["sale_dt"].strftime("%Y-%m-%d") if pd.notna(r.get("sale_dt")) else ""
        raw_sync = r.get(sync_col) if sync_col else None
        is_unsynced = _is_unsynced_val(raw_sync) if sync_col else False
        sync_val = (
            bool(raw_sync)
            if isinstance(raw_sync, bool)
            else _fmt_sync_val(raw_sync, rtl)
        )
        note_s = _lamb_operational_note(r, is_unsynced=is_unsynced, rtl=rtl)

        row_vals = [
            row_number,
            tag_val,
            b_month,
            r["category_clean"],
            bdt_s,
            r["status_clean"],
            reg_s,
            pp_val,
            sp_val,
            sale_s,
            sync_val,
            note_s,
        ]
        st_fill = _STATUS_COLOR_MAP.get(r["status_clean"])
        for c_i, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=curr_row, column=c_i)
            _style_cell_value(cell, val, rtl=rtl, bold=False)
            if c_i == 2 and isinstance(val, int):
                cell.number_format = "0"
            if c_i == 6 and st_fill:
                cell.fill = st_fill
            elif row_number % 2 == 0:
                cell.fill = ZEBRA_FILL
        curr_row += 1

    data_end = max(data_start, curr_row - 1)
    ws.row_dimensions[curr_row].height = 22
    for c_i in range(1, num_cols + 1):
        tc = ws.cell(row=curr_row, column=c_i)
        tc.fill = TOTAL_FILL
        tc.font = BOLD_FONT

    ws.cell(
        row=curr_row,
        column=2,
        value=(f"الإجمالي ({len(df_cohort)})" if rtl else f"TOTAL ({len(df_cohort)})"),
    )
    pp_tot = ws.cell(
        row=curr_row,
        column=8,
        value=f"=SUM(H{data_start}:H{data_end})" if not df_cohort.empty else "=0",
    )
    pp_tot.font = BOLD_FONT
    pp_tot.number_format = "#,##0.00"
    pp_tot.alignment = Alignment(horizontal="right", vertical="center")

    sp_tot = ws.cell(
        row=curr_row,
        column=9,
        value=f"=SUM(I{data_start}:I{data_end})" if not df_cohort.empty else "=0",
    )
    sp_tot.font = BOLD_FONT
    sp_tot.number_format = "#,##0.00"
    sp_tot.alignment = Alignment(horizontal="right", vertical="center")

    _auto_fit_columns(ws)
    return data_start, data_end


def build_lambs_excel(df_live: pd.DataFrame, rtl: bool = False) -> bytes:
    lambs_raw = df_live[df_live["category_clean"].isin(_LAMB_CATEGORIES)].copy()
    lambs_sorted = _lamb_month_sort_df(lambs_raw, rtl=rtl)

    fem_df = _lamb_month_sort_df(
        lambs_raw[lambs_raw["category_clean"] == "(Small) (Female)"].copy(),
        rtl=rtl,
    )
    male_df = _lamb_month_sort_df(
        lambs_raw[lambs_raw["category_clean"] == "(Small) (Male)"].copy(),
        rtl=rtl,
    )

    reg_col = _pick_first_col(df_live, ["reg_date", "registration_date", "created_at"])
    sync_col = _pick_first_col(df_live, ["ledger_synced", "is_synced"])
    today_str = pd.Timestamp.today().strftime("%d-%m-%Y")

    wb = Workbook()
    used_titles: set[str] = set()

    ws_sum = wb.active
    assert ws_sum is not None
    ws_sum.title = _safe_sheet_title(
        "الملخص_الشهري" if rtl else "Monthly_Summary", used_titles
    )
    ws_sum.views.sheetView[0].rightToLeft = rtl

    fem_tab = _safe_sheet_title(
        f"إناث_صغيرة_{len(fem_df)}" if rtl else f"Small_Female_{len(fem_df)}",
        used_titles,
    )
    ws_fem = wb.create_sheet(title=fem_tab)
    _write_lambs_register_sheet(
        ws=ws_fem,
        title=(
            f"الحملان الإناث — مجموعة (Small) (Female) ({len(fem_df)} رأس)"
            if rtl
            else f"FEMALE LAMBS — (Small) (Female) COHORT ({len(fem_df)} HEAD)"
        ),
        subtitle=(
            "مرتب تنازلياً حسب شهر الميلاد وتصاعدياً حسب رقم التاج"
            if rtl
            else "Sorted Descending by Birth Month Name & Ascending by Tag #"
        ),
        df_cohort=fem_df,
        reg_col=reg_col,
        sync_col=sync_col,
        rtl=rtl,
    )

    male_tab = _safe_sheet_title(
        f"ذكور_صغيرة_{len(male_df)}" if rtl else f"Small_Male_{len(male_df)}",
        used_titles,
    )
    ws_male = wb.create_sheet(title=male_tab)
    _write_lambs_register_sheet(
        ws=ws_male,
        title=(
            f"الحملان الذكور — مجموعة (Small) (Male) ({len(male_df)} رأس)"
            if rtl
            else f"MALE LAMBS — (Small) (Male) COHORT ({len(male_df)} HEAD)"
        ),
        subtitle=(
            "مرتب تنازلياً حسب شهر الميلاد وتصاعدياً حسب رقم التاج"
            if rtl
            else "Sorted Descending by Birth Month Name & Ascending by Tag #"
        ),
        df_cohort=male_df,
        reg_col=reg_col,
        sync_col=sync_col,
        rtl=rtl,
    )

    all_tab = _safe_sheet_title(
        f"كل_الحملان_{len(lambs_sorted)}" if rtl else f"All_{len(lambs_sorted)}_Lambs",
        used_titles,
    )
    ws_all = wb.create_sheet(title=all_tab)
    a_start, a_end = _write_lambs_register_sheet(
        ws=ws_all,
        title=(
            "سجل الحملان الكامل — (Small) (Female) و (Small) (Male)"
            f" ({len(lambs_sorted)} رأس)"
            if rtl
            else (
                "COMPLETE LAMBS REGISTER — (Small) (Female) & (Small) (Male)"
                f" ({len(lambs_sorted)} HEAD)"
            )
        ),
        subtitle=(
            "مرتب تنازلياً حسب شهر الميلاد وتصاعدياً حسب رقم التاج (جميع" " الحالات)"
            if rtl
            else (
                "Sorted by Birth Month Descending & Tag # Ascending (All"
                " Statuses Included)"
            )
        ),
        df_cohort=lambs_sorted,
        reg_col=reg_col,
        sync_col=sync_col,
        rtl=rtl,
    )

    # Populate Sheet 1: Monthly_Summary with dynamic COUNTIFS / COUNTIF / SUM formulas
    ws_sum["A1"] = (
        "تقرير الحملان حديثة الولادة — ملخص المواليد الشهري وأرقام التاج"
        f" ({today_str})"
        if rtl
        else (
            "NEWLY BORN LAMBS REPORT — MONTHLY BIRTH & TAG # SUMMARY" f" ({today_str})"
        )
    )
    ws_sum["A1"].font = TITLE_FONT
    ws_sum["A1"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws_sum.row_dimensions[1].height = 24

    ws_sum["A2"] = (
        f"النطاق: جميع سجلات (Small) (Female) و (Small) (Male) ({len(lambs_sorted)}"
        " رأس) | مرتب تنازلياً حسب شهر الميلاد وتصاعدياً حسب رقم التاج"
        if rtl
        else (
            f"Scope: All {len(lambs_sorted)} (Small) (Female) & (Small) (Male)"
            " Records | Sorted by Birth Month Descending & Tag # Ascending"
        )
    )
    ws_sum["A2"].font = BODY_FONT
    ws_sum["A2"].alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="center"
    )
    ws_sum.row_dimensions[2].height = 18

    ws_sum.cell(
        row=4,
        column=1,
        value=(
            "1. التوزيع الشهري للمواليد حسب الفئة والحالة (معادلات إكسل ديناميكية)"
            if rtl
            else (
                "1. MONTHLY BIRTH DISTRIBUTION BY CATEGORY & STATUS" " (FORMULA-DRIVEN)"
            )
        ),
    ).font = BOLD_FONT
    ws_sum.row_dimensions[4].height = 20

    m_headers = (
        [
            "شهر الميلاد",
            "إجمالي الإناث",
            "إجمالي الذكور",
            "الإجمالي المشترك",
            "Active/Healthy",
            "LostTag#",
            "Died",
            "Slaughtered",
            "أرقام التاج الدقيقة (تصاعدي)",
        ]
        if rtl
        else [
            "Birth Month",
            "Female Total",
            "Male Total",
            "Combined Head",
            "Active/Healthy",
            "LostTag#",
            "Died",
            "Slaughtered",
            "Exact Tag Numbers (tag_no Ascending)",
        ]
    )
    ws_sum.row_dimensions[5].height = 22
    for c_i, h in enumerate(m_headers, start=1):
        hc = ws_sum.cell(row=5, column=c_i, value=h)
        hc.fill = HEADER_FILL
        hc.font = WHITE_BOLD
        hc.alignment = Alignment(
            horizontal="right" if rtl else "left",
            vertical="center",
            wrap_text=True,
        )

    # Preserve descending chronological order directly from lambs_sorted
    months_desc = [
        m for m in lambs_sorted["birth_month_label"].drop_duplicates().tolist() if m
    ]
    ref_a = f"'{all_tab}'"
    m_start = 6
    for offset, m_lbl in enumerate(months_desc):
        r_num = m_start + offset
        ws_sum.row_dimensions[r_num].height = 20
        m_grp = lambs_sorted[lambs_sorted["birth_month_label"] == m_lbl]
        f_tags = [
            f"#{t}"
            for t in m_grp[m_grp["category_clean"] == "(Small) (Female)"][
                "tag_clean"
            ].tolist()
        ]
        m_tags = [
            f"#{t}"
            for t in m_grp[m_grp["category_clean"] == "(Small) (Male)"][
                "tag_clean"
            ].tolist()
        ]
        parts = []
        if f_tags:
            parts.append(
                f"{'إناث' if rtl else 'F'} ({len(f_tags)}): {', '.join(f_tags)}"
            )
        if m_tags:
            parts.append(
                f"{'ذكور' if rtl else 'M'} ({len(m_tags)}): {', '.join(m_tags)}"
            )
        tags_summary = " | ".join(parts)

        ws_sum.cell(row=r_num, column=1, value=m_lbl).font = BODY_FONT

        c_fem = ws_sum.cell(
            row=r_num,
            column=2,
            value=(
                f"=COUNTIFS({ref_a}!$C${a_start}:$C${a_end}, A{r_num},"
                f' {ref_a}!$D${a_start}:$D${a_end}, "(Small) (Female)")'
            ),
        )
        c_male = ws_sum.cell(
            row=r_num,
            column=3,
            value=(
                f"=COUNTIFS({ref_a}!$C${a_start}:$C${a_end}, A{r_num},"
                f' {ref_a}!$D${a_start}:$D${a_end}, "(Small) (Male)")'
            ),
        )
        c_comb = ws_sum.cell(row=r_num, column=4, value=f"=B{r_num}+C{r_num}")

        for c_cell in (c_fem, c_male, c_comb):
            c_cell.font = BOLD_FONT if c_cell is c_comb else BODY_FONT
            c_cell.number_format = "#,##0"
            c_cell.alignment = Alignment(horizontal="right", vertical="center")

        for st_idx, st_lbl in enumerate(_LAMB_STATUS_COLS):
            st_cell = ws_sum.cell(
                row=r_num,
                column=5 + st_idx,
                value=(
                    f"=COUNTIFS({ref_a}!$C${a_start}:$C${a_end}, A{r_num},"
                    f' {ref_a}!$F${a_start}:$F${a_end}, "{st_lbl}")'
                ),
            )
            st_cell.font = BODY_FONT
            st_cell.number_format = "#,##0"
            st_cell.alignment = Alignment(horizontal="right", vertical="center")

        t_cell = ws_sum.cell(row=r_num, column=9, value=tags_summary)
        t_cell.font = BODY_FONT
        t_cell.alignment = Alignment(
            horizontal="right" if rtl else "left", vertical="center", wrap_text=True
        )

    m_end = max(m_start, m_start + len(months_desc) - 1)
    m_tot_row = m_end + 1
    ws_sum.row_dimensions[m_tot_row].height = 22
    for c_i in range(1, len(m_headers) + 1):
        tc = ws_sum.cell(row=m_tot_row, column=c_i)
        tc.fill = TOTAL_FILL
        tc.font = BOLD_FONT

    ws_sum.cell(
        row=m_tot_row,
        column=1,
        value="إجمالي مجموعة الحملان" if rtl else "TOTAL LAMBS COHORT",
    )
    for col_i in range(2, 9):
        col_l = get_column_letter(col_i)
        sc = ws_sum.cell(
            row=m_tot_row,
            column=col_i,
            value=f"=SUM({col_l}{m_start}:{col_l}{m_end})" if months_desc else "=0",
        )
        sc.font = BOLD_FONT
        sc.number_format = "#,##0"
        sc.alignment = Alignment(horizontal="right", vertical="center")

    act_l_cnt = int((lambs_sorted["status_clean"] == "Active/Healthy").sum())
    ws_sum.cell(
        row=m_tot_row,
        column=9,
        value=(
            f"{len(fem_df)} إناث + {len(male_df)} ذكور = {len(lambs_sorted)}"
            f" إجمالي ({act_l_cnt} نشط/سليم)"
            if rtl
            else (
                f"{len(fem_df)} (Small) (Female) + {len(male_df)} (Small)"
                f" (Male) = {len(lambs_sorted)} Total Records ({act_l_cnt}"
                " Active/Healthy)"
            )
        ),
    ).font = BOLD_FONT

    # Section 2: Category Summary Roll-Up
    sec2_row = m_tot_row + 2
    ws_sum.row_dimensions[sec2_row].height = 20
    ws_sum.cell(
        row=sec2_row,
        column=1,
        value=(
            "2. ملخص الفئات والحالة وسعر الشراء"
            if rtl
            else "2. CATEGORY SUMMARY ROLL-UP"
        ),
    ).font = BOLD_FONT

    c_hdr_row = sec2_row + 1
    ws_sum.row_dimensions[c_hdr_row].height = 22
    c_headers = (
        [
            "الفئة",
            "إجمالي الرؤوس",
            "Active/Healthy",
            "LostTag#",
            "Died",
            "Slaughtered",
            "سعر فارغ (Empty)",
            "سعر صفري (0)",
            "مشترى (>0)",
        ]
        if rtl
        else [
            "Category",
            "Total Head",
            "Active/Healthy",
            "LostTag#",
            "Died",
            "Slaughtered",
            "Empty PP",
            "Zero (0) PP",
            "Purchased (>0 PP)",
        ]
    )
    for c_i, h in enumerate(c_headers, start=1):
        hc = ws_sum.cell(row=c_hdr_row, column=c_i, value=h)
        hc.fill = HEADER_FILL
        hc.font = WHITE_BOLD
        hc.alignment = Alignment(
            horizontal="right" if rtl else "left",
            vertical="center",
            wrap_text=True,
        )

    empty_token = "فارغ" if rtl else "Empty"
    for c_idx, cat_lbl in enumerate(_LAMB_CATEGORIES):
        r_num = c_hdr_row + 1 + c_idx
        ws_sum.row_dimensions[r_num].height = 20
        ws_sum.cell(row=r_num, column=1, value=cat_lbl).font = BODY_FONT

        c_tot = ws_sum.cell(
            row=r_num,
            column=2,
            value=f"=COUNTIF({ref_a}!$D${a_start}:$D${a_end}, A{r_num})",
        )
        c_tot.font = BOLD_FONT
        c_tot.number_format = "#,##0"
        c_tot.alignment = Alignment(horizontal="right", vertical="center")

        for st_i, st_lbl in enumerate(_LAMB_STATUS_COLS):
            sc = ws_sum.cell(
                row=r_num,
                column=3 + st_i,
                value=(
                    f"=COUNTIFS({ref_a}!$D${a_start}:$D${a_end}, A{r_num},"
                    f' {ref_a}!$F${a_start}:$F${a_end}, "{st_lbl}")'
                ),
            )
            sc.font = BODY_FONT
            sc.number_format = "#,##0"
            sc.alignment = Alignment(horizontal="right", vertical="center")

        c_emp = ws_sum.cell(
            row=r_num,
            column=7,
            value=(
                f"=COUNTIFS({ref_a}!$D${a_start}:$D${a_end}, A{r_num},"
                f' {ref_a}!$H${a_start}:$H${a_end}, "{empty_token}")'
            ),
        )
        c_zer = ws_sum.cell(
            row=r_num,
            column=8,
            value=(
                f"=COUNTIFS({ref_a}!$D${a_start}:$D${a_end}, A{r_num},"
                f" {ref_a}!$H${a_start}:$H${a_end}, 0)"
            ),
        )
        c_pur = ws_sum.cell(
            row=r_num,
            column=9,
            value=(
                f"=COUNTIFS({ref_a}!$D${a_start}:$D${a_end}, A{r_num},"
                f' {ref_a}!$H${a_start}:$H${a_end}, ">0")'
            ),
        )
        for p_cell in (c_emp, c_zer, c_pur):
            p_cell.font = BODY_FONT
            p_cell.number_format = "#,##0"
            p_cell.alignment = Alignment(horizontal="right", vertical="center")

    _auto_fit_columns(ws_sum)
    ws_sum.column_dimensions["I"].width = 48

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
