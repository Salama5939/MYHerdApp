
import datetime
import os
import sys
import pandas as pd
import streamlit as st

# ===================================================
# 📂 Path management
parent_dir = os.path.dirname(os.path.dirname(__file__))
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

import database as db
from translations import apply_rtl_styling, init_language_state, t

# ===================================================

# 🖥️ Force Wide Layout to use full screen space
st.set_page_config(page_title="Growth, Achievement & Gain Economics", layout="wide")

# 🔒 SECURITY ACCESS LOCK & LANGUAGE INITIALIZATION
if "authenticated" not in st.session_state or not st.session_state.get(
    "authenticated", False
):
    st.warning("🔒 Access Denied. Please log in on the main Home Page first.")
    st.stop()

init_language_state()
apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"

TARGET_WEIGHT_KG = 47.0
LOW_ADG_THRESHOLD_G = 170.0
HIGH_ADG_THRESHOLD_G = 250.0

page_title = (
    f"{t('nav_7')} & {t('nav_8')}"
    if t("nav_7") != "nav_7" and t("nav_8") != "nav_8"
    else (
        "Growth, Achievement & Gain Economics"
        if not is_arabic
        else "تقرير النمو والإنجاز واقتصاديات الزيادة"
    )
)
st.title(page_title)
db.draw_home_button()


def _get_active_tags(df_herd: pd.DataFrame) -> set:
    """Returns active tag_no set using dynamic excluded statuses plus LostTag# safety."""
    if hasattr(db, "get_excluded_statuses"):
        try:
            excluded = list(db.get_excluded_statuses())
        except Exception:
            excluded = [
                "Died",
                "Slaughtered",
                "Sold",
                "Zakate",
                "Donate",
                "LostTag#",
            ]
    else:
        excluded = [
            "Died",
            "Slaughtered",
            "Sold",
            "Zakate",
            "Donate",
            "LostTag#",
        ]

    if "LostTag#" not in excluded:
        excluded.append("LostTag#")

    active_df = df_herd[~df_herd["status"].astype(str).str.strip().isin(excluded)]
    return set(active_df["tag_no"].astype(str).str.strip().unique())


def _classify_adg_band(
    adg_g: float | None, arabic: bool, has_valid_weights: bool = True
) -> str:
    """Classifies daily gain only when valid weight history exists."""
    if not has_valid_weights or adg_g is None or pd.isna(adg_g):
        return (
            "⚠️ بيانات وزن ناقصة" if arabic else "⚠️ Missing / Incomplete Weight Data"
        )
    if adg_g < LOW_ADG_THRESHOLD_G:
        return (
            "⚠️ مراجعة عليقة التغذية (<170 جم/يوم)"
            if arabic
            else "⚠️ Recipe Care (<170 g/day)"
        )
    if adg_g > HIGH_ADG_THRESHOLD_G:
        return (
            "🚀 معدل نمو مرتفع (>250 جم/يوم)" if arabic else "🚀 High Gain (>250 g/day)"
        )
    return "✅ معدل طبيعي (170–250 جم/يوم)" if arabic else "✅ On Track (170–250 g/day)"


def _compute_gain_economics(
    gain_kg: float | None,
    days: int,
    actual_feed_cost: float,
    cost_mode: str,
    scenario_daily_cost: float,
    sale_price_per_kg: float,
) -> dict:
    """Computes cost/g, cost/kg gained, and margin/kg gained from valid weights and feed costs."""
    if gain_kg is None or pd.isna(gain_kg) or days <= 0:
        return {
            "adg_g": None,
            "daily_feed_cost": None,
            "total_feed_cost": round(actual_feed_cost, 2),
            "cost_per_g": None,
            "cost_per_kg": None,
            "margin_per_kg": None,
            "cost_source": "N/A",
        }

    adg_g = (gain_kg / days) * 1000.0

    if cost_mode == "actual" and actual_feed_cost > 0:
        total_fc = actual_feed_cost
        daily_fc = actual_feed_cost / days
        source_label = "Actual (weight_logs)"
    else:
        daily_fc = scenario_daily_cost
        total_fc = scenario_daily_cost * days
        source_label = "Scenario / Fallback (EGP/day)"

    if adg_g > 0:
        cost_per_g = daily_fc / adg_g
        cost_per_kg = cost_per_g * 1000.0
        margin_per_kg = sale_price_per_kg - cost_per_kg
    else:
        cost_per_g = None
        cost_per_kg = None
        margin_per_kg = None

    return {
        "adg_g": round(adg_g, 1),
        "daily_feed_cost": round(daily_fc, 2),
        "total_feed_cost": round(total_fc, 2),
        "cost_per_g": round(cost_per_g, 4) if cost_per_g is not None else None,
        "cost_per_kg": round(cost_per_kg, 2) if cost_per_kg is not None else None,
        "margin_per_kg": (
            round(margin_per_kg, 2) if margin_per_kg is not None else None
        ),
        "cost_source": source_label,
    }


