import os
import sys
from datetime import date

import pandas as pd
import plotly.express as px
import streamlit as st

# ===================================================
# 🖥️ PAGE CONFIGURATION & LAYOUT
# ===================================================
st.set_page_config(
    page_title="Birth Event Records",
    page_icon="🍼",
    layout="wide",
)

# ===================================================
# 📂 Path Management
# ===================================================
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

import database as db
from translations import TRANSLATIONS, apply_rtl_styling, init_language_state, t

# ===================================================
# 🔒 SECURITY & LANGUAGE INITIALIZATION
# ===================================================
if not st.session_state.get("authenticated", False):
    st.warning("🔒 Access Denied. Please log in on the main Home Page first.")
    st.stop()

init_language_state()
apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"
ar_dict = TRANSLATIONS.get("العربية (Arabic)", {})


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


def format_lamb_category(cat_code: str) -> str:
    if not is_arabic:
        return cat_code
    labels = {
        "(Small) (Female)": "(Small) (Female) (صغير - أنثى)",
        "(Small) (Male)": "(Small) (Male) (صغير - ذكر)",
    }
    return labels.get(cat_code, cat_code)


def localize_category_cell(cat_code: str) -> str:
    if not is_arabic:
        return cat_code
    cat_map = {
        "(Small) (Female)": "صغير - أنثى",
        "(Small) (Male)": "صغير - ذكر",
        "Ewes": "نعاج",
        "Pregnant": "حامل",
        "Fattening": "تسمين",
        "Permanent Sire": "كبش رئيسي",
        "Unassigned Category": "فئة غير محددة",
    }
    return cat_map.get(cat_code, ar_dict.get(cat_code, cat_code))


def build_monthly_category_births(
    births_df: pd.DataFrame, herd_df: pd.DataFrame
) -> pd.DataFrame:
    """Build a summary table of births/lambs count and category by month."""
    if births_df is None or births_df.empty or "birth_date" not in births_df.columns:
        return pd.DataFrame()

    tag_to_cat = {}
    if (
        herd_df is not None
        and not herd_df.empty
        and "tag_no" in herd_df.columns
        and "category" in herd_df.columns
    ):
        for _, h_row in herd_df.iterrows():
            tag_key = str(h_row["tag_no"]).strip()
            if tag_key:
                tag_to_cat[tag_key] = normalize_category(h_row["category"])

    records = []
    for _, b_row in births_df.iterrows():
        raw_birth_date = b_row.get("birth_date")
        parsed_dt = pd.to_datetime(
            raw_birth_date if raw_birth_date is not None else "", errors="coerce"
        )
        if pd.isna(parsed_dt):
            continue
        month_str = parsed_dt.strftime("%Y-%m")

        raw_tags = str(b_row.get("newborn_tag", "") or "")
        split_tags = [
            t_item.strip() for t_item in raw_tags.split(",") if t_item.strip()
        ]

        if split_tags:
            for t_item in split_tags:
                cat_val = tag_to_cat.get(t_item, "Unassigned Category")
                records.append(
                    {"Month": month_str, "Category": cat_val, "Births Count": 1}
                )
        else:
            fallback_cat = (
                normalize_category(b_row.get("category"))
                if "category" in births_df.columns and pd.notna(b_row.get("category"))
                else "Unassigned Category"
            )
            cnt_val = int(
                pd.to_numeric(b_row.get("lambs_count", 1), errors="coerce") or 1
            )
            records.append(
                {
                    "Month": month_str,
                    "Category": fallback_cat if fallback_cat else "Unassigned Category",
                    "Births Count": max(1, cnt_val),
                }
            )

    if not records:
        return pd.DataFrame()

    expanded_df = pd.DataFrame(records)
    grouped = expanded_df.groupby(["Month", "Category"], as_index=False)[
        "Births Count"
    ].sum()
    summary_df = pd.DataFrame(grouped).sort_values(
        by=["Month", "Category"], ascending=[True, True]
    )
    return summary_df.reset_index(drop=True)


# ===================================================
# 🧭 HEADER & REFRESH BAR
# ===================================================
st.title(t("nav_3"))

col_h1, col_h2, col_h3 = st.columns([2, 4, 2])
with col_h1:
    db.draw_home_button()
with col_h3:
    refresh_label = (
        "🔄 Refresh Birth Logs" if not is_arabic else "🔄 تحديث سجلات الولادة"
    )
    if st.button(refresh_label, width="stretch"):
        st.session_state.pop("df_births_cached", None)
        st.session_state.pop("df_herd_cached", None)
        try:
            db.get_table_data.clear()
        except Exception:
            pass
        st.rerun()

st.markdown("---")

# ===================================================
# 🌾 LIVE DATA EXTRACTION
# ===================================================
try:
    df_herd = db.get_table_data("herd")
