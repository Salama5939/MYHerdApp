from datetime import date
import os
import re
import sys
import pandas as pd
import plotly.express as px
import streamlit as st

# ===================================================
# 🖥️ PAGE CONFIGURATION & LAYOUT
# ===================================================
st.set_page_config(
    page_title="Feed Inventory Controller",
    page_icon="🌾",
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
current_user = st.session_state.get("username", "operator")

HERD_CATEGORIES = [
    "Fattening",
    "Ewes",
    "Pregnant",
    "Permanent Sire",
    "(Small) (Female)",
    "(Small) (Male)",
]

FATTENING_TIERS = ["< 30 kg", "30-45 kg", "> 45 kg"]

DEFAULT_INGREDIENTS = [
    "Soya Bean",
    "Wheat",
    "Corn",
    "Radda",
    "Hay Bean",
    "Barseem Hegazy",
    "Additions",
]


def clean_item_name(val: str) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()


def rename_ingredient_in_breakdown_str(
    breakdown_str: str, old_name: str, new_name: str
) -> str:
    if not breakdown_str or pd.isna(breakdown_str) or old_name == new_name:
        return str(breakdown_str or "")
    items = parse_breakdown(breakdown_str)
    if not items:
        return str(breakdown_str)
    updated = {}
    for k, v in items.items():
        target_k = new_name if k.strip() == old_name.strip() else k.strip()
        updated[target_k] = updated.get(target_k, 0.0) + float(v)
    return serialize_breakdown(updated)


def refresh_feed_cache_and_rerun():
    try:
        db.get_table_data.clear()
    except Exception:
        pass
    try:
        st.cache_data.clear()
    except Exception:
        pass
    st.rerun()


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


def localize_ingredient(item_name: str) -> str:
    if not is_arabic:
        return item_name
    ar_name = ar_dict.get(item_name, item_name)
    return f"{item_name} ({ar_name})" if ar_name != item_name else item_name


def classify_fattening_weight(weight_kg: float) -> str:
    if weight_kg < 30.0:
        return "< 30 kg"
    if weight_kg <= 45.0:
        return "30-45 kg"
    return "> 45 kg"


def parse_breakdown(breakdown_str: str) -> dict:
    result = {}
    if not breakdown_str or pd.isna(breakdown_str):
        return result
    for part in str(breakdown_str).split(","):
        if ":" in part:
            k, v = part.split(":", 1)
            k_clean = k.strip()
            v_clean = v.replace("%", "").strip()
            try:
                pct = float(v_clean)
                if pct > 0:
                    result[k_clean] = pct
            except ValueError:
                continue
    return result


def serialize_breakdown(pct_dict: dict) -> str:
    parts = [f"{k}:{v:.2f}%" for k, v in pct_dict.items() if float(v) > 0]
    return ", ".join(parts)


def ensure_schedule_table():
    ddl = """
    CREATE TABLE IF NOT EXISTS public.monthly_feed_schedules (
        id SERIAL PRIMARY KEY,
        effective_month TEXT NOT NULL,
        category TEXT NOT NULL,
        weight_tier TEXT NOT NULL DEFAULT 'All',
        daily_ration_kg REAL NOT NULL DEFAULT 1.5,
        calculated_mix_cost_per_kg REAL NOT NULL DEFAULT 0.0,
        recipe_breakdown TEXT NOT NULL DEFAULT '',
        is_locked BOOLEAN NOT NULL DEFAULT FALSE,
        updated_by TEXT,
        updated_at TIMESTAMP DEFAULT NOW(),
        UNIQUE (effective_month, category, weight_tier)
    );
    """
    try:
        db.execute_custom_query(ddl, is_select=False)
    except Exception:
        pass


def get_month_options() -> list:
    today = date.today()
    months = []
    for offset in range(-6, 7):
        y = today.year + ((today.month - 1 + offset) // 12)
        m = ((today.month - 1 + offset) % 12) + 1
        months.append(f"{y:04d}-{m:02d}")
    return months


def load_all_feed_data():
    ensure_schedule_table()
    df_inv = db.get_table_data("inventory")
    df_herd = db.get_table_data("herd")
    df_weights = db.get_table_data("weight_logs")
    try:
        schedules_result = db.execute_custom_query(
            (
                "SELECT * FROM public.monthly_feed_schedules ORDER BY"
                " effective_month DESC, category, weight_tier;"
            ),
            is_select=True,
        )
        df_schedules = (
            schedules_result
            if isinstance(schedules_result, pd.DataFrame)
            else pd.DataFrame()
        )
    except Exception:
        df_schedules = pd.DataFrame()
    try:
        df_legacy_recipes = db.get_table_data("feed_recipes")
    except Exception:
        df_legacy_recipes = pd.DataFrame()
    try:
        df_logs = db.execute_custom_query(
            "SELECT * FROM public.inventory_logs ORDER BY id DESC LIMIT 200;",
            is_select=True,
        )
    except Exception:
        df_logs = pd.DataFrame()
    return (
        df_inv,
        df_herd,
        df_weights,
        df_schedules,
        df_legacy_recipes,
        df_logs,
    )


def resolve_recipe_for_cohort(
    target_month: str,
    category: str,
    weight_tier: str,
    df_schedules: pd.DataFrame,
    df_legacy_recipes: pd.DataFrame,
) -> dict:
    if df_schedules is not None and not df_schedules.empty:
        exact = df_schedules[
            (df_schedules["effective_month"] == target_month)
            & (df_schedules["category"] == category)
            & (df_schedules["weight_tier"] == weight_tier)
        ]
        if not exact.empty:
            row = exact.iloc[0]
            return {
                "source": f"{target_month} ({weight_tier})",
                "daily_ration_kg": float(row["daily_ration_kg"]),
                "cost_per_kg": float(row["calculated_mix_cost_per_kg"]),
                "breakdown": parse_breakdown(row["recipe_breakdown"]),
            }

        same_month_all = df_schedules[
            (df_schedules["effective_month"] == target_month)
            & (df_schedules["category"] == category)
            & (df_schedules["weight_tier"] == "All")
        ]
        if not same_month_all.empty:
            row = same_month_all.iloc[0]
            return {
                "source": f"{target_month} (All)",
                "daily_ration_kg": float(row["daily_ration_kg"]),
                "cost_per_kg": float(row["calculated_mix_cost_per_kg"]),
                "breakdown": parse_breakdown(row["recipe_breakdown"]),
            }

        prior = df_schedules[
            (df_schedules["effective_month"] <= target_month)
            & (df_schedules["category"] == category)
            & (df_schedules["weight_tier"].isin([weight_tier, "All"]))
        ].sort_values(by="effective_month", ascending=False)
        if not prior.empty:
            row = prior.iloc[0]
            return {
                "source": (
                    f"Carryover {row['effective_month']} ({row['weight_tier']})"
                ),
                "daily_ration_kg": float(row["daily_ration_kg"]),
                "cost_per_kg": float(row["calculated_mix_cost_per_kg"]),
                "breakdown": parse_breakdown(row["recipe_breakdown"]),
            }

    legacy_key = "Fattening" if category == "Fattening" else "General Herd"
    if df_legacy_recipes is not None and not df_legacy_recipes.empty:
        leg = df_legacy_recipes[df_legacy_recipes["recipe_type"] == legacy_key]
        if not leg.empty:
            row = leg.iloc[0]
            default_daily = 1.8 if category == "Fattening" else 1.2
            return {
                "source": f"Default ({legacy_key})",
                "daily_ration_kg": default_daily,
                "cost_per_kg": float(row["calculated_mix_cost_per_kg"]),
                "breakdown": parse_breakdown(row["recipe_breakdown"]),
            }

    return {
        "source": "Unconfigured",
        "daily_ration_kg": 1.5 if category == "Fattening" else 1.0,
        "cost_per_kg": 0.0,
        "breakdown": {},
    }


def compute_active_cohort_demands(
    target_month: str,
    df_herd: pd.DataFrame,
    df_weights: pd.DataFrame,
    df_schedules: pd.DataFrame,
    df_legacy_recipes: pd.DataFrame,
    default_fat_weight_kg: float = 35.0,
):
    if df_herd is None or df_herd.empty:
        return pd.DataFrame(), pd.DataFrame()

    excluded = set(db.get_excluded_statuses())
    active_df = df_herd[~df_herd["status"].isin(excluded)].copy()
    if active_df.empty:
        return pd.DataFrame(), pd.DataFrame()

    active_df["category"] = active_df["category"].apply(normalize_category)

    latest_weights = {}
    if (
        df_weights is not None
        and not df_weights.empty
        and "tag_no" in df_weights.columns
    ):
        w_copy = df_weights.copy()
        if "weigh_date" in w_copy.columns:
            w_copy["weigh_date_dt"] = pd.to_datetime(
                arg=w_copy["weigh_date"], errors="coerce"
            )
            w_copy = w_copy.sort_values(by=["tag_no", "weigh_date_dt"])
        for _, w_row in w_copy.iterrows():
            t_key = str(w_row["tag_no"]).strip()
            weight_value = w_row.get("weight_kg")
            w_val = (
                pd.to_numeric(weight_value, errors="coerce")
                if weight_value is not None
                else float("nan")
            )
            if t_key and pd.notna(w_val) and float(w_val) > 0:
                latest_weights[t_key] = float(w_val)

    cohort_rows = []
    for _, a_row in active_df.iterrows():
        tag_id = str(a_row.get("tag_no", "")).strip()
        cat_name = a_row["category"]
        if cat_name == "Fattening":
            w_kg = latest_weights.get(tag_id, default_fat_weight_kg)
            tier = classify_fattening_weight(w_kg)
        else:
            w_kg = latest_weights.get(tag_id, None)
            tier = "All"

        cohort_rows.append(
            {
                "tag_no": tag_id,
                "category": cat_name,
                "weight_tier": tier,
                "latest_weight_kg": w_kg,
            }
        )

    animals_mapped_df = pd.DataFrame(cohort_rows)
    grouped = animals_mapped_df.groupby(
        ["category", "weight_tier"], as_index=False
    ).agg(headcount=("tag_no", "count"), avg_weight_kg=("latest_weight_kg", "mean"))

    summary_records = []
    ingredient_totals = {}

    for _, g_row in grouped.iterrows():
        cat_name = g_row["category"]
        tier = g_row["weight_tier"]
        heads = int(g_row["headcount"])
        avg_w = g_row["avg_weight_kg"]

        recipe = resolve_recipe_for_cohort(
            target_month, cat_name, tier, df_schedules, df_legacy_recipes
        )
        daily_per_head = recipe["daily_ration_kg"]
        total_daily_kg = round(heads * daily_per_head, 2)
        est_daily_cost = round(total_daily_kg * recipe["cost_per_kg"], 2)

        summary_records.append(
            {
                "Category": cat_name,
                "Weight Tier": tier,
                "Active Headcount": heads,
                "Avg Weight (kg)": round(float(avg_w), 1) if pd.notna(avg_w) else None,
                "Daily Ration / Head (kg)": daily_per_head,
                "Total Daily Feed (kg)": total_daily_kg,
                "Est. Daily Cost": est_daily_cost,
                "Active Schedule": recipe["source"],
            }
        )

        for ing_name, pct in recipe["breakdown"].items():
            ing_kg = total_daily_kg * (pct / 100.0)
            ingredient_totals[ing_name] = ingredient_totals.get(ing_name, 0.0) + ing_kg

    ing_rows = [
        {"Ingredient": k, "Daily Required (kg)": round(v, 2)}
        for k, v in sorted(ingredient_totals.items())
    ]
    return pd.DataFrame(summary_records), pd.DataFrame(ing_rows)


# ===================================================
# 🧭 HEADER & REFRESH BAR
# ===================================================
st.title(t("nav_5"))
st.caption(
    (
        "Flow-Based Warehouse Inventory, Monthly & Weight-Tier Recipes,"
        " Vouchers & Audit"
        if not is_arabic
        else "إدارة المخزون والخلطات الشهرية وشرائح التسمين والسندات والمراجعة"
    )
)

col_h1, col_h2, col_h3 = st.columns([2, 4, 2])
with col_h1:
    db.draw_home_button()
with col_h3:
    refresh_label = (
        "🔄 Refresh Feed Data" if not is_arabic else "🔄 تحديث بيانات الأعلاف"
    )
    if st.button(refresh_label, width="stretch"):
        refresh_feed_cache_and_rerun()

st.markdown("---")

# ===================================================
# 🌾 LOAD LIVE DATA
# ===================================================
(
    df_inv,
    df_herd,
    df_weights,
    df_schedules,
    df_legacy_recipes,
    df_logs,
) = load_all_feed_data()

if df_inv is None or df_inv.empty:
    df_inv = pd.DataFrame(
        columns=[
            "item_name",
            "quantity_kg",
            "reorder_level_kg",
            "cost_per_kg",
            "is_active",
        ]
    )

active_inv = (
    df_inv[pd.to_numeric(df_inv["is_active"], errors="coerce").fillna(0) == 1].copy()
    if "is_active" in df_inv.columns and not df_inv.empty
    else df_inv.copy()
)

all_inv_items_list = (
    sorted(
        df_inv["item_name"]
        .dropna()
        .astype(str)
        .map(clean_item_name)
        .loc[lambda s: s != ""]
        .unique()
        .tolist()
    )
    if not df_inv.empty and "item_name" in df_inv.columns
    else DEFAULT_INGREDIENTS
)

inv_items_list = (
    sorted(
        active_inv["item_name"]
        .dropna()
        .astype(str)
        .map(clean_item_name)
        .loc[lambda s: s != ""]
        .unique()
        .tolist()
    )
    if not active_inv.empty
    else DEFAULT_INGREDIENTS
)

inactive_items_list = [
    item for item in all_inv_items_list if item not in set(inv_items_list)
]

cost_lookup = {}
stock_lookup = {}
reorder_lookup = {}
if not df_inv.empty and "item_name" in df_inv.columns:
    for _, inv_row in df_inv.iterrows():
        i_name = clean_item_name(inv_row["item_name"])
        if not i_name:
            continue
        cost_lookup[i_name] = float(
            pd.to_numeric(inv_row.get("cost_per_kg", 0.0), errors="coerce") or 0.0
        )
        stock_lookup[i_name] = float(
            pd.to_numeric(inv_row.get("quantity_kg", 0.0), errors="coerce") or 0.0
        )
        reorder_lookup[i_name] = float(
            pd.to_numeric(inv_row.get("reorder_level_kg", 0.0), errors="coerce") or 0.0
        )

# Current Ingredient Cost Strip
if cost_lookup:
    cost_parts = [f"**{k}**: {v:,.2f}/kg" for k, v in sorted(cost_lookup.items())]
    st.markdown(
        ("Current Ingredient Costs: " if not is_arabic else "تكلفة المكونات الحالية: ")
        + " | ".join(cost_parts)
    )

# ===================================================
# 📊 TOP KPI STRIP
# ===================================================
total_stock_kg = sum(stock_lookup.get(k, 0.0) for k in inv_items_list)
total_stock_value = sum(
    stock_lookup.get(k, 0.0) * cost_lookup.get(k, 0.0) for k in inv_items_list
)
low_stock_count = 0
if not active_inv.empty and "reorder_level_kg" in active_inv.columns:
    q_s = pd.to_numeric(active_inv["quantity_kg"], errors="coerce").fillna(0.0)
    r_s = pd.to_numeric(active_inv["reorder_level_kg"], errors="coerce").fillna(0.0)
    low_stock_count = int((q_s <= r_s).sum())

k1, k2, k3, k4 = st.columns(4)
k1.metric(
    "Total Feed Stock (kg)" if not is_arabic else "إجمالي مخزون العلف (كجم)",
    f"{total_stock_kg:,.1f}",
)
k2.metric(
    "Total Inventory Value" if not is_arabic else "إجمالي قيمة المخزون",
    f"{total_stock_value:,.2f}",
)
k3.metric(
    "Active Feed Ingredients" if not is_arabic else "أصناف الأعلاف النشطة",
    len(inv_items_list),
)
k4.metric(
    "Low-Stock Alerts" if not is_arabic else "تنبيهات انخفاض المخزون",
    low_stock_count,
)

st.markdown("---")

# ===================================================
# 🗂️ ALL 6 WORKSPACE TABS
# ===================================================
t_recv, t_with, t_dash, t_cat, t_rec, t_rep = st.tabs(
    [
        "📥 Supplier Receiving" if not is_arabic else "📥 استلام الموردين",
        "📤 Category Withdrawal" if not is_arabic else "📤 صرف الفئات والوجبات",
        "📊 Stock & Forecast Dashboard" if not is_arabic else "📊 المخزون والتوقعات",
        (
            "🏷️ Catalog & Item Management"
            if not is_arabic
            else "🏷️ إدارة الأصناف والكتالوج"
        ),
        (
            "🧮 Monthly & Weight Recipes"
            if not is_arabic
            else "🧮 خلطات الشهور وأوزان التسمين"
        ),
        "🧾 Reports & Vouchers" if not is_arabic else "🧾 التقارير والسندات",
    ]
)

month_options = get_month_options()
current_month_str = date.today().strftime("%Y-%m")
default_month_idx = (
    month_options.index(current_month_str) if current_month_str in month_options else 0
)

# ---------------------------------------------------
# TAB 1: SUPPLIER RECEIVING
# ---------------------------------------------------
with t_recv:
    st.subheader(
        "Inbound Supplier Receiving & Stock-In"
        if not is_arabic
        else "استلام واردات الموردين وإضافة الرصيد"
    )
    with st.form("supplier_receiving_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            r_item = st.selectbox(
                "Feed Ingredient:" if not is_arabic else "صنف العلف:",
                options=inv_items_list,
                format_func=localize_ingredient,
            )
            r_qty = st.number_input(
                (
                    "Received Quantity (kg):"
                    if not is_arabic
                    else "الكمية المستلمة (كجم):"
                ),
                min_value=0.5,
                step=50.0,
                value=100.0,
            )
        with c2:
            r_cost = st.number_input(
                "Unit Cost / kg:" if not is_arabic else "تكلفة الكيلوجرام:",
                min_value=0.0,
                step=0.5,
                value=float(cost_lookup.get(r_item, 0.0)),
            )
            r_date = st.date_input(
                "Receiving Date:" if not is_arabic else "تاريخ الاستلام:",
                value=date.today(),
            )
        with c3:
            r_supplier = st.text_input(
                "Supplier / Delivery Note:" if not is_arabic else "المورد / رقم الإذن:",
                value="",
            )
            r_notes = st.text_input(
                "Operational Notes:" if not is_arabic else "ملاحظات التشغيل:",
                value="",
            )

        submit_recv = st.form_submit_button(
            "📥 Post Supplier Receipt" if not is_arabic else "📥 تسجيل استلام المورد",
            type="primary",
        )
        if submit_recv:
            try:
                note_joined = (
                    f"[{current_user}] Supplier: {r_supplier.strip()} |"
                    f" {r_notes.strip()}".strip(" |")
                )
                db.log_warehouse_movement(
                    item_name=r_item,
                    quantity_shift=float(r_qty),
                    unit_cost=float(r_cost),
                    received_date=r_date.isoformat(),
                    comments=note_joined,
                )
                refresh_feed_cache_and_rerun()
            except Exception as e:
                st.error(f"Database Error: {e}")

# ---------------------------------------------------
# TAB 2: CATEGORY WITHDRAWAL (AUTO RATION + MANUAL)
# ---------------------------------------------------
with t_with:
    st.subheader(
        "Category Withdrawal & Daily Ration Deduction"
        if not is_arabic
        else "صرف الفئات وحساب الوجبة اليومية"
    )
    wc1, wc2, wc3 = st.columns(3)
    with wc1:
        w_date = st.date_input(
            "Withdrawal Date:" if not is_arabic else "تاريخ الصرف:",
            value=date.today(),
        )
    with wc2:
        w_month = st.selectbox(
            "Schedule Month:" if not is_arabic else "شهر الجدول:",
            options=month_options,
            index=default_month_idx,
        )
    with wc3:
        w_mode = st.selectbox(
            "Withdrawal Mode:" if not is_arabic else "طريقة الصرف:",
            options=["Auto Daily Herd Ration", "Manual Ingredient Withdrawal"],
            format_func=lambda x: (
                (
                    "صرف تلقائي حسب القطيع وجدول الشهر"
                    if x == "Auto Daily Herd Ration"
                    else "صرف يدوي لصنف محدد"
                )
                if is_arabic
                else x
            ),
        )

    if w_mode == "Auto Daily Herd Ration":
        w_days = st.selectbox(
            "Feeding Days:" if not is_arabic else "عدد الأيام:",
            options=[1, 2, 3, 5, 7],
            index=0,
        )
        selected_month = w_month or current_month_str
        cohort_df, ing_demand_df = compute_active_cohort_demands(
            selected_month, df_herd, df_weights, df_schedules, df_legacy_recipes
        )
        if cohort_df.empty:
            st.warning(
                "No active animals found in herd registry."
                if not is_arabic
                else "لا توجد حيوانات نشطة في سجل القطيع."
            )
        else:
            disp_c = cohort_df.copy()
            if is_arabic:
                disp_c["Category"] = disp_c["Category"].apply(localize_category)
            st.dataframe(disp_c, width="stretch", hide_index=True)

            if ing_demand_df.empty:
                st.info(
                    (
                        "Set ingredient mix percentages in 'Monthly & Weight Recipes'"
                        " tab first."
                        if not is_arabic
                        else (
                            "يرجى تحديد نسب الخلطة في تبويب 'خلطات الشهور وأوزان"
                            " التسمين' أولاً."
                        )
                    )
                )
            else:
                calc_df = ing_demand_df.copy()
                calc_df["Days"] = int(w_days)
                calc_df["Total Issue (kg)"] = (
                    calc_df["Daily Required (kg)"] * int(w_days)
                ).round(2)
                calc_df["Current Stock (kg)"] = calc_df["Ingredient"].map(
                    lambda x: round(stock_lookup.get(x, 0.0), 2)
                )
                st.dataframe(calc_df, width="stretch", hide_index=True)

                w_note = st.text_input(
                    "Withdrawal Note:" if not is_arabic else "ملاحظة الصرف:",
                    value=f"Daily ration ({w_month}, {w_days}d)",
                )
                if st.button(
                    (
                        "📤 Post Auto Ration Withdrawal"
                        if not is_arabic
                        else "📤 تأكيد صرف الوجبة التلقائية"
                    ),
                    type="primary",
                ):
                    try:
                        for _, row in calc_df.iterrows():
                            item_n = str(row["Ingredient"])
                            qty_out = float(row["Total Issue (kg)"])
                            if qty_out > 0:
                                db.log_warehouse_movement(
                                    item_name=item_n,
                                    quantity_shift=-qty_out,
                                    unit_cost=cost_lookup.get(item_n, 0.0),
                                    received_date=w_date.isoformat(),
                                    comments=f"[{current_user}] {w_note.strip()}",
                                )
                        refresh_feed_cache_and_rerun()
                    except Exception as e:
                        st.error(f"Database Error: {e}")
    else:
        with st.form("manual_withdrawal_form", clear_on_submit=True):
            mc1, mc2, mc3 = st.columns(3)
            with mc1:
                m_item = st.selectbox(
                    "Ingredient:" if not is_arabic else "الصنف:",
                    options=inv_items_list,
                    format_func=localize_ingredient,
                )
            with mc2:
                m_qty = st.number_input(
                    "Quantity (kg):" if not is_arabic else "الكمية (كجم):",
                    min_value=0.5,
                    step=5.0,
                    value=10.0,
                )
            with mc3:
                m_cat = st.selectbox(
                    "Herd Category:" if not is_arabic else "فئة القطيع:",
                    options=HERD_CATEGORIES,
                    format_func=localize_category,
                )
            m_note = st.text_input("Notes:" if not is_arabic else "ملاحظات:", value="")
            if st.form_submit_button("📤 Post Manual Withdrawal", type="primary"):
                try:
                    db.log_warehouse_movement(
                        item_name=m_item,
                        quantity_shift=-float(m_qty),
                        unit_cost=cost_lookup.get(m_item, 0.0),
                        received_date=w_date.isoformat(),
                        comments=f"[{current_user}] Cat: {m_cat} | {m_note.strip()}",
                    )
                    refresh_feed_cache_and_rerun()
                except Exception as e:
                    st.error(f"Database Error: {e}")

# ---------------------------------------------------
# TAB 3: STOCK & FORECAST DASHBOARD
# ---------------------------------------------------
with t_dash:
    st.subheader(
        "Stock Levels & 21-Day Consumption Forecast"
        if not is_arabic
        else "أرصدة المخزون وتوقعات الاستهلاك لمدة 21 يوماً"
    )
    f_month = st.selectbox(
        "Forecast Schedule Month:" if not is_arabic else "شهر التوقعات:",
        options=month_options,
        index=default_month_idx,
        key="dash_forecast_month",
    )
    f_month = f_month or current_month_str
    _, f_ing_df = compute_active_cohort_demands(
        f_month, df_herd, df_weights, df_schedules, df_legacy_recipes
    )

    if not active_inv.empty:
        disp_inv = active_inv.copy()
        if is_arabic and "item_name" in disp_inv.columns:
            disp_inv["item_name"] = (
                disp_inv["item_name"].astype(str).apply(localize_ingredient)
            )
        st.dataframe(disp_inv, width="stretch", hide_index=True)

    if not f_ing_df.empty:
        proj_df = f_ing_df.copy()
        proj_df["21-Day Forecast (kg)"] = (proj_df["Daily Required (kg)"] * 21.0).round(
            2
        )
        proj_df["Current Stock (kg)"] = proj_df["Ingredient"].map(
            lambda x: round(stock_lookup.get(x, 0.0), 2)
        )
        proj_df["Reorder Level (kg)"] = proj_df["Ingredient"].map(
            lambda x: round(reorder_lookup.get(x, 0.0), 2)
        )
        proj_df["Projected Balance After 21d (kg)"] = (
            proj_df["Current Stock (kg)"] - proj_df["21-Day Forecast (kg)"]
        ).round(2)
        proj_df["Required Purchase (kg)"] = (
            (proj_df["21-Day Forecast (kg)"] - proj_df["Current Stock (kg)"])
            .clip(lower=0.0)
            .round(2)
        )
        st.dataframe(proj_df, width="stretch", hide_index=True)

        fig_f = px.bar(
            proj_df,
            x="Ingredient",
            y=["Current Stock (kg)", "21-Day Forecast (kg)"],
            barmode="group",
            text_auto=True,
            title=(
                "Current Stock vs. 21-Day Forecast"
                if not is_arabic
                else "المخزون الحالي مقابل توقعات 21 يوماً"
            ),
        )
        st.plotly_chart(fig_f, width="stretch")

# ---------------------------------------------------
# TAB 4: WAREHOUSE CATALOG & ITEM MANAGEMENT (4 SUB-TABS)
# ---------------------------------------------------
with t_cat:
    st.subheader(
        "Warehouse Catalog & Item Management"
        if not is_arabic
        else "إدارة كتالوج المخزن والأصناف"
    )
    st.caption(
        (
            f"Active items synced to recipes: **{len(inv_items_list)}** | Total"
            f" catalog items: **{len(all_inv_items_list)}**"
            if not is_arabic
            else (
                "الأصناف النشطة المتزامنة مع الخلطات:"
                f" **{len(inv_items_list)}** | إجمالي أصناف الكتالوج:"
                f" **{len(all_inv_items_list)}**"
            )
        )
    )

    sub_reg, sub_mod, sub_stat, sub_del = st.tabs(
        [
            "➕ Register" if not is_arabic else "➕ تسجيل صنف",
            "✏️ Modify" if not is_arabic else "✏️ تعديل بيانات الصنف",
            "⏸️ Status" if not is_arabic else "⏸️ حالة الصنف (نشط/متوقف)",
            "🗑️ Delete" if not is_arabic else "🗑️ حذف صنف",
        ]
    )

    # Sub-tab 1: Register New Feed Ingredient
    with sub_reg:
        with st.form("catalog_register_form", clear_on_submit=True):
            rc_c1, rc_c2, rc_c3 = st.columns(3)
            with rc_c1:
                reg_name = clean_item_name(
                    st.text_input("Ingredient Name:" if not is_arabic else "اسم الصنف:")
                )
            with rc_c2:
                reg_cost = st.number_input(
                    "Unit Cost / kg:" if not is_arabic else "تكلفة الكيلو:",
                    min_value=0.0,
                    step=0.5,
                    value=15.0,
                )
            with rc_c3:
                reg_reorder = st.number_input(
                    (
                        "Reorder Level (kg):"
                        if not is_arabic
                        else "حد إعادة الطلب (كجم):"
                    ),
                    min_value=0.0,
                    step=50.0,
                    value=200.0,
                )

            if st.form_submit_button(
                "Register" if not is_arabic else "تسجيل", type="primary"
            ):
                existing_folded = {n.casefold() for n in all_inv_items_list}
                if not reg_name:
                    st.error(
                        "Please enter an ingredient name."
                        if not is_arabic
                        else "يرجى إدخال اسم الصنف."
                    )
                elif reg_name.casefold() in existing_folded:
                    st.warning(
                        (
                            f"'{reg_name}' already exists in the catalog. Use the 'Modify'"
                            " sub-tab to update its cost or reorder level."
                            if not is_arabic
                            else (
                                f"الصنف '{reg_name}' موجود بالفعل. استخدم تبويب 'تعديل"
                                " بيانات الصنف' لتحديث السعر أو حد الطلب."
                            )
                        )
                    )
                else:
                    try:
                        db.adjust_inventory_stock_advanced(
                            reg_name, 0.0, float(reg_cost)
                        )
                        db.execute_custom_query(
                            (
                                "UPDATE public.inventory SET reorder_level_kg = %s,"
                                " is_active = 1 WHERE item_name = %s;"
                            ),
                            (float(reg_reorder), reg_name),
                            is_select=False,
                        )
                        refresh_feed_cache_and_rerun()
                    except Exception as e:
                        st.error(f"Database Error: {e}")

    # Sub-tab 2: Modify Existing Ingredient Parameters
    with sub_mod:
        if not all_inv_items_list:
            st.info("No catalog items available to modify.")
        else:
            mod_target = st.selectbox(
                (
                    "Select Ingredient to Modify:"
                    if not is_arabic
                    else "اختر الصنف للتعديل:"
                ),
                options=all_inv_items_list,
                format_func=localize_ingredient,
                key="mod_item_select",
            )
            with st.form("catalog_modify_form"):
                mc_c1, mc_c2, mc_c3 = st.columns(3)
                with mc_c1:
                    mod_new_name = clean_item_name(
                        st.text_input(
                            "Ingredient Name:" if not is_arabic else "اسم الصنف:",
                            value=mod_target,
                        )
                    )
                with mc_c2:
                    mod_cost = st.number_input(
                        "Unit Cost / kg:" if not is_arabic else "تكلفة الكيلو:",
                        min_value=0.0,
                        step=0.5,
                        value=float(cost_lookup.get(mod_target, 0.0)),
                    )
                with mc_c3:
                    mod_reorder = st.number_input(
                        (
                            "Reorder Level (kg):"
                            if not is_arabic
                            else "حد إعادة الطلب (كجم):"
                        ),
                        min_value=0.0,
                        step=50.0,
                        value=float(reorder_lookup.get(mod_target, 200.0)),
                    )

                if st.form_submit_button(
                    "💾 Save Modification" if not is_arabic else "💾 حفظ التعديل",
                    type="primary",
                ):
                    if not mod_new_name:
                        st.error("Ingredient name cannot be empty.")
                    else:
                        try:
                            db.execute_custom_query(
                                """
                                UPDATE public.inventory
                                SET item_name = %s, cost_per_kg = %s, reorder_level_kg = %s
                                WHERE item_name = %s;
                                """,
                                (
                                    mod_new_name,
                                    float(mod_cost),
                                    float(mod_reorder),
                                    mod_target,
                                ),
                                is_select=False,
                            )
                            if mod_new_name != mod_target:
                                db.execute_custom_query(
                                    (
                                        "UPDATE public.inventory_logs SET item_name = %s WHERE"
                                        " item_name = %s;"
                                    ),
                                    (mod_new_name, mod_target),
                                    is_select=False,
                                )
                                if df_schedules is not None and not df_schedules.empty:
                                    for _, s_row in df_schedules.iterrows():
                                        old_b = str(
                                            s_row.get("recipe_breakdown", "") or ""
                                        )
                                        if mod_target in old_b:
                                            new_b = rename_ingredient_in_breakdown_str(
                                                old_b, mod_target, mod_new_name
                                            )
                                            db.execute_custom_query(
                                                """
                                                    UPDATE public.monthly_feed_schedules
                                                    SET recipe_breakdown = %s, updated_at = NOW()
                                                    WHERE id = %s;
                                                    """,
                                                (new_b, int(s_row["id"])),
                                                is_select=False,
                                            )
                                if (
                                    df_legacy_recipes is not None
                                    and not df_legacy_recipes.empty
                                ):
                                    for _, l_row in df_legacy_recipes.iterrows():
                                        old_lb = str(
                                            l_row.get("recipe_breakdown", "") or ""
                                        )
                                        if mod_target in old_lb:
                                            new_lb = rename_ingredient_in_breakdown_str(
                                                old_lb, mod_target, mod_new_name
                                            )
                                            db.execute_custom_query(
                                                """
                                                    UPDATE public.feed_recipes
                                                    SET recipe_breakdown = %s
                                                    WHERE id = %s;
                                                    """,
                                                (new_lb, int(l_row["id"])),
                                                is_select=False,
                                            )
                            refresh_feed_cache_and_rerun()
                        except Exception as e:
                            st.error(f"Database Error: {e}")

    # Sub-tab 3: Activate / Deactivate Item Status
    with sub_stat:
        if not all_inv_items_list:
            st.info("No catalog items available.")
        else:
            stat_target = st.selectbox(
                "Select Ingredient:" if not is_arabic else "اختر الصنف:",
                options=all_inv_items_list,
                format_func=localize_ingredient,
                key="stat_item_select",
            )
            current_active_val = 1
            if (
                not df_inv.empty
                and "item_name" in df_inv.columns
                and "is_active" in df_inv.columns
            ):
                matched_rows = df_inv[
                    df_inv["item_name"].astype(str).map(clean_item_name) == stat_target
                ]
                if not matched_rows.empty:
                    current_active_val = int(
                        pd.to_numeric(
                            matched_rows.iloc[0]["is_active"], errors="coerce"
                        )
                        or 0
                    )

            st.info(
                (
                    "Current Tab 5 Recipe Status: **Active (Included in Recipe"
                    " Builder)**"
                    if current_active_val == 1
                    else (
                        "Current Tab 5 Recipe Status: **Inactive (Hidden from Recipe"
                        " Builder)**"
                    )
                )
                if not is_arabic
                else (
                    "حالة الصنف في تبويب الخلطات 5: **نشط (يظهر في بناء الخلطات)**"
                    if current_active_val == 1
                    else "حالة الصنف في تبويب الخلطات 5: **متوقف (مخفي عن الخلطات)**"
                )
            )

            new_status_choice = st.selectbox(
                "Catalog Status:" if not is_arabic else "حالة الصنف:",
                options=[1, 0],
                index=0 if current_active_val == 1 else 1,
                format_func=lambda v: (
                    ("Active (1)" if v == 1 else "Inactive / Suspended (0)")
                    if not is_arabic
                    else ("نشط (1)" if v == 1 else "متوقف (0)")
                ),
            )
            if st.button(
                "🔄 Update Item Status" if not is_arabic else "🔄 تحديث حالة الصنف",
                type="primary",
            ):
                try:
                    db.execute_custom_query(
                        "UPDATE public.inventory SET is_active = %s WHERE item_name = %s;",
                        (int(new_status_choice), stat_target),
                        is_select=False,
                    )
                    refresh_feed_cache_and_rerun()
                except Exception as e:
                    st.error(f"Database Error: {e}")

    # Sub-tab 4: Delete Catalog Item
    with sub_del:
        if not all_inv_items_list:
            st.info("No catalog items available to delete.")
        else:
            del_target = st.selectbox(
                (
                    "Select Ingredient to Delete:"
                    if not is_arabic
                    else "اختر الصنف للحذف:"
                ),
                options=all_inv_items_list,
                format_func=localize_ingredient,
                key="del_item_select",
            )
            confirm_del = st.checkbox(
                (
                    (
                        f"Confirm permanent deletion of '{del_target}' from inventory"
                        " catalog."
                    )
                    if not is_arabic
                    else (f"أؤكد الحذف النهائي للصنف '{del_target}' من كتالوج المخزون.")
                ),
                key="confirm_del_catalog",
            )
            if st.button(
                "🗑️ Delete Item" if not is_arabic else "🗑️ حذف الصنف",
                disabled=not confirm_del,
            ):
                try:
                    db.execute_custom_query(
                        "DELETE FROM public.inventory WHERE item_name = %s;",
                        (del_target,),
                        is_select=False,
                    )
                    refresh_feed_cache_and_rerun()
                except Exception as e:
                    st.error(f"Database Error: {e}")

    st.markdown("---")
    st.subheader(
        "Full Warehouse Catalog Table" if not is_arabic else "جدول أصناف المخزون الكامل"
    )
    if not df_inv.empty:
        disp_cat_df = df_inv.copy()
        if "is_active" in disp_cat_df.columns:
            disp_cat_df["Recipe Sync Status"] = (
                pd.to_numeric(disp_cat_df["is_active"], errors="coerce")
                .fillna(0)
                .apply(
                    lambda v: (
                        (
                            "Active in Tab 5"
                            if int(v) == 1
                            else "Inactive (Not in Tab 5)"
                        )
                        if not is_arabic
                        else (
                            "نشط في تبويب 5"
                            if int(v) == 1
                            else "متوقف (غير ظاهر في تبويب 5)"
                        )
                    )
                )
            )
        if is_arabic and "item_name" in disp_cat_df.columns:
            disp_cat_df["item_name"] = (
                disp_cat_df["item_name"].astype(str).apply(localize_ingredient)
            )
        st.dataframe(disp_cat_df, width="stretch", hide_index=True)

# ---------------------------------------------------
# TAB 5: MONTHLY & WEIGHT-TIER RECIPES
# ---------------------------------------------------
with t_rec:
    st.subheader(
        "Monthly Feed Schedule & Fattening Weight-Tier Builder"
        if not is_arabic
        else "إعداد خلطات التغذية الشهرية وشرائح أوزان التسمين"
    )

    active_badges = ", ".join([f"`{localize_ingredient(i)}`" for i in inv_items_list])
    inactive_note = (
        f" | Inactive (excluded): {', '.join([f'`{i}`' for i in inactive_items_list])}"
        if inactive_items_list
        else ""
    )
    st.info(
        (
            f"Active Catalog Ingredients ({len(inv_items_list)}): {active_badges}"
            f"{inactive_note}. Newly added items start at **0.00%** until"
            " included in the **100.00%** recipe mix."
            if not is_arabic
            else (
                f"المكونات النشطة من الكتالوج ({len(inv_items_list)}):"
                f" {active_badges}{inactive_note}. الأصناف المضافة حديثاً تبدأ عند"
                " **0.00%** حتى تُضاف ضمن إجمالي **100.00%** للخلطة."
            )
        )
    )

    rc1, rc2, rc3 = st.columns(3)
    with rc1:
        sched_month = st.selectbox(
            "Schedule Month (YYYY-MM):" if not is_arabic else "شهر الجدول:",
            options=month_options,
            index=default_month_idx,
            key="sched_month_t5",
        )
    with rc2:
        sched_cat = st.selectbox(
            "Herd Category:" if not is_arabic else "فئة القطيع:",
            options=HERD_CATEGORIES,
            format_func=localize_category,
            key="sched_cat_t5",
        )
    with rc3:
        tier_choices = FATTENING_TIERS if sched_cat == "Fattening" else ["All"]
        sched_tier = st.selectbox(
            "Weight Bracket:" if not is_arabic else "شريحة الوزن:",
            options=tier_choices,
            key="sched_tier_t5",
        )

    existing_sched = pd.DataFrame()
    if df_schedules is not None and not df_schedules.empty:
        existing_sched = df_schedules[
            (df_schedules["effective_month"] == sched_month)
            & (df_schedules["category"] == sched_cat)
            & (df_schedules["weight_tier"] == sched_tier)
        ]

    is_month_locked = (
        bool(existing_sched.iloc[0]["is_locked"]) if not existing_sched.empty else False
    )
    prefill_daily = (
        float(existing_sched.iloc[0]["daily_ration_kg"])
        if not existing_sched.empty
        else (1.8 if sched_cat == "Fattening" else 1.2)
    )
    prefill_breakdown = (
        parse_breakdown(existing_sched.iloc[0]["recipe_breakdown"])
        if not existing_sched.empty
        else {}
    )

    if is_month_locked:
        st.warning(
            (
                f"🔒 Period {sched_month} ({sched_cat} - {sched_tier}) is LOCKED for"
                " historical reporting integrity."
                if not is_arabic
                else (
                    f"🔒 فترة {sched_month} ({localize_category(sched_cat)} -"
                    f" {sched_tier}) مقفلة."
                )
            )
        )

    with st.form("monthly_recipe_form_t5"):
        daily_kg_input = st.number_input(
            (
                "Daily Ration per Head (kg/day):"
                if not is_arabic
                else "الوجبة اليومية للرأس (كجم/يوم):"
            ),
            min_value=0.1,
            max_value=10.0,
            step=0.1,
            value=prefill_daily,
            disabled=is_month_locked,
        )
        pct_inputs = {}
        ing_cols = st.columns(4)
        for idx, ing_name in enumerate(inv_items_list):
            with ing_cols[idx % 4]:
                pct_inputs[ing_name] = st.number_input(
                    f"{localize_ingredient(ing_name)} (%)",
                    min_value=0.0,
                    max_value=100.0,
                    step=1.0,
                    value=float(prefill_breakdown.get(ing_name, 0.0)),
                    disabled=is_month_locked,
                    key=f"pct5_{sched_month}_{sched_cat}_{sched_tier}_{ing_name}",
                )

        total_pct = round(sum(pct_inputs.values()), 2)
        mix_cost_per_kg = sum(
            (pct / 100.0) * cost_lookup.get(ing_n, 0.0)
            for ing_n, pct in pct_inputs.items()
        )
        sm1, sm2, sm3 = st.columns(3)
        sm1.metric("Total Mix %", f"{total_pct:.2f}%")
        sm2.metric("Mix Cost / kg", f"{mix_cost_per_kg:,.2f}")
        sm3.metric(
            "Daily Cost / Head", f"{mix_cost_per_kg * float(daily_kg_input):,.2f}"
        )

        if st.form_submit_button(
            "💾 Save Monthly Recipe", type="primary", disabled=is_month_locked
        ):
            if abs(total_pct - 100.0) > 0.01:
                st.error(f"Percentages sum to {total_pct:.2f}%, must equal 100.00%.")
            else:
                breakdown_text = serialize_breakdown(pct_inputs)
                try:
                    db.execute_custom_query(
                        """
                        INSERT INTO public.monthly_feed_schedules (
                            effective_month, category, weight_tier,
                            daily_ration_kg, calculated_mix_cost_per_kg,
                            recipe_breakdown, is_locked, updated_by, updated_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, FALSE, %s, NOW())
                        ON CONFLICT (effective_month, category, weight_tier)
                        DO UPDATE SET
                            daily_ration_kg = EXCLUDED.daily_ration_kg,
                            calculated_mix_cost_per_kg = EXCLUDED.calculated_mix_cost_per_kg,
                            recipe_breakdown = EXCLUDED.recipe_breakdown,
                            updated_by = EXCLUDED.updated_by,
                            updated_at = NOW();
                        """,
                        (
                            sched_month,
                            sched_cat,
                            sched_tier,
                            float(daily_kg_input),
                            float(round(mix_cost_per_kg, 4)),
                            breakdown_text,
                            current_user,
                        ),
                        is_select=False,
                    )
                    legacy_target = (
                        "Fattening" if sched_cat == "Fattening" else "General Herd"
                    )
                    db.save_feed_recipe_advanced(
                        legacy_target, breakdown_text, round(mix_cost_per_kg, 4)
                    )
                    refresh_feed_cache_and_rerun()
                except Exception as e:
                    st.error(f"Database Error: {e}")

    if not existing_sched.empty:
        lock_lbl = (
            "🔓 Unlock Month Period" if is_month_locked else "🔒 Lock Month Period"
        )
        if st.button(lock_lbl):
            db.execute_custom_query(
                """
                UPDATE public.monthly_feed_schedules
                SET is_locked = %s, updated_by = %s, updated_at = NOW()
                WHERE effective_month = %s AND category = %s AND weight_tier = %s;
                """,
                (
                    not is_month_locked,
                    current_user,
                    sched_month,
                    sched_cat,
                    sched_tier,
                ),
                is_select=False,
            )
            refresh_feed_cache_and_rerun()

    if df_schedules is not None and not df_schedules.empty:
        st.dataframe(df_schedules, width="stretch", hide_index=True)

# ---------------------------------------------------
# TAB 6: REPORTS & VOUCHERS
# ---------------------------------------------------
with t_rep:
    st.subheader(
        "Printable Operation Vouchers & Movement Audit Export"
        if not is_arabic
        else "سندات التشغيل القابلة للطباعة وتصدير سجل الحركة"
    )
    sub_vouch, sub_audit = st.tabs(
        [
            "🧾 Printable Vouchers" if not is_arabic else "🧾 سندات الصرف والاستلام",
            (
                "📑 Movement Audit & Export"
                if not is_arabic
                else "📑 مراجعة الحركة والتصدير CSV"
            ),
        ]
    )

    with sub_vouch:
        if isinstance(df_logs, pd.DataFrame) and not df_logs.empty:
            voucher_choices = []
            voucher_map = {}
            for _, l_row in df_logs.iterrows():
                tx_id = l_row.get("id", "")
                tx_item = l_row.get("item_name", "")
                tx_qty = l_row.get("quantity_change", 0.0)
                tx_date = l_row.get("received_date", "")
                label_str = (
                    f"ID: {tx_id} | {tx_item} | Shift: {tx_qty}kg | Date: {tx_date}"
                )
                voucher_choices.append(label_str)
                voucher_map[label_str] = l_row

            selected_v_label = st.selectbox(
                (
                    "Select Transaction Log ID:"
                    if not is_arabic
                    else "اختر رقم حركة المخزن:"
                ),
                options=voucher_choices,
            )
            chosen_log = voucher_map[selected_v_label]
            q_shift = float(
                pd.to_numeric(chosen_log.get("quantity_change", 0.0), errors="coerce")
                or 0.0
            )
            v_direction = (
                "INBOUND SHIPMENT / RECEIVING VOUCHER"
                if q_shift >= 0
                else "OUTBOUND FEED WITHDRAWAL VOUCHER"
            )

            st.markdown(
                f"""
                <div style="border: 2px solid #2e7d32; border-radius: 6px; padding: 20px; background: #ffffff; color: #111111; margin-top: 12px;">
                    <h3 style="color: #1b5e20; text-align: center; margin-bottom: 4px;">myHerdFinance Feed Warehouse</h3>
                    <p style="text-align: center; font-weight: bold; margin-top: 0;">{v_direction}</p>
                    <hr/>
                    <p><strong>Transaction ID:</strong> #{chosen_log.get("id", "")}</p>
                    <p><strong>Date:</strong> {chosen_log.get("received_date", "")}</p>
                    <p><strong>Feed Ingredient:</strong> {chosen_log.get("item_name", "")}</p>
                    <p><strong>Quantity Movement:</strong> {q_shift:,.2f} kg</p>
                    <p><strong>Operational Notes / Details:</strong> {chosen_log.get("comments", "") or "-"}</p>
                    <br/>
                    <div style="display: flex; justify-content: space-between; margin-top: 16px;">
                        <span>Prepared By: ___________________________</span>
                        <span>Authorized Sign-off: ___________________________</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.caption(
                "Tip: Press Ctrl + P in your browser to print this voucher directly."
            )
        else:
            st.info(
                "No warehouse movement logs available for voucher generation."
                if not is_arabic
                else "لا توجد حركات مخزنية متاحة لإنشاء سند."
            )

    with sub_audit:
        if isinstance(df_logs, pd.DataFrame) and not df_logs.empty:
            st.dataframe(df_logs, width="stretch", hide_index=True)
            csv_bytes = df_logs.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                label=(
                    "⬇️ Download Warehouse Movement Audit (CSV)"
                    if not is_arabic
                    else "⬇️ تحميل سجل حركة المخزن (CSV)"
                ),
                data=csv_bytes,
                file_name=f"feed_movement_audit_{date.today().isoformat()}.csv",
                mime="text/csv",
            )
        else:
            st.info("No movement logs to export.")
