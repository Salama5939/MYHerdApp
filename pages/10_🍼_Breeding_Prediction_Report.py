import os
import sys
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit.errors import StreamlitAPIException

# ===================================================
# 📂 Path management (must precede local imports)
# ===================================================
APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_ROOT not in sys.path:
    sys.path.insert(0, APP_ROOT)

import database as db  # noqa: E402
from translations import init_language_state, t, apply_rtl_styling  # noqa: E402

try:
    st.set_page_config(page_title="Breeding Prediction", page_icon="🍼", layout="wide")
except StreamlitAPIException:
    pass

# 🔒 SECURITY ACCESS LOCK & LANGUAGE INITIALIZATION
if not st.session_state.get("authenticated", False):
    st.warning("🔒 Access Denied. Please log in on the main Home Page first.")
    st.stop()

init_language_state()
apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"


def tr(en_text: str, ar_text: str) -> str:
    return ar_text if is_arabic else en_text


def _norm_tag(val) -> str:
    if pd.isna(val):
        return ""
    s = str(val).strip()
    if s.endswith(".0"):
        s = s[:-2]
    s_stripped = s.lstrip("0")
    return s_stripped if s_stripped else "0"


def _read_sql_df(sql: str) -> pd.DataFrame:
    for fn_name in ("execute_custom_query", "run_query", "read_sql", "fetch_df"):
        fn = getattr(db, fn_name, None)
        if callable(fn):
            try:
                res = (
                    fn(sql, (), is_select=True)
                    if fn_name == "execute_custom_query"
                    else fn(sql)
                )
                if isinstance(res, pd.DataFrame):
                    return res
                if isinstance(res, list):
                    return pd.DataFrame(res)
            except TypeError:
                try:
                    res = fn(sql)
                    if isinstance(res, pd.DataFrame):
                        return res
                except Exception:
                    pass
            except Exception:
                pass
    return pd.DataFrame()


@st.cache_data(ttl=30)
def load_pregnant_tracker_data() -> pd.DataFrame:
    df_v = _read_sql_df("SELECT * FROM public.view_female_lifecycle_tracker")
    if df_v.empty:
        df_v = db.get_table_data("view_female_lifecycle_tracker")

    df_h = db.get_table_data("herd")
    if df_v.empty:
        return pd.DataFrame()

    out = df_v.copy()
    out["_norm_tag"] = out["tag_no"].apply(_norm_tag)

    if df_h is not None and not df_h.empty and "tag_no" in df_h.columns:
        h_sub = df_h.copy()
        h_sub["_norm_tag"] = h_sub["tag_no"].apply(_norm_tag)
        keep_h = [
            c
            for c in ["_norm_tag", "registration_date", "status", "category"]
            if c in h_sub.columns
        ]
        h_sub = (
            h_sub[keep_h]
            .drop_duplicates(subset=["_norm_tag"], keep="first")
            .rename(
                columns={
                    "registration_date": "herd_registration_date",
                    "status": "herd_status",
                    "category": "herd_category",
                }
            )
        )
        out = out.merge(h_sub, on="_norm_tag", how="left")
    else:
        out["herd_registration_date"] = pd.NaT

    return out


st.title(t("nav_10"))
st.caption(
    tr(
        "Lambing forecast from public.view_female_lifecycle_tracker — uses confirmed gestation dates when available, or estimated 150–160d (155d target) windows from herd registration date.",
        "توقعات الولادة من public.view_female_lifecycle_tracker — تعتمد تواريخ الحمل المؤكدة عند توفرها أو تقديراً (150–160 يوماً / 155 يوماً هدف) من تاريخ التسجيل.",
    )
)

col_nav1, col_nav2, col_nav3 = st.columns([2, 5, 2])
with col_nav1:
    db.draw_home_button()
with col_nav3:
    if st.button(tr("🔄 Refresh Data", "🔄 تحديث البيانات"), width="stretch"):
        st.cache_data.clear()
        st.rerun()

df = load_pregnant_tracker_data()
if df.empty:
    st.warning(
        tr(
            "No data returned from public.view_female_lifecycle_tracker.",
            "لا توجد بيانات متاحة من public.view_female_lifecycle_tracker.",
        )
    )
    st.stop()

cat_col = "category" if "category" in df.columns else "herd_category"
if cat_col not in df.columns:
    st.error(
        tr(
            "Column 'category' not found in lifecycle tracker data.",
            "لم يتم العثور على عمود 'category' في بيانات متابعة دورة الحياة.",
        )
    )
    st.stop()

