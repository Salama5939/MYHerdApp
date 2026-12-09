import os
import sys
import pandas as pd
import streamlit as st

# ===================================================
# 📂 Path management
parent_dir = os.path.dirname(os.path.dirname(__file__))
if parent_dir not in sys.path:
    sys.path.append(parent_dir)
# ===================================================

import database as db
from translations import apply_rtl_styling, init_language_state, t

st.set_page_config(page_title="Data Auditor", layout="wide")

# 🔒 SECURITY ACCESS LOCK & LANGUAGE INITIALIZATION
if "authenticated" not in st.session_state or not st.session_state.get(
    "authenticated", False
):
    st.warning("🔒 Access Denied. Please log in on the main Home Page first.")
    st.stop()

init_language_state()
apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"
current_user = str(
    st.session_state.get("username") or st.session_state.get("user") or "admin"
)
current_role = str(st.session_state.get("role") or "admin")


def _load_view_or_table(name: str) -> pd.DataFrame:
    """Safely loads a table or view via database helper if available, else fallback."""
    if hasattr(db, "get_table_data"):
        try:
            df = db.get_table_data(name)
            if isinstance(df, pd.DataFrame):
                return df
        except Exception:
            pass
    query_df = getattr(db, "query_df", None)
    if callable(query_df):
        try:
            df = query_df(f"SELECT * FROM public.{name}")
            if isinstance(df, pd.DataFrame):
                return df
        except Exception:
            pass
    return pd.DataFrame()


def _update_clearance_status(
    audit_id: int, new_status: str, actor_name: str, actor_role: str
) -> tuple[bool, str]:
    """Updates audit_status in public.data_audit_clearances using db helpers if present."""
    sql = """
        UPDATE public.data_audit_clearances
        SET
            audit_status = :status,
            cleared_by = :actor_name,
            cleared_role = :actor_role,
            cleared_at = CASE WHEN :status = 'CLEARED' THEN NOW() ELSE NULL END,
            updated_at = NOW()
        WHERE id = :audit_id
    """
    params = {
        "status": new_status,
        "actor_name": actor_name,
        "actor_role": actor_role,
        "audit_id": int(audit_id),
    }

    execute_query = getattr(db, "execute_query", None)
    if callable(execute_query):
        try:
            execute_query(sql, params)
            return True, ""
        except Exception as exc:
            return False, str(exc)

    update_record = getattr(db, "update_record", None)
    if callable(update_record):
        try:
            update_record(
                "data_audit_clearances",
                "id",
                int(audit_id),
                {
                    "audit_status": new_status,
                    "cleared_by": actor_name,
                    "cleared_role": actor_role,
                },
            )
            return True, ""
        except Exception as exc:
            return False, str(exc)

    return (
        False,
        "No database write helper (execute_query/update_record) found in database.py.",
    )


st.title(t("nav_9"))
db.draw_home_button()

