import os
import sys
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
    st.set_page_config(page_title="Breeding Readiness", page_icon="📅", layout="wide")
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
def load_readiness_source_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    df_births = db.get_table_data("birth_records")
    df_vfl = _read_sql_df("SELECT * FROM public.view_female_lifecycle_tracker")
    if df_vfl.empty:
        df_vfl = db.get_table_data("view_female_lifecycle_tracker")
    return df_births, df_vfl


def _classify_readiness_code(days: int) -> str:
    if days <= 0:
        return "READY_NOW"
    if days <= 7:
        return "READY_LT_1W"
    return "RESTING"


def _format_readiness_badge(code: str) -> str:
    if code == "READY_NOW":
        return "✅ جاهزة الآن" if is_arabic else "✅ Ready Now"
    if code == "READY_LT_1W":
        return "⚠️ جاهزة خلال أقل من أسبوع" if is_arabic else "⚠️ Ready in < 1 Week"
    return "⏳ فترة راحة" if is_arabic else "⏳ Resting"


def _format_status_label(status_val: str) -> str:
    s = str(status_val or "").strip()
    if not is_arabic:
        return s or "Unknown"
    status_map = {
        "Active/Healthy": "سليم / نشط",
        "Died": "مات",
        "LostTag#": "رقم الأذن مفقود",
        "Sold": "مباع",
        "Slaughtered": "تم الذبح",
        "Unknown": "غير محدد",
    }
    return status_map.get(s, s or "غير محدد")


st.title(t("nav_11"))
st.caption(
    tr(
        "Post-lambing 3-month recovery tracker from birth_records cross-checked with view_female_lifecycle_tracker.",
        "متابعة فترة التعافي بعد الولادة (3 أشهر) من سجلات الولادة مع مطابقتها بمتابعة دورة حياة الإناث.",
    )
)

col_nav1, col_nav2, col_nav3 = st.columns([2, 5, 2])
with col_nav1:
    db.draw_home_button()
with col_nav3:
    if st.button(tr("🔄 Refresh Data", "🔄 تحديث البيانات"), width="stretch"):
        st.cache_data.clear()
        st.rerun()

df_births, df_vfl = load_readiness_source_data()
if df_births is None or df_births.empty:
    st.warning(
        tr(
            "No birth records found to calculate readiness.",
            "لم يتم العثور على سجلات ولادة لحساب الجاهزية.",
        )
    )
    st.stop()

births_work = df_births.copy()
births_work["birth_date"] = pd.to_datetime(births_work["birth_date"], errors="coerce")
births_work = births_work.dropna(subset=["birth_date"])
births_work["_norm_ewe"] = births_work["ewe_tag_no"].apply(_norm_tag)
births_work = births_work[births_work["_norm_ewe"] != ""]

if births_work.empty:
    st.warning(
        tr(
            "No valid birth dates or ewe tags found in birth_records.",
            "لا توجد تواريخ ولادة أو أرقام أمهات صالحة في سجلات الولادة.",
        )
    )
    st.stop()

lambs_source = (
    births_work["lambs_count"]
    if "lambs_count" in births_work.columns
    else pd.Series(1, index=births_work.index, dtype="float64")
)
lambs_num = pd.to_numeric(lambs_source, errors="coerce").fillna(1)
births_work["_lambs_num"] = lambs_num

latest_births = (
    births_work.sort_values(
        ["birth_date", "id"] if "id" in births_work.columns else ["birth_date"]
    )
    .groupby("_norm_ewe", as_index=True)
    .agg(
        ewe_tag_no=("ewe_tag_no", "last"),
        last_birth_date=("birth_date", "max"),
        deliveries_count=("birth_date", "count"),
        total_lambs=("_lambs_num", "sum"),
    )
    .reset_index()
    .rename(columns={"_norm_ewe": "_norm_tag"})
)

if df_vfl is not None and not df_vfl.empty and "tag_no" in df_vfl.columns:
    v_sub = df_vfl.copy()
    v_sub["_norm_tag"] = v_sub["tag_no"].apply(_norm_tag)
    for col in ("category", "status", "age_months_approx"):
        if col not in v_sub.columns:
            v_sub[col] = pd.NA
    v_sub = v_sub[
        ["_norm_tag", "category", "status", "age_months_approx"]
    ].drop_duplicates(subset=["_norm_tag"], keep="first")
    latest_births = latest_births.merge(v_sub, on="_norm_tag", how="left")