preg_all = df[df[cat_col].astype(str).str.strip().str.lower() == "pregnant"].copy()
if preg_all.empty:
    st.success(
        tr(
            "No ewes currently marked as 'Pregnant' in view_female_lifecycle_tracker.",
            "لا توجد نعاج مسجلة حالياً كـ 'حامل' في view_female_lifecycle_tracker.",
        )
    )
    st.stop()

include_non_active = st.checkbox(
    tr(
        "Include non-Active/Healthy rows (such as LostTag#)",
        "تضمين الحالات غير النشطة/السليمة (مثل LostTag#)",
    ),
    value=False,
)

status_series = (
    preg_all["status"].astype(str).str.strip()
    if "status" in preg_all.columns
    else pd.Series("", index=preg_all.index)
)
if include_non_active:
    work_df = preg_all.copy()
else:
    work_df = preg_all[status_series == "Active/Healthy"].copy()

if work_df.empty:
    st.info(
        tr(
            "No Active/Healthy 'Pregnant' ewes found. Enable the checkbox above to inspect non-active rows.",
            "لا توجد نعاج 'حامل' بحالة نشط/سليم. فعّل الخيار أعلاه لاستعراض الحالات الأخرى.",
        )
    )
    st.stop()


def _date_series(column_name):
    values = (
        work_df[column_name]
        if column_name in work_df.columns
        else pd.Series(pd.NaT, index=work_df.index)
    )
    return pd.to_datetime(values, errors="coerce")


min_dt = _date_series("expected_lambing_min_date")
max_dt = _date_series("expected_lambing_max_date")
reg_dt = _date_series("herd_registration_date")

est_min = reg_dt + pd.Timedelta(days=150)
est_target = reg_dt + pd.Timedelta(days=155)
est_max = reg_dt + pd.Timedelta(days=160)

has_confirmed = min_dt.notna() | max_dt.notna()

resolved_min = min_dt.combine_first(max_dt).combine_first(est_min)
resolved_max = max_dt.combine_first(min_dt).combine_first(est_max)
resolved_target = pd.Series(
    pd.to_datetime(
        [
            (
                (a + (b - a) / 2)
                if (pd.notna(a) and pd.notna(b))
                else (a if pd.notna(a) else (b if pd.notna(b) else c))
            )
            for a, b, c in zip(min_dt, max_dt, est_target)
        ]
    ),
    index=work_df.index,
)

today = pd.Timestamp.now().normalize()
days_remaining = (resolved_target - today).dt.days

work_df["Date_Basis"] = [
    (
        tr("Confirmed (View)", "مؤكد (من العرض)")
        if ok
        else tr("Estimated (+155d Reg.)", "تقديري (+155 يوم تسجيل)")
    )
    for ok in has_confirmed
]
work_df["Ref_Start_Date"] = reg_dt
work_df["Lambing_Min_Date"] = resolved_min
work_df["Target_Delivery_Date"] = resolved_target
work_df["Lambing_Max_Date"] = resolved_max
work_df["Days_To_Target"] = days_remaining

total_preg = len(work_df)
due_14 = int((work_df["Days_To_Target"].between(0, 14, inclusive="both")).sum())
due_30 = int((work_df["Days_To_Target"].between(15, 30, inclusive="both")).sum())
overdue_cnt = int((work_df["Days_To_Target"] < 0).sum())
confirmed_cnt = int(has_confirmed.sum())

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric(tr("Pregnant Ewes Shown", "النعاج الحامل المعروضة"), str(total_preg))
k2.metric(tr("Due in 0–14 Days", "متوقع خلال 0–14 يوماً"), str(due_14))
k3.metric(tr("Due in 15–30 Days", "متوقع خلال 15–30 يوماً"), str(due_30))
k4.metric(tr("Past Target (< 0d)", "متجاوز للتاريخ (< 0 يوم)"), str(overdue_cnt))
k5.metric(tr("Confirmed Dates", "تواريخ مؤكدة"), f"{confirmed_cnt} / {total_preg}")

if confirmed_cnt == 0:
    st.info(
        tr(
            "💡 All shown dates are currently **Estimated (+155d Reg.)** because view gestation dates are not yet populated. Account for the natural 150–160 day gestation window and verify mating/conception dates.",
            "💡 جميع التواريخ المعروضة حالياً **تقديرية (+155 يوم من التسجيل)** لعدم اكتمال بيانات الحمل في العرض. يرجى مراعاة فترة الحمل الطبيعية (150–160 يوماً) ومراجعة تواريخ التلقيح/الإخصاب.",
        )
    )