# ===================================================
# 1. FETCH & PREPARE DATA
# ===================================================
df_herd = db.get_table_data("herd")
df_logs = db.get_table_data("weight_logs")

if df_herd.empty or df_logs.empty:
    st.warning(
        "No performance logs or herd data available."
        if not is_arabic
        else "لا توجد سجلات أداء أو بيانات قطيع متاحة."
    )
    st.stop()

active_tags = _get_active_tags(df_herd)
df_logs = df_logs.copy()
df_logs["tag_no"] = df_logs["tag_no"].astype(str).str.strip()
df_logs = df_logs[df_logs["tag_no"].isin(active_tags)].copy()

if df_logs.empty:
    st.warning(
        "No performance logs available for currently active herd."
        if not is_arabic
        else "لا توجد سجلات أداء متاحة للقطيع النشط حالياً."
    )
    st.stop()

df_logs["weigh_date"] = pd.to_datetime(df_logs["weigh_date"], errors="coerce")
df_logs["weight_kg_raw"] = pd.to_numeric(df_logs["weight_kg"], errors="coerce")
df_logs["valid_weight_kg"] = df_logs["weight_kg_raw"].where(
    df_logs["weight_kg_raw"].notna() & (df_logs["weight_kg_raw"] > 0)
)

if "feed_cost" in df_logs.columns:
    df_logs["feed_cost"] = pd.to_numeric(df_logs["feed_cost"], errors="coerce").fillna(
        0.0
    )
else:
    df_logs["feed_cost"] = 0.0

if "feed_consumed_since_last_kg" in df_logs.columns:
    df_logs["feed_consumed_since_last_kg"] = pd.to_numeric(
        df_logs["feed_consumed_since_last_kg"], errors="coerce"
    )

sort_cols = ["tag_no", "weigh_date"] + (["id"] if "id" in df_logs.columns else [])
df_logs = df_logs.sort_values(by=sort_cols).reset_index(drop=True)

cat_lookup = (
    df_herd.assign(tag_clean=df_herd["tag_no"].astype(str).str.strip())
    .set_index("tag_clean")["category"]
    .to_dict()
)

# ===================================================
# 2. INTERACTIVE GAIN-ECONOMICS CONTROLS (TOGGLE + INPUTS)
# ===================================================
st.subheader(
    "Gain Economics Parameters"
    if not is_arabic
    else "معايير اقتصاديات الزيادة اليومية والربحية"
)

ctrl1, ctrl2, ctrl3 = st.columns([2, 1, 1])

mode_options = ["actual", "scenario"]
cost_mode = ctrl1.radio(
    ("Feed Cost Calculation Mode:" if not is_arabic else "طريقة حساب تكلفة الأعلاف:"),
    options=mode_options,
    format_func=lambda m: (
        "Actual weight_logs Feed Cost (with Daily Fallback)"
        if m == "actual" and not is_arabic
        else (
            "التكلفة الفعلية من سجل الأوزان (مع افتراضي يومي عند عدم التسجيل)"
            if m == "actual"
            else (
                "Scenario Daily Feed Cost Input (EGP/day)"
                if not is_arabic
                else "محاكاة التكلفة اليومية للأعلاف (ج.م/يوم)"
            )
        )
    ),
    horizontal=True,
    key="gain_econ_cost_mode",
)