else:
    latest_births["category"] = ""
    latest_births["status"] = "Unknown"
    latest_births["age_months_approx"] = pd.NA

latest_births["_raw_status"] = (
    latest_births["status"].fillna("Unknown").astype(str).str.strip()
)
is_active_healthy = latest_births["_raw_status"] == "Active/Healthy"
non_active_count = int((~is_active_healthy).sum())

include_non_active = st.checkbox(
    tr(
        "Include non-Active/Healthy rows (such as Died or LostTag#)",
        "تضمين الحالات غير النشطة/السليمة (مثل Died أو LostTag#)",
    ),
    value=False,
)

work_df = (
    latest_births.copy()
    if include_non_active
    else latest_births[is_active_healthy].copy()
)
if work_df.empty:
    st.info(
        tr(
            "No Active/Healthy ewes found in birth_records. Enable the checkbox above to view other statuses.",
            "لا توجد نعاج بحالة سليم/نشط في سجلات الولادة. فعّل الخيار أعلاه لاستعراض الحالات الأخرى.",
        )
    )
    st.stop()

ready_dt = pd.Series(
    pd.to_datetime(work_df["last_birth_date"]) + pd.DateOffset(months=3),
    index=work_df.index,
)
today = pd.Timestamp.now().normalize()
days_until_ready = (ready_dt - today).dt.days

work_df["Ready_to_Breed_Date"] = ready_dt
work_df["Days_Until_Ready"] = days_until_ready
work_df["_ready_code"] = work_df["Days_Until_Ready"].apply(_classify_readiness_code)
work_df["Readiness_Badge"] = work_df["_ready_code"].apply(_format_readiness_badge)
work_df["Status_Display"] = work_df["_raw_status"].apply(_format_status_label)

total_shown = len(work_df)
ready_now_cnt = int((work_df["_ready_code"] == "READY_NOW").sum())
ready_lt_1w_cnt = int((work_df["_ready_code"] == "READY_LT_1W").sum())
resting_cnt = int((work_df["_ready_code"] == "RESTING").sum())

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric(tr("Ewes Evaluated", "النعاج المقيّمة"), str(total_shown))
k2.metric(tr("Ready Now (<= 0d)", "جاهزة الآن (<= 0 يوم)"), str(ready_now_cnt))
k3.metric(tr("Ready in < 1 Week", "جاهزة خلال < أسبوع"), str(ready_lt_1w_cnt))
k4.metric(tr("Resting (> 7d)", "فترة راحة (> 7 أيام)"), str(resting_cnt))
k5.metric(
    tr("Non-Active Excluded", "غير نشط مستبعد"),
    str(0 if include_non_active else non_active_count),
)

filter_options = ["ALL", "READY_NOW", "READY_LT_1W", "RESTING"]
filter_labels = {
    "ALL": tr("ALL (All Shown)", "الكل (المعروض)"),
    "READY_NOW": tr("✅ Ready Now (<= 0d)", "✅ جاهزة الآن (<= 0 يوم)"),
    "READY_LT_1W": tr(
        "⚠️ Ready in < 1 Week (1–7d)", "⚠️ جاهزة خلال < أسبوع (1–7 أيام)"
    ),
    "RESTING": tr("⏳ Resting (> 7d)", "⏳ فترة راحة (> 7 أيام)"),
}
selected_filter = st.selectbox(
    tr("Filter by Readiness Status", "تصفية حسب حالة الجاهزية"),
    options=filter_options,
    format_func=lambda k: filter_labels[k],
    key="p11_readiness_filter",
)

filtered_df = (
    work_df.copy()
    if selected_filter == "ALL"
    else work_df[work_df["_ready_code"] == selected_filter].copy()
)

age_m = pd.to_numeric(
    (
        filtered_df["age_months_approx"]
        if "age_months_approx" in filtered_df.columns
        else pd.Series(index=filtered_df.index, dtype="float64")
    ),
    errors="coerce",
).round(1)
deliv_c = (
    pd.to_numeric(
        (
            filtered_df["deliveries_count"]
            if "deliveries_count" in filtered_df.columns
            else pd.Series(index=filtered_df.index, dtype="float64")
        ),
        errors="coerce",
    )
    .fillna(1)
    .astype(int)
)

