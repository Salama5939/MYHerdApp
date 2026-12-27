import os
import sys
from datetime import date, datetime

import pandas as pd
import streamlit as st

# ===================================================
# 📂 PATH MANAGEMENT (BEFORE LOCAL IMPORTS)
# ===================================================
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

import database as db
from translations import TRANSLATIONS, apply_rtl_styling, init_language_state, t

# ===================================================
# 🖥️ PAGE CONFIGURATION
# ===================================================
st.set_page_config(
    page_title="Data Entry Corrections",
    page_icon="🛠️",
    layout="wide",
)

# ===================================================
# 🔒 SECURITY & LANGUAGE INITIALIZATION
# ===================================================
if "authenticated" not in st.session_state or not st.session_state.get(
    "authenticated", False
):
    st.warning("🔒 Access Denied. Please log in on the main Home Page first.")
    st.stop()

init_language_state()
apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"
ar_dict = TRANSLATIONS.get("العربية (Arabic)", {})
current_user = st.session_state.get("username", "operator")

# ===================================================
# 📋 CANONICAL CONSTANTS & HELPERS
# ===================================================
PK_MAP = {
    "herd": "tag_no",
    "birth_records": "id",
    "weight_logs": "id",
    "inventory": "item_name",
    "inventory_logs": "id",
    "feed_ingredients": "ingredient_id",
    "monthly_ration_plans": "plan_id",
}

CANONICAL_CATEGORIES = [
    "Ewes",
    "Fattening",
    "Pregnant",
    "Permanent Sire",
    "(Small) (Female)",
    "(Small) (Male)",
]

CANONICAL_STATUSES = [
    "Active/Healthy",
    "Slaughtered",
    "Sold",
    "Died",
    "LostTag#",
    "Zakate",
]

NON_SALE_EXIT_STATUSES = {"Slaughtered", "Died", "Zakate", "LostTag#"}

NUMERIC_COLUMNS = {
    "purchase_price",
    "sale_price",
    "lambs_count",
    "weight_kg",
    "feed_consumed_since_last_kg",
    "feed_cost",
    "quantity_kg",
    "reorder_level_kg",
    "cost_per_kg",
    "quantity_change",
    "unit_cost_egp",
    "rough_food_kg_head",
    "dry_food_kg_head",
}

DATE_COLUMNS = {
    "birth_date",
    "registration_date",
    "transfer_date",
    "purchase_date",
    "sale_date",
    "weigh_date",
    "entry_date",
    "received_date",
}

BOOL_INT_COLUMNS = {
    "ledger_synced",
    "bridge_synced",
    "is_active",
    "is_baseline_stocktake",
}


def normalize_category(val) -> str:
    text = str(val).strip() if pd.notna(val) else ""
    if text == "Ewe":
        return "Ewes"
    if text in (
        "(Small) - (Female))",
        "(Small) - (Female)",
        "Small - Female",
        "Small-Female",
    ):
        return "(Small) (Female)"
    if text in ("(Small) - (Male)", "Small - Male", "Small-Male"):
        return "(Small) (Male)"
    return text


def localize_category(cat_code: str) -> str:
    if not is_arabic:
        return cat_code
    mapping = {
        "Fattening": "تسمين",
        "Ewes": "نعاج",
        "Pregnant": "حامل",
        "Permanent Sire": "كبش رئيسي",
        "(Small) (Female)": "صغير - أنثى",
        "(Small) (Male)": "صغير - ذكر",
    }
    return mapping.get(cat_code, ar_dict.get(cat_code, cat_code))


def clear_table_cache():
    try:
        db.get_table_data.clear()
    except Exception:
        pass


def ensure_correction_audit_table():
    ddl = """
    CREATE TABLE IF NOT EXISTS public.correction_audit_logs (
        id SERIAL PRIMARY KEY,
        corrected_at TIMESTAMP NOT NULL DEFAULT NOW(),
        corrected_by TEXT NOT NULL DEFAULT 'operator',
        action_type TEXT NOT NULL,
        target_table TEXT NOT NULL,
        record_pk TEXT NOT NULL,
        record_id TEXT NOT NULL,
        column_name TEXT NOT NULL,
        old_value TEXT,
        new_value TEXT,
        reason_notes TEXT
    );
    """
    try:
        db.execute_custom_query(ddl, is_select=False)
    except Exception:
        pass