scenario_daily_cost = ctrl2.number_input(
    (
        "Daily Feed Cost (EGP/day):"
        if not is_arabic
        else "تكلفة العلف اليومية (ج.م/يوم):"
    ),
    min_value=0.0,
    max_value=500.0,
    value=15.0,
    step=0.5,
    key="gain_econ_daily_cost",
)

sale_price_per_kg = ctrl3.number_input(
    (
        "Selling Price / Kg Gained (EGP):"
        if not is_arabic
        else "سعر البيع / كجم زيادة (ج.م):"
    ),
    min_value=0.0,
    max_value=2000.0,
    value=250.0,
    step=5.0,
    key="gain_econ_sale_price",
)

# ===================================================
# 3. BUILD FLEET SUMMARY & ACHIEVEMENT TABLES
# ===================================================
summary_rows = []
achievement_rows = []

for tag, g in df_logs.groupby("tag_no", sort=False):
    g = g.reset_index(drop=True)
    valid_g = g[g["valid_weight_kg"].notna()].reset_index(drop=True)
    n_valid_weights = len(valid_g)
    actual_total_fc = float(g["feed_cost"].sum())

    if n_valid_weights >= 1:
        start_w = float(valid_g.iloc[0]["valid_weight_kg"])
        curr_w = float(valid_g.iloc[-1]["valid_weight_kg"])
        start_dt = valid_g.iloc[0]["weigh_date"]
        last_dt = valid_g.iloc[-1]["weigh_date"]
    else:
        start_w = None
        curr_w = None
        start_dt = g.iloc[0]["weigh_date"]
        last_dt = g.iloc[-1]["weigh_date"]

    if n_valid_weights >= 2:
        assert start_w is not None and curr_w is not None
        overall_gain = curr_w - start_w
        overall_days = (
            int((last_dt - start_dt).days)
            if pd.notna(start_dt) and pd.notna(last_dt)
            else 0
        )
        prev_w = float(valid_g.iloc[-2]["valid_weight_kg"])
        prev_dt = valid_g.iloc[-2]["weigh_date"]
        latest_gain = curr_w - prev_w
        latest_days = (
            int((last_dt - prev_dt).days)
            if pd.notna(prev_dt) and pd.notna(last_dt)
            else 0
        )
        latest_adg_g = (
            round((latest_gain / latest_days) * 1000.0, 1) if latest_days > 0 else None
        )
    else:
        overall_gain = None
        overall_days = 0
        latest_gain = None
        latest_days = 0
        latest_adg_g = None

    overall_econ = _compute_gain_economics(
        gain_kg=overall_gain,
        days=overall_days,
        actual_feed_cost=actual_total_fc,
        cost_mode=cost_mode,
        scenario_daily_cost=scenario_daily_cost,
        sale_price_per_kg=sale_price_per_kg,
    )

    has_valid_interval = n_valid_weights >= 2 and overall_days > 0
    if curr_w is None:
        target_status = "⚠️ وزن غير مسجل" if is_arabic else "⚠️ Missing Weight"
    elif curr_w >= TARGET_WEIGHT_KG:
        target_status = (
            f"✅ تم بلوغ الهدف (>={int(TARGET_WEIGHT_KG)} كجم)"
            if is_arabic
            else f"✅ Target Reached (>={int(TARGET_WEIGHT_KG)}kg)"
        )
    else:
        target_status = "⏳ قيد التنفيذ" if is_arabic else "⏳ In Progress"

    adg_band = _classify_adg_band(
        overall_econ["adg_g"], is_arabic, has_valid_weights=has_valid_interval
    )

    summary_rows.append(
        {
            "tag_no": tag,
            "Category": cat_lookup.get(tag, ""),
            "Weights_Count": n_valid_weights,
            "Starting_Weight_Kg": round(start_w, 2) if start_w is not None else None,
            "Current_Weight_Kg": round(curr_w, 2) if curr_w is not None else None,
            "Start_Date": start_dt.strftime("%Y-%m-%d") if pd.notna(start_dt) else "",
            "Last_Date": last_dt.strftime("%Y-%m-%d") if pd.notna(last_dt) else "",
            "Overall_Gain_Kg": (
                round(overall_gain, 2) if overall_gain is not None else None
            ),
            "Overall_ADG_g_day": (
                overall_econ["adg_g"] if has_valid_interval else None
            ),
            "Latest_Gain_Kg": (
                round(latest_gain, 2) if latest_gain is not None else None
            ),
            "Latest_ADG_g_day": latest_adg_g,
            "ADG_Band": adg_band,
            "Daily_Feed_Cost_EGP": overall_econ["daily_feed_cost"],
            "Cost_Per_Kg_Gained_EGP": overall_econ["cost_per_kg"],
            "Margin_Per_Kg_Gained_EGP": overall_econ["margin_per_kg"],
            "Cost_Basis": overall_econ["cost_source"],
            "Target_Status": target_status,
        }
    )

    ach_gain = (
        round(curr_w - start_w, 2)
        if (curr_w is not None and start_w is not None)
        else None
    )
    achievement_rows.append(
        {
            "tag_no": tag,
            "Total_Weights_Recorded": n_valid_weights,
            "Starting_Weight": round(start_w, 2) if start_w is not None else None,
            "Current_Weight": round(curr_w, 2) if curr_w is not None else None,
            "Start_Date": start_dt.strftime("%Y-%m-%d") if pd.notna(start_dt) else "",
            "Last_Date": last_dt.strftime("%Y-%m-%d") if pd.notna(last_dt) else "",
            "Total_Gain_Kg": ach_gain,
            "Status": target_status,
        }
    )

