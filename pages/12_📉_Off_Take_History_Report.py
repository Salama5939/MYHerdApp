import os
import sys
import pandas as pd
import plotly.express as px
import streamlit as st

# ===================================================
# 📂 Path management (must precede local imports)
# ===================================================
APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_ROOT not in sys.path:
    sys.path.insert(0, APP_ROOT)

import database as db  # noqa: E402
from translations import init_language_state, t, apply_rtl_styling  # noqa: E402

try:
    st.set_page_config(page_title="Off-Take History", page_icon="📉", layout="wide")
except Exception:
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


def _format_status(val: str) -> str:
    s = str(val or "").strip()
    if not is_arabic:
        return s
    stat_map = {
        "Sold": "مباع",
        "Slaughtered": "مذبوح",
        "Died": "نافق",
        "Zakate": "زكاة",
        "Donate": "تبرع",
    }
    return stat_map.get(s, s)


def _format_category(val: str) -> str:
    s = str(val or "").strip()
    if not is_arabic:
        return s
    cat_map = {
        "Fattening": "تسمين",
        "Ewes": "نعاج",
        "Ewe": "نعجة",
        "Pregnant": "حامل",
        "Permanent Sire": "كبش فحل",
        "(Small) (Female)": "صغير - أنثى",
        "(Small) (Male)": "صغير - ذكر",
        "Small - Female": "صغير - أنثى",
        "Small - Male": "صغير - ذكر",
    }
    return cat_map.get(s, s)


@st.cache_data(ttl=30)
def load_offtake_data() -> pd.DataFrame:
    return db.get_table_data("herd")


st.title(t("nav_12"))
st.caption(
    tr(
        "Complete audit trail of animals exited from the herd (Slaughtered, Sold, Died, Zakate, Donate).",
        "سجل التدقيق الكامل للحيوانات المستبعدة من القطيع (مذبوح، مباع، نافق، زكاة، تبرع).",
    )
)

col_nav1, col_nav2, col_nav3 = st.columns([2, 5, 2])
with col_nav1:
    db.draw_home_button()
with col_nav3:
    if st.button(tr("🔄 Refresh Data", "🔄 تحديث البيانات"), width="stretch"):
        st.cache_data.clear()
        st.rerun()

df_herd = load_offtake_data()
if df_herd is None or df_herd.empty:
    st.warning(
        tr(
            "No data found in the 'herd' table.",
            "لم يتم العثور على بيانات في جدول القطيع.",
        )
    )
    st.stop()

excluded_statuses = ["Slaughtered", "Sold", "Died", "Zakate", "Donate"]
work_df = df_herd.copy()
work_df["_raw_status"] = work_df["status"].fillna("").astype(str).str.strip()
work_df["_raw_category"] = (
    work_df.get("category", pd.Series("", index=work_df.index))
    .fillna("")
    .astype(str)
    .str.strip()
)

off_take_df = work_df[work_df["_raw_status"].isin(excluded_statuses)].copy()
if off_take_df.empty:
    st.success(
        tr(
            "No off-take (Sold/Slaughtered/Died/Zakate/Donate) records found.",
            "لم يتم العثور على سجلات استبعاد (مباع/مذبوح/نافق/زكاة/تبرع).",
        )
    )
    st.stop()

# Parse numeric & date fields safely
off_take_df["_purchase_price"] = pd.to_numeric(
    off_take_df.get(
        "purchase_price", pd.Series(index=off_take_df.index, dtype="object")
    ),
    errors="coerce",
).fillna(0.0)
off_take_df["_sale_price"] = pd.to_numeric(
    off_take_df.get("sale_price", pd.Series(index=off_take_df.index, dtype="object")),
    errors="coerce",
).fillna(0.0)
off_take_df["_birth_dt"] = pd.to_datetime(
    off_take_df.get("birth_date", pd.Series(index=off_take_df.index, dtype="object")),
    errors="coerce",
)
off_take_df["_reg_dt"] = pd.to_datetime(
    off_take_df.get(
        "registration_date", pd.Series(index=off_take_df.index, dtype="object")
    ),
    errors="coerce",
)
off_take_df["_sale_dt"] = pd.to_datetime(
    off_take_df.get("sale_date", pd.Series(index=off_take_df.index, dtype="object")),
    errors="coerce",
)
off_take_df["_transfer_dt"] = pd.to_datetime(
    off_take_df.get(
        "transfer_date", pd.Series(index=off_take_df.index, dtype="object")
    ),
    errors="coerce",
)
off_take_df["_exit_dt"] = off_take_df["_sale_dt"].fillna(off_take_df["_transfer_dt"])