except Exception:
    df_herd = pd.DataFrame(columns=["tag_no", "category", "status"])

if df_herd is not None and not df_herd.empty and "category" in df_herd.columns:
    df_herd = df_herd.copy()
    df_herd["category"] = df_herd["category"].apply(normalize_category)

if (
    "df_births_cached" not in st.session_state
    or st.session_state.df_births_cached is None
):
    try:
        st.session_state.df_births_cached = db.get_table_data("birth_records")
    except Exception:
        st.session_state.df_births_cached = pd.DataFrame()

df_births = st.session_state.df_births_cached

# ===================================================
# 📝 BIRTH EVENT REGISTRATION FORM
# ===================================================
lambs_count = st.selectbox(
    "Count of Born Lambs:" if not is_arabic else "عدد المواليد الجدد:",
    options=[1, 2, 3, 4],
    index=0,
)

with st.form("birth_event_form", clear_on_submit=True):
    st.subheader(
        "Log Successful Lambing Event" if not is_arabic else "تسجيل حدث ولادة ناجح"
    )

    col1, col2 = st.columns(2)

    with col1:
        pregnant_ewes = (
            df_herd[
                (df_herd["status"] == "Active/Healthy")
                & (df_herd["category"] == "Pregnant")
            ]["tag_no"]
            .astype(str)
            .tolist()
            if df_herd is not None and not df_herd.empty
            else []
        )

        if pregnant_ewes:
            ewe_tag = st.selectbox(
                "Dam Ewe Ear Tag Code:" if not is_arabic else "كود أذن النعجة الأم:",
                options=pregnant_ewes,
            )
        else:
            st.warning(
                "⚠️ No Active/Healthy Pregnant Ewes found in herd registry."
                if not is_arabic
                else "⚠️ لم يتم العثور على نعاج حامل نشطة في سجل القطيع."
            )
            ewe_tag = ""

    with col2:
        birth_date = st.date_input(
            "Event Date:" if not is_arabic else "تاريخ الحدث:",
            value=date.today(),
        )
        foster_ewe = st.text_input(
            (
                "Foster Ewe Tag Code (Optional):"
                if not is_arabic
                else "كود أذن النعجة الحاضنة/البديلة (اختياري):"
            ),
        ).strip()

    st.markdown(
        "#### "
        + ("Enter Newborn Details" if not is_arabic else "أدخل تفاصيل المواليد الجدد")
    )

    lamb_cat_options = ["(Small) (Female)", "(Small) (Male)"]
    lambs_data = []

    for i in range(int(lambs_count)):
        row_col1, row_col2 = st.columns(2)
        with row_col1:
            tag = st.text_input(
                (
                    f"Lamb {i + 1} Tag #:"
                    if not is_arabic
                    else f"رقم أذن المولود {i + 1}:"
                ),
                key=f"tag_{i}",
            ).strip()
        with row_col2:
            cat = st.selectbox(
                f"Lamb {i + 1} Category:" if not is_arabic else f"فئة المولود {i + 1}:",
                options=lamb_cat_options,
                format_func=format_lamb_category,
                key=f"cat_{i}",
            )
        lambs_data.append({"tag": tag, "cat": cat})

    comments = st.text_area("Observations:" if not is_arabic else "الملاحظات:")
    submit_birth = st.form_submit_button(
        "Register Event Parameters" if not is_arabic else "تسجيل بيانات حدث الولادة"
    )

    if submit_birth:
        submitted_tags = [item["tag"] for item in lambs_data]
        existing_tags = (
            set(df_herd["tag_no"].astype(str).str.strip().tolist())
            if df_herd is not None and not df_herd.empty and "tag_no" in df_herd.columns
            else set()
        )
        duplicate_tags = [t_val for t_val in submitted_tags if t_val in existing_tags]

        if not ewe_tag or any(not t_val for t_val in submitted_tags):
            st.error(
                "Validation Error: Mother and ALL Newborn Tag fields are required."
                if not is_arabic
                else "خطأ في التحقق: حقول الأم وجميع المواليد مطلوبة."
            )
        elif len(set(submitted_tags)) != len(submitted_tags):
            st.error(
                "Validation Error: Duplicate lamb tag numbers entered in the same birth event."
                if not is_arabic
                else "خطأ في التحقق: يوجد تكرار في أرقام آذان المواليد داخل نفس الولادة."
            )
        elif duplicate_tags:
            st.error(
                f"Duplicate Tag Exception: Tag(s) {', '.join(duplicate_tags)} already exist in herd table."
                if not is_arabic
                else f"خطأ تكرار: رقم الأذن ({', '.join(duplicate_tags)}) موجود مسبقاً في جدول القطيع."
            )
        else:
            try:
                db.register_birth_and_update_herd(
                    ewe_tag=str(ewe_tag).strip(),
                    birth_date=str(birth_date),
                    count=int(lambs_count),
                    foster_val=foster_ewe if foster_ewe else None,
                    comments=comments.strip(),
                    lambs_list=lambs_data,
                )
                st.success(
                    "Successfully registered birth event and updated herd registry!"
                    if not is_arabic
                    else "تم تسجيل حدث الولادة وتحديث سجل القطيع بنجاح!"
                )
                st.session_state.pop("df_births_cached", None)
                st.session_state.pop("df_herd_cached", None)
                try:
                    db.get_table_data.clear()
                except Exception:
                    pass
                st.rerun()
            except Exception as e:
                st.error(
                    f"Database Error: {e}"
                    if not is_arabic
                    else f"خطأ في قاعدة البيانات: {e}"
                )