def log_correction_audit(
    action_type: str,
    target_table: str,
    record_pk: str,
    record_id: str,
    column_name: str,
    old_value,
    new_value,
    reason_notes: str = "",
):
    ensure_correction_audit_table()
    old_str = "" if old_value is None or pd.isna(old_value) else str(old_value)
    new_str = "" if new_value is None or pd.isna(new_value) else str(new_value)
    note_clean = (reason_notes or "").strip()

    try:
        db.execute_custom_query(
            """
            INSERT INTO public.correction_audit_logs (
                corrected_at, corrected_by, action_type, target_table,
                record_pk, record_id, column_name, old_value, new_value, reason_notes
            )
            VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """,
            (
                str(current_user),
                str(action_type),
                str(target_table),
                str(record_pk),
                str(record_id),
                str(column_name),
                old_str,
                new_str,
                note_clean,
            ),
            is_select=False,
        )
    except Exception as e:
        st.warning(f"Audit log insert note: {e}")

    try:
        if hasattr(db, "log_system_activity"):
            db.log_system_activity(
                username=str(current_user),
                action_type=str(action_type),
                target_table=str(target_table),
                record_identifier=f"{record_pk}={record_id} ({column_name})",
                context_details=f"Old='{old_str}' -> New='{new_str}' | {note_clean}",
            )
    except Exception:
        pass


def load_correction_audit_logs(limit: int = 100) -> pd.DataFrame:
    ensure_correction_audit_table()
    try:
        df_aud = db.execute_custom_query(
            f"SELECT * FROM public.correction_audit_logs ORDER BY id DESC LIMIT {int(limit)};",
            is_select=True,
        )
        return df_aud if isinstance(df_aud, pd.DataFrame) else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def parse_date_safe(val) -> date:
    if val is not None and pd.notna(val) and str(val).strip() != "":
        dt = pd.to_datetime(val, errors="coerce")
        if pd.notna(dt):
            return dt.date()
    return date.today()


def parse_date_optional(val):
    if val is not None and pd.notna(val) and str(val).strip() != "":
        dt = pd.to_datetime(val, errors="coerce")
        if pd.notna(dt):
            return dt.date()
    return None


def parse_float_safe(val, default: float = 0.0) -> float:
    if val is not None and pd.notna(val) and str(val).strip() != "":
        num = pd.to_numeric(val, errors="coerce")
        if pd.notna(num):
            return float(num)
    return float(default)


# ===================================================
# 🧭 HEADER & TOP CONTROLS
# ===================================================
st.title(t("nav_6"))
st.caption(
    "Central Correction Hub: Livestock Cleanup, Targeted Record Editing, Stocktake Reconciliation & Audit Trail"
    if not is_arabic
    else "مركز التصحيح الرئيسي: تصحيح بيانات القطيع، تعديل السجلات المستهدف، تسوية الجرد، وسجل المراجعة"
)

h_col1, h_col2, h_col3 = st.columns([2, 4, 2])
with h_col1:
    db.draw_home_button()
with h_col3:
    refresh_lbl = "🔄 Refresh Data" if not is_arabic else "🔄 تحديث البيانات"
    if st.button(refresh_lbl, width="stretch"):
        clear_table_cache()
        st.rerun()

st.markdown("---")

# ===================================================
# 🗂️ MAIN WORKSPACE TABS
# ===================================================
tab_herd, tab_edit, tab_stock, tab_log = st.tabs(
    [
        "🐑 Livestock Corrections" if not is_arabic else "🐑 تصحيح بيانات القطيع",
        "🎯 Targeted Record Correction" if not is_arabic else "🎯 تصحيح سجل مستهدف",
        (
            "⚖️ Physical Stocktake Reconciliation"
            if not is_arabic
            else "⚖️ تسوية الجرد الفعلي للمخزون"
        ),
        "📜 Correction Audit Log" if not is_arabic else "📜 سجل تتبع التصحيحات",
    ]
)