summary_df = pd.DataFrame(summary_rows)
summary_df["_tag_sort"] = pd.to_numeric(summary_df["tag_no"], errors="coerce")
summary_df = (
    summary_df.sort_values(by=["_tag_sort", "tag_no"])
    .drop(columns=["_tag_sort"])
    .reset_index(drop=True)
)

achievement_df = pd.DataFrame(achievement_rows)
achievement_df["_tag_sort"] = pd.to_numeric(achievement_df["tag_no"], errors="coerce")
achievement_df = (
    achievement_df.sort_values(by=["_tag_sort", "tag_no"])
    .drop(columns=["_tag_sort"])
    .reset_index(drop=True)
)

# ===================================================
# 4. THREE-TAB LAYOUT (PERFORMANCE + INDIVIDUAL + ACHIEVEMENTS)
# ===================================================
tab1, tab2, tab3 = st.tabs(
    [
        (
            "🏆 Herd Achievement & Gain Economics"
            if not is_arabic
            else "🏆 إنجاز القطيع واقتصاديات الزيادة"
        ),
        (
            "📈 Individual Tag Performance"
            if not is_arabic
            else "📈 الأداء الفردي وسجل الأوزان"
        ),
        (
            "🎯 Weight Target Summary (47 kg)"
            if not is_arabic
            else "🎯 ملخص بلوغ الهدف (47 كجم)"
        ),
    ]
)