# ===================================================
# 📊 SUMMARY METRICS, CHART, MONTHLY TABLE & LOGS
# ===================================================
st.markdown("---")
st.subheader(
    "Historical Birth Event Logs" if not is_arabic else "سجلات أحداث الولادة التاريخية"
)

if df_births is not None and not df_births.empty:
    total_events = int(len(df_births))
    lambs_series = (
        pd.to_numeric(df_births["lambs_count"], errors="coerce").fillna(0)
        if "lambs_count" in df_births.columns
        else pd.Series(dtype="float64")
    )
    total_lambs = int(lambs_series.sum()) if not lambs_series.empty else 0
    multiples_count = int((lambs_series >= 2).sum()) if not lambs_series.empty else 0

    m1, m2, m3 = st.columns(3)
    m1.metric(
        "Total Birth Events" if not is_arabic else "إجمالي حالات الولادة",
        total_events,
    )
    m2.metric(
        "Total Lambs Born" if not is_arabic else "إجمالي المواليد",
        total_lambs,
    )
    m3.metric(
        "Twin / Multiple Births" if not is_arabic else "ولادات توائم / متعددة",
        multiples_count,
    )

    if "birth_date" in df_births.columns and "lambs_count" in df_births.columns:
        chart_births = df_births.copy()
        parsed_dates = pd.to_datetime(chart_births["birth_date"], errors="coerce")
        chart_births = chart_births[parsed_dates.notna()].copy()
        chart_births["birth_month"] = parsed_dates[parsed_dates.notna()].dt.strftime(
            "%Y-%m"
        )
        chart_births["lambs_num"] = pd.to_numeric(
            chart_births["lambs_count"], errors="coerce"
        ).fillna(0)

        grouped_monthly = chart_births.groupby("birth_month", as_index=False)[
            "lambs_num"
        ].sum()
        monthly_lambs = pd.DataFrame(grouped_monthly).sort_values(by="birth_month")
        if not monthly_lambs.empty:
            fig_births = px.bar(
                monthly_lambs,
                x="birth_month",
                y="lambs_num",
                text_auto=True,
                title=(
                    "Lambs Born by Month" if not is_arabic else "عدد المواليد حسب الشهر"
                ),
                labels={
                    "birth_month": "Month" if not is_arabic else "الشهر",
                    "lambs_num": "Lambs Born" if not is_arabic else "عدد المواليد",
                },
            )
            st.plotly_chart(fig_births, width="stretch")

    # Births Count and Category by Month Table
    st.markdown(
        "#### "
        + (
            "Births Count & Category by Month"
            if not is_arabic
            else "عدد المواليد والفئة حسب الشهر"
        )
    )
    monthly_cat_df = build_monthly_category_births(df_births, df_herd)
    if not monthly_cat_df.empty:
        display_monthly_cat = monthly_cat_df.copy()
        if is_arabic:
            display_monthly_cat["Category"] = display_monthly_cat["Category"].apply(
                localize_category_cell
            )
            display_monthly_cat = display_monthly_cat.rename(
                columns={
                    "Month": "الشهر",
                    "Category": "الفئة",
                    "Births Count": "عدد المواليد",
                }
            )
        st.dataframe(display_monthly_cat, width="stretch", hide_index=True)
    else:
        st.info(
            "No monthly category birth breakdown available yet."
            if not is_arabic
            else "لا يوجد تفصيل شهري حسب الفئة حالياً."
        )

    st.markdown(
        "#### " + ("All Birth Records" if not is_arabic else "جميع سجلات الولادة")
    )
    display_births_df = df_births.copy()
    if is_arabic and "category" in display_births_df.columns:
        display_births_df["category"] = (
            display_births_df["category"].astype(str).apply(localize_category_cell)
        )

    st.dataframe(display_births_df, width="stretch", hide_index=True)
else:
    st.info(
        "📂 No historical lambing records found."
        if not is_arabic
        else "📂 لم يتم العثور على سجلات ولادة تاريخية."
    )