# ===================================================
# TAB 1: LIVESTOCK CORRECTIONS (MULTI-FIELD + CLEANUP FILTERS)
# ===================================================
with tab_herd:
    st.subheader(
        "Livestock Registry Cleanup & Multi-Field Editor"
        if not is_arabic
        else "تنظيف وتصحيح سجل القطيع (تعديل متعدد الحقول)"
    )

    try:
        df_herd = db.get_table_data("herd")
    except Exception as e:
        st.error(f"Error loading herd table: {e}")
        df_herd = pd.DataFrame()

    if df_herd is None or df_herd.empty:
        st.info(
            "No livestock records found in public.herd."
            if not is_arabic
            else "لا توجد سجلات قطيع في جدول public.herd."
        )
    else:
        work_h = df_herd.copy()
        work_h["_status_clean"] = work_h["status"].fillna("").astype(str).str.strip()
        work_h["_cat_norm"] = work_h["category"].apply(normalize_category)
        purchase_prices = (
            work_h["purchase_price"]
            if "purchase_price" in work_h.columns
            else pd.Series(0.0, index=work_h.index)
        )
        sale_prices = (
            work_h["sale_price"]
            if "sale_price" in work_h.columns
            else pd.Series(0.0, index=work_h.index)
        )
        work_h["_pp"] = pd.to_numeric(purchase_prices, errors="coerce").fillna(0.0)
        work_h["_sp"] = pd.to_numeric(sale_prices, errors="coerce").fillna(0.0)
        work_h["_has_sale_date"] = (
            work_h["sale_date"].notna()
            & (work_h["sale_date"].fillna("").astype(str).str.strip() != "")
            if "sale_date" in work_h.columns
            else False
        )
        work_h["_is_small"] = work_h["_cat_norm"].str.contains(
            "small", case=False, na=False
        )

        # Quick KPI Strip
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(
            "Total Herd Rows" if not is_arabic else "إجمالي سجلات القطيع",
            f"{len(work_h):,}",
        )
        k2.metric(
            "Zero-Price Non-Lambs" if not is_arabic else "بالغين بدون سعر شراء",
            f"{int(((work_h['_pp'] <= 0) & (~work_h['_is_small'])).sum()):,}",
        )
        k3.metric(
            "Sold Missing Price/Date" if not is_arabic else "مباع ناقص السعر/التاريخ",
            f"{int(((work_h['_status_clean'] == 'Sold') & ((work_h['_sp'] <= 0) | (~work_h['_has_sale_date']))).sum()):,}",
        )
        k4.metric(
            (
                "Non-Sale Exits Missing Date"
                if not is_arabic
                else "خروج غير بيعي بدون تاريخ"
            ),
            f"{int((work_h['_status_clean'].isin(NON_SALE_EXIT_STATUSES) & (~work_h['_has_sale_date'])).sum()):,}",
        )

        # Cleanup Filter Selector
        filter_opts = {
            "ALL": "All Herd Records" if not is_arabic else "جميع سجلات القطيع",
            "ZERO_PRICE_NON_LAMB": (
                "Zero/Missing Purchase Price (Non-Lambs)"
                if not is_arabic
                else "بدون سعر شراء (غير الحملان الصغيرة)"
            ),
            "SOLD_MISSING": (
                "Sold — Missing Sale Price or Date"
                if not is_arabic
                else "مباع — ناقص سعر أو تاريخ البيع"
            ),
            "NON_SALE_MISSING_DATE": (
                "Non-Sale Exits (Died/Slaughtered/Zakate/LostTag#) — Missing Exit Date"
                if not is_arabic
                else "خروج غير بيعي — بدون تاريخ الخروج"
            ),
            "LOST_TAG": (
                "LostTag# Records Only" if not is_arabic else "سجلات LostTag# فقط"
            ),
        }

        fc1, fc2 = st.columns([3, 2])
        with fc1:
            sel_filter = st.selectbox(
                "Cleanup Queue Filter:" if not is_arabic else "تصفية قائمة التصحيح:",
                options=list(filter_opts.keys()),
                format_func=lambda k: filter_opts[k],
                key="herd_corr_filter",
            )
        with fc2:
            tag_search = st.text_input(
                "Quick Search Tag #:" if not is_arabic else "بحث سريع برقم البطاقة:",
                value="",
                key="herd_corr_search",
            ).strip()

        filtered_h = work_h.copy()
        if sel_filter == "ZERO_PRICE_NON_LAMB":
            filtered_h = filtered_h[
                (filtered_h["_pp"] <= 0) & (~filtered_h["_is_small"])
            ]
        elif sel_filter == "SOLD_MISSING":
            filtered_h = filtered_h[
                (filtered_h["_status_clean"] == "Sold")
                & ((filtered_h["_sp"] <= 0) | (~filtered_h["_has_sale_date"]))
            ]
        elif sel_filter == "NON_SALE_MISSING_DATE":
            filtered_h = filtered_h[
                filtered_h["_status_clean"].isin(NON_SALE_EXIT_STATUSES)
                & (~filtered_h["_has_sale_date"])
            ]
        elif sel_filter == "LOST_TAG":
            filtered_h = filtered_h[filtered_h["_status_clean"] == "LostTag#"]

        if tag_search:
            filtered_h = filtered_h[
                filtered_h["tag_no"]
                .astype(str)
                .str.contains(tag_search, case=False, na=False)
            ]

        display_cols = [
            c
            for c in [
                "tag_no",
                "category",
                "status",
                "birth_date",
                "purchase_date",
                "purchase_price",
                "sale_date",
                "sale_price",
            ]
            if c in filtered_h.columns
        ]
        st.dataframe(
            filtered_h[display_cols],
            width="stretch",
            hide_index=True,
        )

        if filtered_h.empty:
            st.success(
                "All clear! No records match the current cleanup filter."
                if not is_arabic
                else "ممتاز! لا توجد سجلات مطابقة لفلتر التصحيح الحالي."
            )
        else:
            st.markdown("---")
            tag_opts = filtered_h["tag_no"].astype(str).tolist()
            sel_tag = st.selectbox(
                (
                    "Select Tag # to Correct:"
                    if not is_arabic
                    else "اختر رقم البطاقة للتصحيح:"
                ),
                options=tag_opts,
                key="herd_corr_tag_select",
            )
            cur_row = df_herd[df_herd["tag_no"].astype(str) == str(sel_tag)].iloc[0]

            with st.form(f"herd_multi_edit_form_{sel_tag}"):
                e1, e2, e3 = st.columns(3)
                cur_cat = normalize_category(cur_row.get("category", ""))
                cat_idx = (
                    CANONICAL_CATEGORIES.index(cur_cat)
                    if cur_cat in CANONICAL_CATEGORIES
                    else 0
                )
                with e1:
                    new_cat = st.selectbox(
                        "Category" if not is_arabic else "الفئة",
                        options=CANONICAL_CATEGORIES,
                        index=cat_idx,
                        format_func=localize_category,
                    )
                cur_st = str(cur_row.get("status", "") or "").strip()
                st_idx = (
                    CANONICAL_STATUSES.index(cur_st)
                    if cur_st in CANONICAL_STATUSES
                    else 0
                )
                with e2:
                    new_status = st.selectbox(
                        "Status" if not is_arabic else "الحالة",
                        options=CANONICAL_STATUSES,
                        index=st_idx,
                    )
                with e3:
                    new_pp = st.number_input(
                        "Purchase Price (EGP)" if not is_arabic else "سعر الشراء (ج.م)",
                        min_value=0.0,
                        step=100.0,
                        value=parse_float_safe(cur_row.get("purchase_price"), 0.0),
                    )

                e4, e5, e6 = st.columns(3)
                cur_bdate = parse_date_optional(cur_row.get("birth_date"))
                cur_sdate = parse_date_optional(cur_row.get("sale_date"))
                with e4:
                    new_bdate = st.date_input(
                        (
                            "Birth Date (optional)"
                            if not is_arabic
                            else "تاريخ الميلاد (اختياري)"
                        ),
                        value=cur_bdate,
                    )
                with e5:
                    new_sdate = st.date_input(
                        "Sale / Exit Date" if not is_arabic else "تاريخ البيع / الخروج",
                        value=cur_sdate,
                    )
                with e6:
                    new_sp = st.number_input(
                        (
                            "Sale Price (EGP — 0 allowed for non-sale exits)"
                            if not is_arabic
                            else "سعر البيع (0 مسموح للخروج غير البيعي)"
                        ),
                        min_value=0.0,
                        step=100.0,
                        value=parse_float_safe(cur_row.get("sale_price"), 0.0),
                    )

                herd_reason = st.text_input(
                    (
                        "Correction Reason / Manager Verification Note:"
                        if not is_arabic
                        else "سبب التصحيح / مرجع مراجعة المدير:"
                    ),
                    value="",
                )

                if st.form_submit_button(
                    (
                        "💾 Save Livestock Corrections"
                        if not is_arabic
                        else "💾 حفظ تصحيحات البطاقة"
                    ),
                    type="primary",
                ):
                    if new_status == "Sold" and (new_sp <= 0 or new_sdate is None):
                        st.error(
                            "Sold animals require both Sale Price > 0 and Sale Date."
                            if not is_arabic
                            else "الحيوانات المباعة تتطلب سعر بيع أكبر من صفر وتاريخ بيع."
                        )
                    elif new_status in NON_SALE_EXIT_STATUSES and new_sdate is None:
                        st.error(
                            f"Status '{new_status}' requires an Exit Date (Sale Price can stay 0)."
                            if not is_arabic
                            else f"الحالة '{new_status}' تتطلب تاريخ خروج (يمكن ترك سعر البيع 0)."
                        )
                    else:
                        updates = [
                            ("category", cur_row.get("category"), new_cat),
                            ("status", cur_row.get("status"), new_status),
                            (
                                "purchase_price",
                                parse_float_safe(cur_row.get("purchase_price"), 0.0),
                                float(new_pp),
                            ),
                            (
                                "sale_price",
                                parse_float_safe(cur_row.get("sale_price"), 0.0),
                                float(new_sp),
                            ),
                        ]
                        if "birth_date" in df_herd.columns and new_bdate is not None:
                            updates.append(
                                (
                                    "birth_date",
                                    cur_bdate.isoformat() if cur_bdate else "",
                                    new_bdate.isoformat(),
                                )
                            )
                        if "sale_date" in df_herd.columns and new_sdate is not None:
                            updates.append(
                                (
                                    "sale_date",
                                    cur_sdate.isoformat() if cur_sdate else "",
                                    new_sdate.isoformat(),
                                )
                            )

                        changed_cnt = 0
                        try:
                            for col_nm, old_v, new_v in updates:
                                if str(old_v or "").strip() != str(new_v or "").strip():
                                    db.update_table_record(
                                        "herd", "tag_no", sel_tag, col_nm, new_v
                                    )
                                    log_correction_audit(
                                        action_type="LIVESTOCK_UPDATE",
                                        target_table="herd",
                                        record_pk="tag_no",
                                        record_id=str(sel_tag),
                                        column_name=col_nm,
                                        old_value=old_v,
                                        new_value=new_v,
                                        reason_notes=herd_reason,
                                    )
                                    changed_cnt += 1
                            if changed_cnt > 0:
                                clear_table_cache()
                                st.success(
                                    f"Updated {changed_cnt} field(s) for Tag #{sel_tag} and logged audit trail."
                                    if not is_arabic
                                    else f"تم تحديث {changed_cnt} حقول للبطاقة #{sel_tag} وتسجيلها في سجل المراجعة."
                                )
                                st.rerun()
                            else:
                                st.info(
                                    "No changes detected."
                                    if not is_arabic
                                    else "لم يتم رصد أي تغييرات."
                                )
                        except Exception as e:
                            st.error(f"Update failed: {e}")