# ---------------------------------------------------
# TAB 1: HERD ACHIEVEMENT & GAIN ECONOMICS
# ---------------------------------------------------
with tab1:
    st.subheader(
        (
            f"Herd Achievement & Daily Gain Economics (Target >="
            f" {int(TARGET_WEIGHT_KG)} kg)"
            if not is_arabic
            else (
                f"ملخص إنجاز القطيع واقتصاديات الزيادة (الهدف >="
                f" {int(TARGET_WEIGHT_KG)} كجم)"
            )
        )
    )

    weighed_only_df = summary_df[summary_df["Current_Weight_Kg"].notna()]
    total_weighed = len(weighed_only_df)
    reached_cnt = int((weighed_only_df["Current_Weight_Kg"] >= TARGET_WEIGHT_KG).sum())
    low_adg_df = summary_df[
        summary_df["Overall_ADG_g_day"].notna()
        & (summary_df["Overall_ADG_g_day"] < LOW_ADG_THRESHOLD_G)
    ]
    high_adg_df = summary_df[
        summary_df["Overall_ADG_g_day"].notna()
        & (summary_df["Overall_ADG_g_day"] > HIGH_ADG_THRESHOLD_G)
    ]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "Active Weighed Tags" if not is_arabic else "الأكواد النشطة الموزونة",
        str(total_weighed),
    )
    k2.metric(
        (
            f"Target Reached (>={int(TARGET_WEIGHT_KG)}kg)"
            if not is_arabic
            else f"بلغ الهدف (>={int(TARGET_WEIGHT_KG)} كجم)"
        ),
        str(reached_cnt),
    )
    k3.metric(
        (
            "⚠️ Recipe Care (<170 g/day)"
            if not is_arabic
            else "⚠️ مراجعة العليقة (<170 جم/يوم)"
        ),
        str(len(low_adg_df)),
    )
    k4.metric(
        (
            "🚀 High Gain (>250 g/day)"
            if not is_arabic
            else "🚀 نمو مرتفع (>250 جم/يوم)"
        ),
        str(len(high_adg_df)),
    )

    if not low_adg_df.empty:
        low_tags_str = ", ".join(low_adg_df["tag_no"].tolist())
        st.warning(
            (
                f"⚠️ **Feeding Recipe Care (<170 g/day) — {len(low_adg_df)}"
                f" Tag(s):** {low_tags_str}"
                if not is_arabic
                else (
                    "⚠️ **تنبيه مراجعة عليقة التغذية (<170 جم/يوم) —"
                    f" ({len(low_adg_df)}) كود:** {low_tags_str}"
                )
            )
        )

    if not high_adg_df.empty:
        high_tags_str = ", ".join(high_adg_df["tag_no"].tolist())
        st.success(
            (
                f"🚀 **High Gain Performers (>250 g/day) — {len(high_adg_df)}"
                f" Tag(s):** {high_tags_str}"
                if not is_arabic
                else (
                    f"🚀 **أعلى معدلات نمو (>250 جم/يوم) — ({len(high_adg_df)})"
                    f" كود:** {high_tags_str}"
                )
            )
        )

    filter_choices = [
        "All",
        "Recipe Care (<170 g/day)",
        "High Gain (>250 g/day)",
        f"Target Reached (>={int(TARGET_WEIGHT_KG)}kg)",
        f"In Progress (<{int(TARGET_WEIGHT_KG)}kg)",
        "Missing Weight",
    ]
    selected_filter = st.selectbox(
        "Filter Fleet View:" if not is_arabic else "تصفية عرض القطيع:",
        options=filter_choices,
        format_func=lambda opt: (
            {
                "All": "الكل (All)",
                "Recipe Care (<170 g/day)": "⚠️ مراجعة العليقة (<170 جم/يوم)",
                "High Gain (>250 g/day)": "🚀 نمو مرتفع (>250 جم/يوم)",
                f"Target Reached (>={int(TARGET_WEIGHT_KG)}kg)": (
                    f"✅ بلغ الهدف (>={int(TARGET_WEIGHT_KG)} كجم)"
                ),
                f"In Progress (<{int(TARGET_WEIGHT_KG)}kg)": (
                    f"⏳ قيد التنفيذ (<{int(TARGET_WEIGHT_KG)} كجم)"
                ),
                "Missing Weight": "⚠️ وزن غير مسجل",
            }.get(opt, str(opt))
            if is_arabic
            else opt
        ),
        key="tab1_fleet_filter",
    )

    view_df = summary_df.copy()
    if selected_filter == "Recipe Care (<170 g/day)":
        view_df = view_df[
            view_df["Overall_ADG_g_day"].notna()
            & (view_df["Overall_ADG_g_day"] < LOW_ADG_THRESHOLD_G)
        ]
    elif selected_filter == "High Gain (>250 g/day)":
        view_df = view_df[
            view_df["Overall_ADG_g_day"].notna()
            & (view_df["Overall_ADG_g_day"] > HIGH_ADG_THRESHOLD_G)
        ]
    elif selected_filter == f"Target Reached (>={int(TARGET_WEIGHT_KG)}kg)":
        view_df = view_df[
            view_df["Current_Weight_Kg"].notna()
            & (view_df["Current_Weight_Kg"] >= TARGET_WEIGHT_KG)
        ]
    elif selected_filter == f"In Progress (<{int(TARGET_WEIGHT_KG)}kg)":
        view_df = view_df[
            view_df["Current_Weight_Kg"].notna()
            & (view_df["Current_Weight_Kg"] < TARGET_WEIGHT_KG)
        ]
    elif selected_filter == "Missing Weight":
        view_df = view_df[view_df["Current_Weight_Kg"].isna()]

    def _style_fleet_row(row):
        curr_w = row.get("Current_Weight_Kg")
        adg_val = row.get("Overall_ADG_g_day")
        if pd.notna(curr_w) and curr_w >= TARGET_WEIGHT_KG:
            bg = "#d4edda"
        elif pd.notna(adg_val) and adg_val < LOW_ADG_THRESHOLD_G:
            bg = "#fff3cd"
        elif pd.notna(adg_val) and adg_val > HIGH_ADG_THRESHOLD_G:
            bg = "#d1ecf1"
        else:
            bg = ""
        return [f"background-color: {bg}" if bg else "" for _ in row]

    display_df = view_df.copy()
    if is_arabic:
        display_df = display_df.rename(
            columns={
                "tag_no": "رقم الأذن",
                "Category": "الفئة",
                "Weights_Count": "عدد الوزنات",
                "Starting_Weight_Kg": "الوزن الابتدائي (كجم)",
                "Current_Weight_Kg": "الوزن الحالي (كجم)",
                "Start_Date": "تاريخ البداية",
                "Last_Date": "التاريخ الأخير",
                "Overall_Gain_Kg": "إجمالي الزيادة (كجم)",
                "Overall_ADG_g_day": "المعدل الكلي (جم/يوم)",
                "Latest_Gain_Kg": "آخر زيادة (كجم)",
                "Latest_ADG_g_day": "معدل آخر فترة (جم/يوم)",
                "ADG_Band": "تصنيف معدل النمو",
                "Daily_Feed_Cost_EGP": "تكلفة العلف اليومية (ج.م)",
                "Cost_Per_Kg_Gained_EGP": "تكلفة كجم الزيادة (ج.م)",
                "Margin_Per_Kg_Gained_EGP": "ربح كجم الزيادة (ج.م)",
                "Cost_Basis": "أساس التكلفة",
                "Target_Status": "حالة الهدف",
            }
        )

    st.dataframe(
        display_df.style.apply(_style_fleet_row, axis=1),
        width="stretch",
        hide_index=True,
    )

    st.info(
        "💡 Tip: Use 'Ctrl + P' to print this summary report for your records."
        if not is_arabic
        else "💡 نصيحة: استخدم 'Ctrl + P' لطباعة تقرير الملخص هذا لسجلاتك."
    )