# KPI Metrics across all off-take records
total_removed = len(off_take_df)
slaughtered_cnt = int((off_take_df["_raw_status"] == "Slaughtered").sum())
sold_cnt = int((off_take_df["_raw_status"] == "Sold").sum())
died_other_cnt = int(
    off_take_df["_raw_status"].isin(["Died", "Zakate", "Donate"]).sum()
)
total_sale_rev = float(off_take_df["_sale_price"].sum())

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric(tr("Total Removed", "إجمالي المستبعد"), str(total_removed))
k2.metric(tr("Slaughtered", "مذبوح"), str(slaughtered_cnt))
k3.metric(tr("Sold", "مباع"), str(sold_cnt))
k4.metric(tr("Died / Zakate / Donate", "نافق / زكاة / تبرع"), str(died_other_cnt))
k5.metric(tr("Total Sale Revenue", "إجمالي إيرادات البيع"), f"{total_sale_rev:,.0f}")

# Filters row
f1, f2 = st.columns(2)
available_statuses = [
    s for s in excluded_statuses if s in set(off_take_df["_raw_status"])
]
status_options = ["ALL"] + available_statuses
with f1:
    selected_status = st.selectbox(
        tr("Filter by Exit Reason", "تصفية حسب سبب الاستبعاد"),
        options=status_options,
        format_func=lambda k: (
            tr("ALL (All Off-Take)", "الكل (جميع المستبعدات)")
            if k == "ALL"
            else _format_status(k)
        ),
        key="p12_status_filter",
    )

available_cats = sorted([c for c in off_take_df["_raw_category"].unique() if c])
cat_options = ["ALL"] + available_cats
with f2:
    selected_cat = st.selectbox(
        tr("Filter by Category", "تصفية حسب الفئة"),
        options=cat_options,
        format_func=lambda k: (
            tr("ALL (All Categories)", "الكل (جميع الفئات)")
            if k == "ALL"
            else _format_category(k)
        ),
        key="p12_cat_filter",
    )

filtered_df = off_take_df.copy()
if selected_status != "ALL":
    filtered_df = filtered_df[filtered_df["_raw_status"] == selected_status]
if selected_cat != "ALL":
    filtered_df = filtered_df[filtered_df["_raw_category"] == selected_cat]

filtered_df = filtered_df.sort_values(
    by=["_exit_dt", "_raw_status", "tag_no"],
    ascending=[False, True, True],
    na_position="last",
)

filtered_df["Status_Display"] = filtered_df["_raw_status"].apply(_format_status)
filtered_df["Category_Display"] = filtered_df["_raw_category"].apply(_format_category)
filtered_df["Net_Diff"] = filtered_df["_sale_price"] - filtered_df["_purchase_price"]
comments = (
    filtered_df["comments"].fillna("")
    if "comments" in filtered_df.columns
    else pd.Series("", index=filtered_df.index)
)

if not is_arabic:
    disp = pd.DataFrame(
        {
            "Tag #": filtered_df["tag_no"],
            "Status": filtered_df["Status_Display"],
            "Category": filtered_df["Category_Display"],
            "Birth Date": filtered_df["_birth_dt"],
            "Exit / Sale Date": filtered_df["_exit_dt"],
            "Purchase Price": filtered_df["_purchase_price"],
            "Sale Price": filtered_df["_sale_price"],
            "Net Difference": filtered_df["Net_Diff"],
            "Comments": comments,
        }
    )
    fmt_dict = {
        "Birth Date": "{:%Y-%m-%d}",
        "Exit / Sale Date": "{:%Y-%m-%d}",
        "Purchase Price": "{:,.2f}",
        "Sale Price": "{:,.2f}",
        "Net Difference": "{:,.2f}",
    }
    chart_title = "Off-Take Count by Exit Reason"
    x_col = "Exit Reason"
    y_col = "Animals Count"