# ===================================================
# TAB 2: TARGETED RECORD CORRECTION
# ===================================================
with tab_edit:
    table_labels = {
        "herd": "herd — Herd Registry" if not is_arabic else "herd — سجل القطيع",
        "birth_records": (
            "birth_records — Birth Records"
            if not is_arabic
            else "birth_records — سجلات الولادة"
        ),
        "weight_logs": (
            "weight_logs — Weighing & Feed Logs"
            if not is_arabic
            else "weight_logs — سجلات الأوزان والتغذية"
        ),
        "inventory": (
            "inventory — Feed Warehouse Stock"
            if not is_arabic
            else "inventory — أرصدة مخزن الأعلاف"
        ),
        "inventory_logs": (
            "inventory_logs — Stock Movement Ledger"
            if not is_arabic
            else "inventory_logs — سجل حركات المخزن"
        ),
        "feed_ingredients": (
            "feed_ingredients — Master Feed Costs"
            if not is_arabic
            else "feed_ingredients — أسعار الأعلاف الأساسية"
        ),
        "monthly_ration_plans": (
            "monthly_ration_plans — Ration Plans"
            if not is_arabic
            else "monthly_ration_plans — خطط العلائق الشهرية"
        ),
    }

    table_choice = st.selectbox(
        "Select Database Table:" if not is_arabic else "اختر جدول قاعدة البيانات:",
        options=list(PK_MAP.keys()),
        format_func=lambda x: str(table_labels.get(x) or x),
        key="corr_table_select",
    )
    current_pk = PK_MAP[table_choice]

    try:
        df = db.get_table_data(table_choice)
    except Exception as e:
        st.error(
            f"Error loading table '{table_choice}': {e}"
            if not is_arabic
            else f"خطأ في تحميل الجدول '{table_choice}': {e}"
        )
        st.stop()

    if df is None or df.empty:
        st.info(
            f"Table '{table_choice}' currently has no records."
            if not is_arabic
            else f"الجدول '{table_choice}' لا يحتوي على سجلات حالياً."
        )
    else:
        m1, m2, m3 = st.columns(3)
        m1.metric(
            "Total Records" if not is_arabic else "إجمالي السجلات",
            f"{len(df):,}",
        )
        m2.metric(
            "Primary Key Column" if not is_arabic else "عمود المفتاح الأساسي",
            current_pk,
        )
        active_cnt = (
            int((df["status"] == "Active/Healthy").sum())
            if table_choice == "herd" and "status" in df.columns
            else len(df)
        )
        m3.metric(
            (
                "Active/Healthy Herd"
                if (not is_arabic and table_choice == "herd")
                else (
                    "القطيع النشط/السليم"
                    if table_choice == "herd"
                    else ("Columns" if not is_arabic else "عدد الأعمدة")
                )
            ),
            f"{active_cnt:,}" if table_choice == "herd" else f"{len(df.columns):,}",
        )

        st.subheader(
            f"Live Table View: {table_choice}"
            if not is_arabic
            else f"عرض الجدول المباشر: {table_choice}"
        )
        st.dataframe(df, width="stretch", hide_index=True)

        st.markdown("---")
        st.subheader(
            "Edit or Delete a Specific Record"
            if not is_arabic
            else "تعديل أو حذف سجل محدد"
        )

        record_id_list = df[current_pk].astype(str).tolist()
        editable_columns = [c for c in df.columns if c != current_pk]

        c_sel1, c_sel2, c_sel3 = st.columns(3)
        with c_sel1:
            record_id = st.selectbox(
                (
                    f"1. Select Record ({current_pk}):"
                    if not is_arabic
                    else f"1. اختر السجل ({current_pk}):"
                ),
                options=record_id_list,
                key="corr_record_id",
            )
        with c_sel2:
            column_to_edit = st.selectbox(
                (
                    "2. Select Column to Correct:"
                    if not is_arabic
                    else "2. اختر العمود المراد تعديله:"
                ),
                options=editable_columns,
                key="corr_col_name",
            )

        matched_rows = df[df[current_pk].astype(str) == str(record_id)]
        current_val = (
            matched_rows.iloc[0][column_to_edit] if not matched_rows.empty else None
        )
        current_val_display = (
            "" if current_val is None or pd.isna(current_val) else str(current_val)
        )

        with c_sel3:
            if column_to_edit == "category":
                norm_curr = normalize_category(current_val_display)
                cat_idx = (
                    CANONICAL_CATEGORIES.index(norm_curr)
                    if norm_curr in CANONICAL_CATEGORIES
                    else 0
                )
                new_value_raw = st.selectbox(
                    (
                        "3. Select Canonical Category:"
                        if not is_arabic
                        else "3. اختر الفئة القياسية:"
                    ),
                    options=CANONICAL_CATEGORIES,
                    index=cat_idx,
                    format_func=localize_category,
                    key="corr_val_cat",
                )
            elif column_to_edit == "status":
                st_idx = (
                    CANONICAL_STATUSES.index(current_val_display)
                    if current_val_display in CANONICAL_STATUSES
                    else 0
                )
                new_value_raw = st.selectbox(
                    "3. Select Status:" if not is_arabic else "3. اختر الحالة:",
                    options=CANONICAL_STATUSES,
                    index=st_idx,
                    key="corr_val_status",
                )
            elif column_to_edit in BOOL_INT_COLUMNS:
                curr_bool_int = (
                    1
                    if str(current_val_display).strip() in ("1", "True", "true")
                    else 0
                )
                new_value_raw = st.selectbox(
                    "3. Select Flag Value:" if not is_arabic else "3. اختر القيمة:",
                    options=[1, 0],
                    index=0 if curr_bool_int == 1 else 1,
                    format_func=lambda x: (
                        ("Yes / Active (1)" if x == 1 else "No / Inactive (0)")
                        if not is_arabic
                        else ("نعم / نشط (1)" if x == 1 else "لا / غير نشط (0)")
                    ),
                    key="corr_val_bool",
                )
            elif column_to_edit in DATE_COLUMNS:
                new_value_raw = st.date_input(
                    "3. Select Date:" if not is_arabic else "3. اختر التاريخ:",
                    value=parse_date_safe(current_val),
                    key="corr_val_date",
                ).isoformat()
            elif column_to_edit in NUMERIC_COLUMNS:
                step_val = (
                    0.01
                    if column_to_edit
                    in {
                        "weight_kg",
                        "feed_consumed_since_last_kg",
                        "quantity_kg",
                        "quantity_change",
                        "cost_per_kg",
                        "unit_cost_egp",
                    }
                    else 1.0
                )
                new_value_raw = st.number_input(
                    (
                        "3. Enter New Numeric Value:"
                        if not is_arabic
                        else "3. أدخل القيمة الرقمية الجديدة:"
                    ),
                    value=parse_float_safe(current_val, 0.0),
                    step=float(step_val),
                    format=(
                        "%.4f"
                        if column_to_edit in {"cost_per_kg", "unit_cost_egp"}
                        else "%.2f"
                    ),
                    key="corr_val_num",
                )
            else:
                new_value_raw = st.text_input(
                    (
                        "3. Enter New Value:"
                        if not is_arabic
                        else "3. أدخل القيمة الجديدة:"
                    ),
                    value=current_val_display,
                    key="corr_val_text",
                )

        reason_input = st.text_input(
            (
                "Correction Reason / Audit Note (Optional):"
                if not is_arabic
                else "سبب التصحيح / ملاحظة المراجعة (اختياري):"
            ),
            value="",
            key="corr_reason_input",
        )

        st.info(
            (
                f"**Change Preview:** `{table_choice}` | `{current_pk} = {record_id}` | `{column_to_edit}` : "
                f"`{current_val_display or '(empty)'}`  ➔  `{new_value_raw}`"
            )
            if not is_arabic
            else (
                f"**معاينة التعديل:** `{table_choice}` | `{current_pk} = {record_id}` | `{column_to_edit}` : "
                f"`{current_val_display or '(فارغ)'}`  ➔  `{new_value_raw}`"
            )
        )

        act_col1, act_col2 = st.columns(2)
        with act_col1:
            commit_lbl = (
                "💾 Commit Correction" if not is_arabic else "💾 اعتماد التصحيح"
            )
            if st.button(commit_lbl, type="primary", width="stretch"):
                try:
                    db.update_table_record(
                        table_choice,
                        current_pk,
                        record_id,
                        column_to_edit,
                        new_value_raw,
                    )
                    log_correction_audit(
                        action_type="UPDATE_RECORD",
                        target_table=table_choice,
                        record_pk=current_pk,
                        record_id=str(record_id),
                        column_name=column_to_edit,
                        old_value=current_val_display,
                        new_value=new_value_raw,
                        reason_notes=reason_input,
                    )
                    clear_table_cache()
                    st.success(
                        f"Updated {table_choice} ({current_pk}={record_id}, {column_to_edit}) and logged audit entry."
                        if not is_arabic
                        else f"تم تحديث {table_choice} ({current_pk}={record_id}, {column_to_edit}) وتسجيله في سجل المراجعة."
                    )
                    st.rerun()
                except Exception as e:
                    st.error(
                        f"Update failed: {e}" if not is_arabic else f"فشل التحديث: {e}"
                    )

        with act_col2:
            confirm_del = st.checkbox(
                (
                    "Confirm permanent record deletion"
                    if not is_arabic
                    else "تأكيد الحذف النهائي للسجل"
                ),
                key="corr_confirm_delete",
            )
            del_lbl = (
                "🗑️ DELETE RECORD (Permanent)"
                if not is_arabic
                else "🗑️ حذف السجل (نهائي)"
            )
            if st.button(
                del_lbl,
                type="secondary",
                disabled=not confirm_del,
                width="stretch",
            ):
                try:
                    old_row_snapshot = (
                        matched_rows.iloc[0].to_dict() if not matched_rows.empty else {}
                    )
                    db.delete_table_record(table_choice, current_pk, record_id)
                    log_correction_audit(
                        action_type="DELETE_RECORD",
                        target_table=table_choice,
                        record_pk=current_pk,
                        record_id=str(record_id),
                        column_name="ALL_COLUMNS",
                        old_value=str(old_row_snapshot),
                        new_value="DELETED",
                        reason_notes=reason_input,
                    )
                    clear_table_cache()
                    st.warning(
                        f"Deleted record {record_id} from {table_choice} and logged audit entry."
                        if not is_arabic
                        else f"تم حذف السجل {record_id} من {table_choice} وتسجيله في سجل المراجعة."
                    )
                    st.rerun()
                except Exception as e:
                    st.error(
                        f"Delete failed: {e}" if not is_arabic else f"فشل الحذف: {e}"
                    )

