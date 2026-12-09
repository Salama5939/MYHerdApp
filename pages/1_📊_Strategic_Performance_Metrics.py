import os
import sys
import importlib
from datetime import datetime, timedelta

import streamlit as st

try:
    px = importlib.import_module("plotly.express")
except ModuleNotFoundError:
    st.error(
        "The required 'plotly' package is not installed. Please install it and restart the app."
    )
    st.stop()

try:
    pd = importlib.import_module("pandas")
except ModuleNotFoundError:
    st.error(
        "The required 'pandas' package is not installed. Please install it and restart the app."
    )
    st.stop()

# ===================================================
# 🎨 PAGE CONFIGURATION & LAYOUT
# ===================================================
st.set_page_config(
    page_title="Strategic Performance Metrics",
    page_icon="📊",
    layout="wide",
)

st.markdown(
    """
    <style>
        [data-testid="stMetricValue"] {
            font-size: 1.25rem !important;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.75rem !important;
            white-space: nowrap !important;
        }
        [data-testid="stHorizontalBlock"] {
            gap: 0.45rem !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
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


def safe_t(key: str, default: str) -> str:
    val = t(key)
    return str(val) if val and val != key else default


def normalize_category_label(cat_val) -> str:
    text = str(cat_val).strip() if pd.notna(cat_val) else "Uncategorized"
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


def localize_category(cat_label: str) -> str:
    if not is_arabic:
        return cat_label
    arabic_overrides = {
        "Ewes": "نعاج",
        "Pregnant": "حامل",
        "Fattening": "تسمين",
        "Permanent Sire": "كبش رئيسي",
        "(Small) (Female)": "صغير - أنثى",
        "(Small) (Male)": "صغير - ذكر",
    }
    return arabic_overrides.get(cat_label, ar_dict.get(cat_label, cat_label))


# ===================================================
# 🧭 HEADER & LIVE REFRESH BAR
# ===================================================
st.title(t("nav_1"))

col_nav1, col_nav2, col_nav3 = st.columns([2, 4, 2])
with col_nav1:
    db.draw_home_button()
with col_nav3:
    refresh_label = (
        "🔄 Refresh Live Data" if not is_arabic else "🔄 تحديث البيانات المباشرة"
    )
    if st.button(refresh_label, width="stretch"):
        st.session_state.pop("df_herd_cached", None)
        cache_clear = getattr(db.get_table_data, "cache_clear", None)
        if cache_clear is not None:
            cache_clear()
        st.rerun()

st.markdown("---")

# ===================================================
# 🌾 DATA LOADING
# ===================================================
if "df_herd_cached" in st.session_state and st.session_state.df_herd_cached is not None:
    df_herd = st.session_state.df_herd_cached
else:
    try:
        df_herd = db.get_table_data("herd")
        st.session_state.df_herd_cached = df_herd
    except Exception as e:
        st.error(
            f"🚨 DATABASE CONNECTION ERROR: {e}"
            if not is_arabic
            else f"🚨 خطأ في الاتصال بقاعدة البيانات: {e}"
        )
        st.stop()

if df_herd is None or df_herd.empty:
    st.info(safe_t("no_active_herd", "📂 No active herd logs found."))
    st.stop()

# ===================================================
# 🔢 CALCULATIONS (EXCLUDING OFF-TAKE & LOST TAGS)
# ===================================================
try:
    excluded_statuses = list(db.get_excluded_statuses())
except Exception:
    excluded_statuses = ["Died", "Slaughtered", "Sold", "Zakate", "Donate", "LostTag#"]

active_df = df_herd.loc[
    [status not in excluded_statuses for status in df_herd["status"]]
].copy()

if active_df.empty:
    st.info(safe_t("no_active_herd", "📂 No active herd logs found."))
    st.stop()

active_df["normalized_category"] = active_df["category"].apply(normalize_category_label)
active_df["birth_date_dt"] = pd.to_datetime(
    active_df["birth_date"].astype(str).tolist(), errors="coerce"
)
two_months_ago = pd.Timestamp(datetime.now() - timedelta(days=60))

is_newborn = active_df["birth_date_dt"].notna() & (
    active_df["birth_date_dt"] >= two_months_ago
)
active_df["age_group"] = is_newborn.map(
    {
        True: "Newborns (0–60d)" if not is_arabic else "مواليد (0-60 يوم)",
        False: "Mature / Older" if not is_arabic else "بالغ / أكبر سناً",
    }
)

newborns_df = active_df[is_newborn]
others_df = active_df[~is_newborn]

category_counts = others_df["normalized_category"].value_counts()

# ===================================================
# 📊 TOP KPI METRICS (SINGLE LINE)
# ===================================================
st.subheader(
    safe_t("current_inventory_status", "Current Inventory Status (Living Herd)")
)

kpi_items = [
    (safe_t("total_living", "Total Living"), int(len(active_df))),
    (safe_t("newborns_label", "Newborns (0-2m)"), int(len(newborns_df))),
]
for cat_name, cnt in category_counts.items():
    kpi_items.append((localize_category(str(cat_name)), int(cnt)))

cols = st.columns(len(kpi_items))
for idx, (label, val) in enumerate(kpi_items):
    cols[idx].metric(label, val)

st.markdown("---")

# ===================================================
# 📈 VISUALIZATIONS
# ===================================================
st.markdown(f"### {t('structural_breakdowns')}")

filter_options = ["All Categories"] + sorted(category_counts.index.tolist())
filter_labels = {
    opt: (
        ("كل الفئات" if opt == "All Categories" else localize_category(opt))
        if is_arabic
        else opt
    )
    for opt in filter_options
}
selected_filter = st.selectbox(
    "Focus Category in Charts:" if not is_arabic else "تحديد فئة للتركيز في الرسوم:",
    options=filter_options,
    format_func=lambda x: filter_labels.get(x) or str(x),
)

chart_df = category_counts.reset_index()
chart_df.columns = ["category_raw", "count"]
chart_df["display_category"] = chart_df["category_raw"].apply(localize_category)

if selected_filter != "All Categories":
    chart_df["highlight"] = chart_df["category_raw"].apply(
        lambda x: (
            ("Selected" if not is_arabic else "محدد")
            if x == selected_filter
            else ("Other" if not is_arabic else "أخرى")
        )
    )
    color_col = "highlight"
else:
    color_col = "display_category"

chart_col1, chart_col2 = st.columns(2)

with chart_col1:
    st.markdown(f"**{t('herd_structure_title')}**")
    fig_bar = px.bar(
        chart_df,
        x="display_category",
        y="count",
        color=color_col,
        text_auto=True,
        labels={
            "display_category": "Category" if not is_arabic else "الفئة",
            "count": "Headcount" if not is_arabic else "عدد الرؤوس",
        },
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    fig_bar.update_layout(
        showlegend=(selected_filter != "All Categories"), xaxis_title=None
    )
    st.plotly_chart(fig_bar, width="stretch")

with chart_col2:
    st.markdown(f"**{t('allocation_ratio_title')}**")
    fig_pie = px.pie(
        chart_df,
        values="count",
        names="display_category",
        hole=0.42,
        color_discrete_sequence=px.colors.qualitative.Pastel,
    )
    fig_pie.update_traces(textinfo="label+percent+value")
    st.plotly_chart(fig_pie, width="stretch")

st.markdown("---")
st.markdown(
    "**Age Cohort Split Within Active Herd (Newborns ≤60 Days vs. Mature Herd)**"
    if not is_arabic
    else "**توزيع الفئات العمرية داخل القطيع النشط (المواليد ≤60 يوماً مقابل البالغين)**"
)

cohort_summary = (
    active_df.groupby(["normalized_category", "age_group"])
    .size()
    .reset_index(name="headcount")
)
cohort_summary["display_category"] = cohort_summary["normalized_category"].apply(
    localize_category
)

fig_cohort = px.bar(
    cohort_summary,
    x="display_category",
    y="headcount",
    color="age_group",
    barmode="stack",
    text_auto=True,
    labels={
        "display_category": "Category" if not is_arabic else "الفئة",
        "headcount": "Headcount" if not is_arabic else "عدد الرؤوس",
        "age_group": "Age Group" if not is_arabic else "الفئة العمرية",
    },
    color_discrete_sequence=["#2b6cb0", "#68d391"],
)
fig_cohort.update_layout(xaxis_title=None)
st.plotly_chart(fig_cohort, width="stretch")