category = (
    filtered_df["category"]
    if "category" in filtered_df.columns
    else pd.Series("", index=filtered_df.index, dtype="object")
).fillna("")

if not is_arabic:
    disp = pd.DataFrame(
        {
            "Ewe Tag #": filtered_df["ewe_tag_no"],
            "Status": filtered_df["Status_Display"],
            "Category": category,
            "Age (Months)": age_m,
            "Deliveries": deliv_c,
            "Last Birth Date": filtered_df["last_birth_date"],
            "Ready to Breed Date": filtered_df["Ready_to_Breed_Date"],
            "Days Until Ready": filtered_df["Days_Until_Ready"],
            "Readiness Status": filtered_df["Readiness_Badge"],
        }
    ).sort_values(by=["Days Until Ready", "Ewe Tag #"], na_position="last")

    date_fmt = {
        "Last Birth Date": lambda value: (
            value.strftime("%Y-%m-%d") if pd.notna(value) else "-"
        ),
        "Ready to Breed Date": lambda value: (
            value.strftime("%Y-%m-%d") if pd.notna(value) else "-"
        ),
    }
    chart_title = "Ewes Reaching 3-Month Readiness by Month"
    x_label = "Readiness Month"
    y_label = "Ewes Count"
else:
    disp = pd.DataFrame(
        {
            "رقم أذن النعجة": filtered_df["ewe_tag_no"],
            "الحالة": filtered_df["Status_Display"],
            "الفئة": category,
            "العمر (بالأشهر)": age_m,
            "عدد الولادات": deliv_c,
            "تاريخ الولادة الأخيرة": filtered_df["last_birth_date"],
            "تاريخ الجاهزية للتكاثر": filtered_df["Ready_to_Breed_Date"],
            "الأيام المتبقية للجاهزية": filtered_df["Days_Until_Ready"],
            "حالة الجاهزية": filtered_df["Readiness_Badge"],
        }
    ).sort_values(by=["الأيام المتبقية للجاهزية", "رقم أذن النعجة"], na_position="last")

    date_fmt = {
        "تاريخ الولادة الأخيرة": lambda value: (
            value.strftime("%Y-%m-%d") if pd.notna(value) else "-"
        ),
        "تاريخ الجاهزية للتكاثر": lambda value: (
            value.strftime("%Y-%m-%d") if pd.notna(value) else "-"
        ),
    }
    chart_title = "عدد النعاج الواصلة للجاهزية (3 أشهر) حسب الشهر"
    x_label = "شهر الجاهزية"
    y_label = "عدد النعاج"

st.subheader(
    tr(
        "Post-Lambing Breeding Readiness Schedule",
        "جدول جاهزية النعاج للتكاثر بعد الولادة",
    )
)
st.dataframe(
    disp.style.format(
        {
            column: (lambda value: str(formatter(value)))
            for column, formatter in date_fmt.items()
        },
        na_rep="-",
    ),
    width="stretch",
    hide_index=True,
)

ready_series = pd.to_datetime(
    disp["Ready to Breed Date"] if not is_arabic else disp["تاريخ الجاهزية للتكاثر"],
    errors="coerce",
).dropna()
if not ready_series.empty:
    month_counts = (
        ready_series.dt.to_period("M")
        .astype(str)
        .value_counts()
        .sort_index()
        .reset_index()
    )
    month_counts.columns = [x_label, y_label]
    fig = px.bar(month_counts, x=x_label, y=y_label, title=chart_title)
    st.plotly_chart(fig, use_container_width=True)

csv_bytes = disp.to_csv(index=False).encode("utf-8-sig")
st.download_button(
    label=tr("⬇️ Download Readiness Schedule (CSV)", "⬇️ تحميل جدول الجاهزية (CSV)"),
    data=csv_bytes,
    file_name="breeding_readiness_schedule.csv",
    mime="text/csv",
)

note_text = (
    "💡 **Planning Note:** This report shows the 3-month recovery mark after each ewe's latest recorded birth. Check this list during weekly rounds to select healthy, non-pregnant ewes for the ram."
    if not is_arabic
    else "💡 **ملاحظة تخطيطية:** يعرض هذا التقرير علامة التعافي لمدة 3 أشهر بعد آخر ولادة مسجلة لكل نعجة. راجع هذه القائمة خلال الجولات الأسبوعية لاختيار النعاج السليمة غير الحوامل للكبش."
)
st.info(note_text)