# ===================================================
# 🛡️ EXECUTIVE SUMMARY GUARDRAIL & RECHECK BANNER
# ===================================================
df_exec = _load_view_or_table("view_executive_summary_verified")
if not df_exec.empty:
    exec_row = df_exec.iloc[0]
    held_count = int(
        pd.to_numeric(exec_row.get("held_audit_items_count", 0), errors="coerce") or 0
    )
    raw_banner = str(exec_row.get("executive_recheck_banner", "") or "")

    st.subheader(
        "Executive Summary Audit Guardrail"
        if not is_arabic
        else "حاجز تدقيق الملخص التنفيذي وتنبيه المراجعة"
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric(
        (
            "Verified Herd Sales (EGP)"
            if not is_arabic
            else "مبيعات القطيع المعتمدة (ج.م)"
        ),
        f"{float(pd.to_numeric(exec_row.get('verified_herd_sales', 0), errors='coerce') or 0):,.2f}",
    )
    m2.metric(
        "Verified Feed Cost (EGP)" if not is_arabic else "تكلفة الأعلاف المعتمدة (ج.م)",
        f"{float(pd.to_numeric(exec_row.get('verified_feed_cost', 0), errors='coerce') or 0):,.2f}",
    )
    m3.metric(
        (
            "Verified Herd Net Profit (EGP)"
            if not is_arabic
            else "صافي ربح القطيع المعتمد (ج.م)"
        ),
        f"{float(pd.to_numeric(exec_row.get('verified_herd_net_profit', 0), errors='coerce') or 0):,.2f}",
    )
    m4.metric(
        "Held Audit Items" if not is_arabic else "العناصر المعلقة للتدقيق",
        str(held_count),
    )

    if held_count > 0:
        recheck_guidance = (
            f"⚠️ **{'تنبيه حاجز الملخص التنفيذي' if is_arabic else 'Executive Summary Guardrail'} ({held_count}):** "
            f"{raw_banner}\n\n"
            + (
                "**المطلوب قبل الاعتماد:** يرجى إعادة فحص وتعديل السجلات أو المعاملات غير المكتملة أو غير المؤكدة "
                "(مثل أسعار بيع وصرف الحالات المذبوح #76 و #85 بعد مراجعة مدير العمليات، أو مراجعة مصاريف الذبح والنقل وعمولة الشراء "
                "على دفعات البيع المباشر مثل Idris_001)، ثم اعتمادها كـ **CLEARED** في هذه الصفحة لتدخل ضمن الملخص التنفيذي."
                if is_arabic
                else "**Action Required Before Inclusion:** Recheck and adjust flagged records or transactions "
                "(for example, confirm selling prices/dates with the Operations Manager for Slaughtered Tags #76 and #85, "
                "or verify slaughtering, transportation, and purchasing commission expenses on direct pass-through batches like Idris_001), "
                "then mark them **CLEARED** below so they are included in Executive Summaries."
            )
        )
        st.warning(recheck_guidance)
    else:
        st.success(
            "✅ جميع العناصر المدققة معتمدة ومشمولة في الملخص التنفيذي."
            if is_arabic
            else "✅ All audited items are cleared and reflected in Executive Summaries."
        )

st.divider()

# ===================================================
# ✅ AUDIT CLEARANCE QUEUE (data_audit_clearances)
# ===================================================
st.subheader(
    "Audit Clearance & Resolution Queue"
    if not is_arabic
    else "قائمة اعتماد ومعالجة عناصر التدقيق"
)

df_clearances = _load_view_or_table("data_audit_clearances")
if not df_clearances.empty:
    status_filter_opts = ["All", "PENDING", "HELD", "CLEARED"]
    selected_audit_status = st.selectbox(
        (
            "Filter Audit Items by Status:"
            if not is_arabic
            else "تصفية عناصر التدقيق حسب الحالة:"
        ),
        status_filter_opts,
        index=(
            1
            if "PENDING"
            in df_clearances.get("audit_status", pd.Series(dtype=str)).values
            else 0
        ),
        key="audit_clearance_status_filter",
    )

    df_clr_view = df_clearances.copy()
    if selected_audit_status != "All" and "audit_status" in df_clr_view.columns:
        df_clr_view = df_clr_view[df_clr_view["audit_status"] == selected_audit_status]

    st.dataframe(df_clr_view, width="stretch", hide_index=True)

    if not df_clr_view.empty and "id" in df_clr_view.columns:
        c_col1, c_col2, c_col3 = st.columns([2, 1, 1])

        def _fmt_audit_item(aid):
            match = df_clr_view[df_clr_view["id"] == aid]
            if match.empty:
                return str(aid)
            r = match.iloc[0]
            return f"#{aid} | {r.get('record_type', '')}: {r.get('record_key', '')} [{r.get('issue_code', '')}] ({r.get('audit_status', '')})"

        selected_id = c_col1.selectbox(
            (
                "Select Audit Item to Update:"
                if not is_arabic
                else "اختر عنصر التدقيق لتحديث حالته:"
            ),
            options=list(df_clr_view["id"]),
            format_func=_fmt_audit_item,
            key="audit_item_selector",
        )
        new_status = c_col2.selectbox(
            "New Audit Status:" if not is_arabic else "الحالة الجديدة:",
            options=["CLEARED", "HELD", "PENDING"],
            key="audit_new_status_selector",
        )
        if c_col3.button(
            "Save Clearance" if not is_arabic else "حفظ الاعتماد",
            type="primary",
            key="save_clearance_btn",
        ):
            if selected_id is not None:
                ok, err_msg = _update_clearance_status(
                    audit_id=int(selected_id),
                    new_status=new_status,
                    actor_name=current_user,
                    actor_role=current_role,
                )
                if ok:

                    st.cache_data.clear()
                    st.success(
                        f"تم تحديث العنصر #{selected_id} إلى {new_status}."
                        if is_arabic
                        else f"Updated audit item #{selected_id} to {new_status}."
                    )
                    st.rerun()
                else:
                    st.error(
                        f"تعذر تحديث حالة الاعتماد: {err_msg}"
                        if is_arabic
                        else f"Could not update clearance status: {err_msg}"
                    )
else:
    st.info(
        "لا توجد سجلات في جدول data_audit_clearances حالياً."
        if is_arabic
        else "No records found in public.data_audit_clearances yet."
    )

st.divider()

# ===================================================
# 📦 DIRECT PASS-THROUGH BATCH PROFITABILITY
# ===================================================
st.subheader(
    "Direct Pass-Through Batch Profitability"
    if not is_arabic
    else "ربحية دفعات البيع المباشر (Pass-Through Batches)"
)

df_batches = _load_view_or_table("view_pass_through_batch_profitability")
if not df_batches.empty:
    st.dataframe(df_batches, width="stretch", hide_index=True)
else:
    st.info(
        "لا توجد بيانات في view_pass_through_batch_profitability حالياً."
        if is_arabic
        else "No rows returned from public.view_pass_through_batch_profitability."
    )

st.divider()

# ===================================================
# 🐑 EXISTING HERD AUDIT TABLE (PRESERVED)
# ===================================================
df_herd = db.get_table_data("herd")

if not df_herd.empty:
    st.subheader(
        "Filter & Sort Herd Data" if not is_arabic else "تصفية وترتيب بيانات القطيع"
    )

    col1, col2 = st.columns(2)

    raw_statuses = list(df_herd["status"].unique())
    all_statuses = ["All"] + raw_statuses

    status_display_map = {
        "All": "All (الكل)" if is_arabic else "All",
        "Active/Healthy": (
            "Active/Healthy (نشط / سليم)" if is_arabic else "Active/Healthy"
        ),
        "Sold": "Sold (مباع)" if is_arabic else "Sold",
        "Slaughtered": "Slaughtered (مذبوح)" if is_arabic else "Slaughtered",
        "Died": "Died (نافق)" if is_arabic else "Died",
        "Zakate": "Zakate (زكاة)" if is_arabic else "Zakate",
        "Donate": "Donate (تبرع)" if is_arabic else "Donate",
    }

    selected_status_display = col1.selectbox(
        "Filter by Status:" if not is_arabic else "التصفية حسب الحالة:",
        all_statuses,
        format_func=lambda x: str(status_display_map.get(x, x)),
    )
    selected_status = selected_status_display

    col_mapping = {
        "tag_no": "رقم الأذن (tag_no)" if is_arabic else "tag_no",
        "category": "الفئة (category)" if is_arabic else "category",
        "status": "الحالة (status)" if is_arabic else "status",
        "birth_date": "تاريخ الميلاد (birth_date)" if is_arabic else "birth_date",
        "registration_date": (
            "تاريخ التسجيل (registration_date)" if is_arabic else "registration_date"
        ),
        "purchase_price": (
            "سعر الشراء (purchase_price)" if is_arabic else "purchase_price"
        ),
        "comments": "الملاحظات (comments)" if is_arabic else "comments",
    }

    def format_sort_col(col):
        return str(col_mapping.get(col, col))

    sort_cols = list(df_herd.columns)
    sort_col_display = col2.selectbox(
        "Sort by:" if not is_arabic else "الترتيب حسب:",
        options=sort_cols,
        format_func=format_sort_col,
    )
    sort_col = sort_col_display

    df_filtered = df_herd.copy()
    if selected_status != "All":
        df_filtered = df_filtered[df_filtered["status"] == selected_status]

    df_filtered = df_filtered.sort_values(by=sort_col)

    display_audit_df = df_filtered.copy()
    if is_arabic:
        cat_map = {
            "Fattening": "تسمين",
            "Ewes": "نعاج",
            "Pregnant": "حامل",
            "Small - Female": "صغير - أنثى",
            "Small - Male": "صغير - ذكر",
        }
        stat_map = {
            "Active/Healthy": "نشط / سليم",
            "Sold": "مباع",
            "Slaughtered": "مذبوح",
            "Died": "نافق",
            "Zakate": "زكاة",
            "Donate": "تبرع",
        }
        if "category" in display_audit_df.columns:
            display_audit_df["category"] = (
                display_audit_df["category"]
                .map(cat_map)
                .fillna(display_audit_df["category"])
            )
        if "status" in display_audit_df.columns:
            display_audit_df["status"] = (
                display_audit_df["status"]
                .map(stat_map)
                .fillna(display_audit_df["status"])
            )

        display_audit_df = display_audit_df.rename(
            columns={
                "tag_no": "رقم الأذن",
                "category": "الفئة",
                "status": "الحالة",
                "birth_date": "تاريخ الميلاد",
                "registration_date": "تاريخ التسجيل",
                "purchase_price": "سعر الشراء",
                "comments": "الملاحظات",
            }
        )

    st.dataframe(display_audit_df, width="stretch", hide_index=True)

    st.info(
        "💡 Tip: Use 'Ctrl + P' to print this audit list."
        if not is_arabic
        else "💡 نصيحة: استخدم 'Ctrl + P' لطباعة قائمة التدقيق هذه."
    )

    record_count_text = (
        f"Total records displayed: **{len(df_filtered)}**"
        if not is_arabic
        else f"إجمالي السجلات المعروضة: **{len(df_filtered)}**"
    )
    st.write(record_count_text)

else:
    st.warning(
        "No data found in the 'herd' table."
        if not is_arabic
        else "لم يتم العثور على بيانات في جدول القطيع."
    )