else:
    disp = pd.DataFrame(
        {
            "رقم الأذن": filtered_df["tag_no"],
            "الحالة": filtered_df["Status_Display"],
            "الفئة": filtered_df["Category_Display"],
            "تاريخ الميلاد": filtered_df["_birth_dt"],
            "تاريخ الاستبعاد / البيع": filtered_df["_exit_dt"],
            "سعر الشراء": filtered_df["_purchase_price"],
            "سعر البيع": filtered_df["_sale_price"],
            "صافي الفرق": filtered_df["Net_Diff"],
            "الملاحظات": comments,
        }
    )
    fmt_dict = {
        "تاريخ الميلاد": "{:%Y-%m-%d}",
        "تاريخ الاستبعاد / البيع": "{:%Y-%m-%d}",
        "سعر الشراء": "{:,.2f}",
        "سعر البيع": "{:,.2f}",
        "صافي الفرق": "{:,.2f}",
    }
    chart_title = "عدد الحيوانات المستبعدة حسب السبب"
    x_col = "سبب الاستبعاد"
    y_col = "عدد الحيوانات"

st.subheader(
    tr(
        f"Off-Take Audit Ledger ({len(disp)} records shown)",
        f"سجل تدقيق الحيوانات المستبعدة ({len(disp)} سجل معروض)",
    )
)
disp_style = disp.style
for column, formatter in fmt_dict.items():
    disp_style = disp_style.format(formatter, subset=[column], na_rep="-")
st.dataframe(
    disp_style,
    width="stretch",
    hide_index=True,
)

# Summary & Chart
c_left, c_right = st.columns([1, 2])
with c_left:
    st.markdown(f"### {tr('Summary by Reason', 'الملخص حسب السبب')}")
    sum_df = (
        filtered_df.groupby("Status_Display", as_index=False)
        .agg(
            cnt=("tag_no", "count"),
            purch=("_purchase_price", "sum"),
            sale=("_sale_price", "sum"),
        )
        .sort_values("cnt", ascending=False)
    )
    if not is_arabic:
        sum_df.columns = ["Exit Reason", "Count", "Purchase Cost", "Sale Revenue"]
        sum_fmt = {"Purchase Cost": "{:,.0f}", "Sale Revenue": "{:,.0f}"}
    else:
        sum_df.columns = ["سبب الاستبعاد", "العدد", "تكلفة الشراء", "إيرادات البيع"]
        sum_fmt = {"تكلفة الشراء": "{:,.0f}", "إيرادات البيع": "{:,.0f}"}
    sum_style = sum_df.style
    for column, formatter in sum_fmt.items():
        sum_style = sum_style.format(formatter, subset=[column], na_rep="-")
    st.dataframe(
        sum_style,
        width="stretch",
        hide_index=True,
    )

with c_right:
    if not sum_df.empty:
        chart_df = sum_df.iloc[:, :2].copy()
        chart_df.columns = [x_col, y_col]
        fig = px.bar(chart_df, x=x_col, y=y_col, title=chart_title)
        st.plotly_chart(fig, use_container_width=True)

csv_bytes = disp.to_csv(index=False).encode("utf-8-sig")
st.download_button(
    label=tr("⬇️ Download Off-Take Ledger (CSV)", "⬇️ تحميل سجل الاستبعاد (CSV)"),
    data=csv_bytes,
    file_name="off_take_history_report.csv",
    mime="text/csv",
)

tip_text = (
    "💡 **Audit Tip:** Cross-reference these exited tags against slaughterhouse receipts, sales vouchers, and `financial_transactions` to ensure every off-take event is financially reconciled."
    if not is_arabic
    else "💡 **نصيحة تدقيقية:** قارن أرقام الأذن المستبعدة مع إيصالات الذبح وفواتير البيع وقيود المعاملات المالية للتأكد من مطابقة كل عملية استبعاد مالياً."
)
st.info(tip_text)