# ---------------------------------------------------
# TAB 2: INDIVIDUAL TAG PERFORMANCE & WEIGHT HISTORY
# ---------------------------------------------------
with tab2:
    st.subheader(
        (
            "Individual Tag Performance & Target Projection (>="
            f" {int(TARGET_WEIGHT_KG)} kg)"
            if not is_arabic
            else (
                "تحليل الأداء الفردي وتاريخ بلوغ الهدف (>="
                f" {int(TARGET_WEIGHT_KG)} كجم)"
            )
        )
    )

    tag_options = summary_df["tag_no"].tolist()
    selected_tag = st.selectbox(
        "Select Tag #:" if not is_arabic else "اختر رقم الأذن:",
        options=tag_options,
        key="tab2_tag_selector",
    )

    tag_data = df_logs[df_logs["tag_no"] == selected_tag].reset_index(drop=True)
    valid_tag_data = tag_data[tag_data["valid_weight_kg"].notna()].reset_index(
        drop=True
    )
    actual_tag_fc = float(tag_data["feed_cost"].sum())

    if len(valid_tag_data) >= 2:
        first_row = valid_tag_data.iloc[0]
        prev_row = valid_tag_data.iloc[-2]
        last_row = valid_tag_data.iloc[-1]

        overall_gain = float(last_row["valid_weight_kg"] - first_row["valid_weight_kg"])
        overall_days = int((last_row["weigh_date"] - first_row["weigh_date"]).days)
        overall_adg_kg = (overall_gain / overall_days) if overall_days > 0 else 0.0
        overall_adg_g = overall_adg_kg * 1000.0

        latest_gain = float(last_row["valid_weight_kg"] - prev_row["valid_weight_kg"])
        latest_days = int((last_row["weigh_date"] - prev_row["weigh_date"]).days)
        latest_adg_kg = (latest_gain / latest_days) if latest_days > 0 else 0.0
        latest_adg_g = latest_adg_kg * 1000.0

        proj_rate_kg = overall_adg_kg if overall_adg_kg > 0 else latest_adg_kg
        if float(last_row["valid_weight_kg"]) >= TARGET_WEIGHT_KG:
            target_str = (
                f"✅ تم بلوغ الهدف (>={int(TARGET_WEIGHT_KG)} كجم)"
                if is_arabic
                else f"✅ Target Reached (>={int(TARGET_WEIGHT_KG)}kg)"
            )
        elif proj_rate_kg > 0:
            days_to_target = (
                TARGET_WEIGHT_KG - float(last_row["valid_weight_kg"])
            ) / proj_rate_kg
            target_date = last_row["weigh_date"] + datetime.timedelta(
                days=days_to_target
            )
            target_str = target_date.strftime("%Y-%m-%d")
        else:
            target_str = (
                "لا توجد زيادة موجبة حالياً" if is_arabic else "No positive gain yet"
            )

        tag_econ = _compute_gain_economics(
            gain_kg=overall_gain if overall_days > 0 else None,
            days=overall_days,
            actual_feed_cost=actual_tag_fc,
            cost_mode=cost_mode,
            scenario_daily_cost=scenario_daily_cost,
            sale_price_per_kg=sale_price_per_kg,
        )

        r1c1, r1c2, r1c3, r1c4, r1c5 = st.columns(5)
        r1c1.metric(
            "Overall Gain" if not is_arabic else "إجمالي الزيادة الكلية",
            f"{overall_gain:.2f} kg",
        )
        r1c2.metric(
            "Overall ADG" if not is_arabic else "المعدل الكلي للزيادة",
            f"{overall_adg_g:.0f} g/day" if overall_days > 0 else "N/A",
        )
        r1c3.metric(
            "Latest Interval Gain" if not is_arabic else "زيادة آخر فترة",
            f"{latest_gain:.2f} kg",
        )
        r1c4.metric(
            "Latest ADG" if not is_arabic else "معدل آخر فترة",
            f"{latest_adg_g:.0f} g/day" if latest_days > 0 else "N/A",
        )
        r1c5.metric(
            (
                f"Target Date ({int(TARGET_WEIGHT_KG)}kg)"
                if not is_arabic
                else f"تاريخ المستهدف ({int(TARGET_WEIGHT_KG)} كجم)"
            ),
            target_str,
        )

        r2c1, r2c2, r2c3, r2c4 = st.columns(4)
        r2c1.metric(
            "Daily Feed Cost" if not is_arabic else "تكلفة العلف اليومية",
            (
                f"{tag_econ['daily_feed_cost']:.2f} EGP/day"
                if tag_econ["daily_feed_cost"] is not None
                else "N/A"
            ),
        )
        r2c2.metric(
            "Cost per Gram Gained" if not is_arabic else "تكلفة الجرام المكتسب",
            (
                f"{tag_econ['cost_per_g']:.4f} EGP/g"
                if tag_econ["cost_per_g"] is not None
                else "N/A"
            ),
        )
        r2c3.metric(
            "Cost per Kg Gained" if not is_arabic else "تكلفة كجم الزيادة",
            (
                f"{tag_econ['cost_per_kg']:.2f} EGP/kg"
                if tag_econ["cost_per_kg"] is not None
                else "N/A"
            ),
        )
        r2c4.metric(
            (
                f"Margin / Kg (@ {sale_price_per_kg:.0f} EGP)"
                if not is_arabic
                else f"صافي الربح / كجم (@ {sale_price_per_kg:.0f} ج.م)"
            ),
            (
                f"{tag_econ['margin_per_kg']:.2f} EGP/kg"
                if tag_econ["margin_per_kg"] is not None
                else "N/A"
            ),
        )

        band_msg = _classify_adg_band(
            overall_adg_g if overall_days > 0 else None,
            is_arabic,
            has_valid_weights=overall_days > 0,
        )
        if overall_days <= 0:
            st.info(band_msg)
        elif overall_adg_g < LOW_ADG_THRESHOLD_G:
            st.warning(band_msg)
        elif overall_adg_g > HIGH_ADG_THRESHOLD_G:
            st.success(band_msg)
        else:
            st.info(band_msg)
    else:
        st.warning(
            (
                "Insufficient valid weight readings (need at least 2 non-zero"
                " weights) for this tag to calculate ADG and projection."
                if not is_arabic
                else (
                    "لا توجد قراءات وزن صالحة كافية (يلزم وزنتان أكبر من صفر على"
                    " الأقل) لهذا الكود لحساب المعدل اليومي والتوقع."
                )
            )
        )

    st.subheader("Weight History" if not is_arabic else "سجل الأوزان")
    hist_cols = [
        c
        for c in [
            "weigh_date",
            "valid_weight_kg",
            "feed_consumed_since_last_kg",
            "feed_cost",
        ]
        if c in tag_data.columns
    ]
    display_weight_df = tag_data[hist_cols].copy()
    display_weight_df["weigh_date"] = display_weight_df["weigh_date"].dt.strftime(
        "%Y-%m-%d"
    )

    if is_arabic:
        display_weight_df = display_weight_df.rename(
            columns={
                "weigh_date": "تاريخ الوزن",
                "valid_weight_kg": "الوزن (كجم)",
                "feed_consumed_since_last_kg": "الأعلاف المستهلكة منذ آخر وزن (كجم)",
                "feed_cost": "تكلفة الأعلاف (ج.م)",
            }
        )
    else:
        display_weight_df = display_weight_df.rename(
            columns={"valid_weight_kg": "weight_kg"}
        )

    st.dataframe(display_weight_df, width="stretch", hide_index=True)