# ===================================================
# TAB 3: PHYSICAL STOCKTAKE RECONCILIATION
# ===================================================
with tab_stock:
    st.subheader(
        "Physical Stocktake vs. System Stock Reconciliation (Method 1)"
        if not is_arabic
        else "تسوية الجرد الفعلي مقابل رصيد النظام (الطريقة الأولى)"
    )
    st.caption(
        "Compare actual physical warehouse counts against current inventory.quantity_kg to resolve negative or drifted balances with full audit logging."
        if not is_arabic
        else "قارن الأرصدة الفعلية في المخزن بالرصيد الحالي في جدول inventory لتسوية الفروق والرصيد السالب مع تسجيل كامل في سجل المراجعة."
    )

    try:
        df_inv_curr = db.get_table_data("inventory")
    except Exception as e:
        st.error(f"Could not load inventory: {e}")
        df_inv_curr = pd.DataFrame()

    if df_inv_curr is None or df_inv_curr.empty:
        st.info(
            "No inventory items found."
            if not is_arabic
            else "لا توجد أصناف في جدول المخزون."
        )
    else:
        inv_items_opts = sorted(
            df_inv_curr["item_name"].dropna().astype(str).unique().tolist()
        )
        st_c1, st_c2, st_c3 = st.columns(3)
        with st_c1:
            rec_item = st.selectbox(
                "Select Feed Ingredient:" if not is_arabic else "اختر صنف العلف:",
                options=inv_items_opts,
                key="rec_inv_item",
            )
        row_match = df_inv_curr[df_inv_curr["item_name"].astype(str) == str(rec_item)]
        sys_qty = parse_float_safe(
            row_match.iloc[0]["quantity_kg"] if not row_match.empty else 0.0, 0.0
        )
        unit_c = parse_float_safe(
            row_match.iloc[0]["cost_per_kg"] if not row_match.empty else 0.0, 0.0
        )

        with st_c2:
            physical_qty = st.number_input(
                (
                    "Actual Physical Stock Count (kg):"
                    if not is_arabic
                    else "الجرد الفعلي بالمخزن (كجم):"
                ),
                min_value=0.0,
                step=10.0,
                value=max(0.0, round(sys_qty, 2)) if sys_qty > 0 else 0.0,
                key="rec_physical_qty",
            )
        with st_c3:
            rec_date = st.date_input(
                "Stocktake Date:" if not is_arabic else "تاريخ الجرد:",
                value=date.today(),
                key="rec_stocktake_date",
            )

        delta_kg = round(float(physical_qty) - float(sys_qty), 2)
        delta_val = round(delta_kg * float(unit_c), 2)

        sm1, sm2, sm3, sm4 = st.columns(4)
        sm1.metric(
            (
                "Current System Stock (kg)"
                if not is_arabic
                else "رصيد النظام الحالي (كجم)"
            ),
            f"{sys_qty:,.2f}",
        )
        sm2.metric(
            "Actual Physical Stock (kg)" if not is_arabic else "الجرد الفعلي (كجم)",
            f"{physical_qty:,.2f}",
        )
        sm3.metric(
            "Adjustment Shift (kg)" if not is_arabic else "مقدار التسوية (كجم)",
            f"{delta_kg:+,.2f}",
        )
        sm4.metric(
            "Value Impact" if not is_arabic else "الأثر المالي",
            f"{delta_val:+,.2f}",
        )

        rec_note = st.text_input(
            (
                "Stocktake Audit Note / Manager Count Reference:"
                if not is_arabic
                else "ملاحظة الجرد / مرجع جرد مدير المزرعة:"
            ),
            value=f"Physical stocktake reconciliation ({rec_date.isoformat()})",
            key="rec_audit_note",
        )

        if st.button(
            (
                "⚖️ Apply Stocktake Reconciliation"
                if not is_arabic
                else "⚖️ اعتماد تسوية الجرد الفعلي"
            ),
            type="primary",
        ):
            try:
                if abs(delta_kg) > 0.0001:
                    db.log_warehouse_movement(
                        item_name=str(rec_item),
                        quantity_shift=float(delta_kg),
                        unit_cost=float(unit_c),
                        received_date=rec_date.isoformat(),
                        comments=f"[{current_user}] STOCKTAKE_ADJ | {rec_note.strip()}",
                    )
                log_correction_audit(
                    action_type="STOCKTAKE_RECONCILIATION",
                    target_table="inventory",
                    record_pk="item_name",
                    record_id=str(rec_item),
                    column_name="quantity_kg",
                    old_value=sys_qty,
                    new_value=float(physical_qty),
                    reason_notes=f"Shift={delta_kg:+.2f} kg | {rec_note.strip()}",
                )
                clear_table_cache()
                st.success(
                    f"Reconciled '{rec_item}' from {sys_qty:,.2f} kg to {physical_qty:,.2f} kg ({delta_kg:+,.2f} kg)."
                    if not is_arabic
                    else f"تمت تسوية '{rec_item}' من {sys_qty:,.2f} كجم إلى {physical_qty:,.2f} كجم ({delta_kg:+,.2f} كجم)."
                )
                st.rerun()
            except Exception as e:
                st.error(
                    f"Reconciliation failed: {e}"
                    if not is_arabic
                    else f"فشلت التسوية: {e}"
                )

    st.markdown("---")
    st.subheader(
        "Current Inventory Balances Overview"
        if not is_arabic
        else "نظرة عامة على أرصدة المخزون الحالية"
    )
    if df_inv_curr is not None and not df_inv_curr.empty:
        st.dataframe(df_inv_curr, width="stretch", hide_index=True)

# ===================================================
# TAB 4: CORRECTION AUDIT LOG
# ===================================================
with tab_log:
    st.subheader(
        "Traceable Correction & Stocktake Audit Log"
        if not is_arabic
        else "سجل تتبع التصحيحات وتسويات الجرد"
    )
    df_audit = load_correction_audit_logs(limit=200)
    if df_audit is None or df_audit.empty:
        st.info(
            "No corrections have been logged in public.correction_audit_logs yet."
            if not is_arabic
            else "لم يتم تسجيل أي تصحيحات في جدول public.correction_audit_logs حتى الآن."
        )
    else:
        st.dataframe(df_audit, width="stretch", hide_index=True)
        csv_data = df_audit.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label=(
                "⬇️ Download Correction Audit Log (CSV)"
                if not is_arabic
                else "⬇️ تحميل سجل التصحيحات (CSV)"
            ),
            data=csv_data,
            file_name=f"correction_audit_log_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
        )