# Prepare display table
age_m = pd.to_numeric(
    (
        work_df["age_months_approx"]
        if "age_months_approx" in work_df.columns
        else pd.Series(pd.NA, index=work_df.index, dtype="object")
    ),
    errors="coerce",
).round(1)
deliveries_c = (
    pd.to_numeric(
        (
            work_df["total_deliveries"]
            if "total_deliveries" in work_df.columns
            else pd.Series(0, index=work_df.index, dtype="int64")
        ),
        errors="coerce",
    )
    .fillna(0)
    .astype(int)
)

if not is_arabic:
    disp = pd.DataFrame(
        {
            "Tag #": work_df["tag_no"],
            "Status": work_df.get("status", ""),
            "Age (Months)": age_m,
            "Prior Deliveries": deliveries_c,
            "Date Basis": work_df["Date_Basis"],
            "Reg. Date": work_df["Ref_Start_Date"],
            "Earliest (150d)": work_df["Lambing_Min_Date"],
            "Target Delivery": work_df["Target_Delivery_Date"],
            "Latest (160d)": work_df["Lambing_Max_Date"],
            "Days to Target": work_df["Days_To_Target"],
        }
    ).sort_values(by=["Target Delivery", "Tag #"], na_position="last")

    date_fmt = {
        "Reg. Date": "{:%Y-%m-%d}",
        "Earliest (150d)": "{:%Y-%m-%d}",
        "Target Delivery": "{:%Y-%m-%d}",
        "Latest (160d)": "{:%Y-%m-%d}",
    }
    grad_col = "Days to Target"
    chart_title = "Projected Lambing Count by Target Month"
    x_label = "Target Month"
    y_label = "Ewes Count"
else:
    disp = pd.DataFrame(
        {
            "رقم الأذن": work_df["tag_no"],
            "الحالة": work_df.get("status", ""),
            "العمر (بالأشهر)": age_m,
            "الولادات السابقة": deliveries_c,
            "مرجع التاريخ": work_df["Date_Basis"],
            "تاريخ التسجيل": work_df["Ref_Start_Date"],
            "الأقرب (150 يوماً)": work_df["Lambing_Min_Date"],
            "الولادة المتوقعة": work_df["Target_Delivery_Date"],
            "الأبعد (160 يوماً)": work_df["Lambing_Max_Date"],
            "الأيام المتبقية": work_df["Days_To_Target"],
        }
    ).sort_values(by=["الولادة المتوقعة", "رقم الأذن"], na_position="last")

    date_fmt = {
        "تاريخ التسجيل": "{:%Y-%m-%d}",
        "الأقرب (150 يوماً)": "{:%Y-%m-%d}",
        "الولادة المتوقعة": "{:%Y-%m-%d}",
        "الأبعد (160 يوماً)": "{:%Y-%m-%d}",
    }
    grad_col = "الأيام المتبقية"
    chart_title = "عدد الولادات المتوقعة حسب الشهر"
    x_label = "الشهر المتوقع"
    y_label = "عدد النعاج"

st.subheader(tr("Pregnant Ewes Delivery Schedule", "جدول توقعات ولادة النعاج الحامل"))


def format_report_date(value: Any) -> str:
    if pd.isna(value):
        return "-"
    strftime = getattr(value, "strftime", None)
    if callable(strftime):
        return str(strftime("%Y-%m-%d"))
    return str(value)[:10]


styler = disp.style.format(
    format_report_date,
    subset=list(date_fmt),
)
if disp[grad_col].notna().sum() >= 2 and disp[grad_col].nunique(dropna=True) > 1:
    styler = styler.background_gradient(subset=[grad_col], cmap="RdYlGn_r")

st.dataframe(styler, width="stretch", hide_index=True)

# Monthly lambing forecast chart
target_series = pd.to_datetime(
    disp["Target Delivery"] if not is_arabic else disp["الولادة المتوقعة"],
    errors="coerce",
).dropna()
if not target_series.empty:
    month_df = (
        target_series.dt.to_period("M")
        .astype(str)
        .value_counts()
        .sort_index()
        .reset_index()
    )
    month_df.columns = [x_label, y_label]
    fig = px.bar(month_df, x=x_label, y=y_label, title=chart_title)
    st.plotly_chart(fig, use_container_width=True)

csv_bytes = disp.to_csv(index=False).encode("utf-8-sig")
st.download_button(
    label=tr("⬇️ Download Schedule (CSV)", "⬇️ تحميل الجدول (CSV)"),
    data=csv_bytes,
    file_name="breeding_prediction_schedule.csv",
    mime="text/csv",
)