# ---------------------------------------------------
# TAB 3: ACHIEVEMENT SUMMARY (MERGED FROM REPORT 8)
# ---------------------------------------------------
with tab3:
    st.subheader("Herd Achievement Status" if not is_arabic else "حالة إنجاز القطيع")

    reached_text = (
        f"✅ تم بلوغ الهدف (>={int(TARGET_WEIGHT_KG)} كجم)"
        if is_arabic
        else f"✅ Target Reached (>={int(TARGET_WEIGHT_KG)}kg)"
    )

    def _highlight_achievement_rows(row):
        status_val = row.get("الحالة") if is_arabic else row.get("Status")
        color = "#d4edda" if status_val == reached_text else ""
        return [f"background-color: {color}" if color else "" for _ in row]

    ach_display = achievement_df.copy()
    if is_arabic:
        ach_display = ach_display.rename(
            columns={
                "tag_no": "رقم الأذن",
                "Total_Weights_Recorded": "إجمالي الأوزان المسجلة",
                "Starting_Weight": "الوزن الابتدائي (كجم)",
                "Current_Weight": "الوزن الحالي (كجم)",
                "Start_Date": "تاريخ البداية",
                "Last_Date": "التاريخ الأخير",
                "Total_Gain_Kg": "إجمالي الزيادة (كجم)",
                "Status": "الحالة",
            }
        )

    st.dataframe(
        ach_display.style.apply(_highlight_achievement_rows, axis=1),
        width="stretch",
        hide_index=True,
    )

    st.info(
        "💡 Tip: Use 'Ctrl + P' to print this summary report for your records."
        if not is_arabic
        else "💡 نصيحة: استخدم 'Ctrl + P' لطباعة تقرير الملخص هذا لسجلاتك."
    )
