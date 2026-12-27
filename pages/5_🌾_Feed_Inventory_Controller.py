from datetime import date
import os
import sys
from typing import Dict, Optional, Tuple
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
from translations import apply_rtl_styling, init_language_state, t

# ===================================================
# 🔒 SECURITY & LANGUAGE INITIALIZATION
# ===================================================
if not st.session_state.get("authenticated", False):
    st.warning("🔒 Access Denied. Please log in on the main Home Page first.")
    st.stop()

init_language_state()
apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"
current_user = st.session_state.get("username", "operator")


def tr(en_text: str, ar_text: str) -> str:
    return ar_text if is_arabic else en_text


HERD_CATEGORIES = [
    "Fattening",
    "Ewes",
    "Pregnant",
    "Permanent Sire",
    "(Small) (Female)",
    "(Small) (Male)",
]

RECIPE_TYPES = ["Fattening", "General Herd"]
FATTENING_TIERS = ["< 30 kg", "30-45 kg", "> 45 kg", "ALL"]
DEFAULT_INGREDIENTS = [
    "Barseem Heghaz",
    "Hay Bean",
    "Barley",
    "Corn",
    "Radda",
    "Wheat",
    "Soybean",
]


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


def format_ingredient_label(item_name: str) -> str:
    translated = t(item_name)
    if is_arabic and translated != item_name:
        return f"{item_name} ({translated})"
    return translated


def get_month_options() -> list:
    today = date.today()
    months = []
    for offset in range(-6, 7):
        y = today.year + ((today.month - 1 + offset) // 12)
        m = ((today.month - 1 + offset) % 12) + 1
        months.append(f"{y:04d}-{m:02d}")
    return months


def normalize_ingredient_key(item_name: str) -> str:
    """Return a stable canonical name for feed ingredient variants."""
    key = str(item_name or "").strip().lower().replace("_", " ")
    key = " ".join(key.split())

    if key in ("soybean", "soybeans", "soya bean", "soya beans"):
        return "Soybeans"
    if key in ("barseem heghaz", "barseem hegazy", "barseem hegaz"):
        return "Barseem Hegazy"
    if key in ("hay bean", "haybean", "beans hay"):
        return "Hay Bean"
    if key == "barley":
        return "Barley"

    return str(item_name).strip()


def is_rough_ingredient(ing_nm: str, ing_group_lookup: Dict[str, str]) -> bool:
    """Keeps Soybean in Dry Food and Barseem/Hay Bean in Rough Food."""
    canon = normalize_ingredient_key(ing_nm)
    if canon == "Soybeans":
        return False
    if canon in ("Barseem Hegazy", "Hay Bean"):
        return True
    return ing_group_lookup.get(ing_nm) == "Rough Food"


def build_unit_price_map(
    items_list: list,
    ing_cost_lookup: Dict[str, float],
    cost_lookup: Dict[str, float],
) -> Dict[str, float]:
    """Builds live unit prices with Barley locked at 19.00 EGP/kg."""
    return {
        m: (
            19.000
            if normalize_ingredient_key(m) == "Barley"
            else round(float(ing_cost_lookup.get(m, cost_lookup.get(m, 0.0))), 3)
        )
        for m in items_list
    }


def load_all_feed_data():
    df_inv = db.get_table_data("inventory")
    df_ingredients = db.fetch_feed_ingredients()
    df_ration_summary = db.fetch_daily_ration_summary()
    df_inv_logs = db.get_table_data("inventory_logs")
    df_tx = db.get_table_data("financial_transactions")
    df_herd = db.get_table_data("herd")
    df_weights = db.get_table_data("weight_logs")
    try:
        plans_res = db.execute_custom_query(
            "SELECT * FROM public.monthly_ration_plans ORDER BY schedule_month DESC, category, weight_tier;",
            is_select=True,
        )
        df_plans = plans_res if isinstance(plans_res, pd.DataFrame) else pd.DataFrame()
    except Exception:
        df_plans = pd.DataFrame()
    return (
        df_inv,
        df_ingredients,
        df_plans,
        df_ration_summary,
        df_inv_logs,
        df_tx,
        df_herd,
        df_weights,
    )


# ===================================================
# 🧭 HEADER & REFRESH BAR
# ===================================================
st.title(t("nav_5"))
st.caption(t("p5_caption"))

col_h1, col_h2, col_h3 = st.columns([2, 4, 2])
with col_h1:
    db.draw_home_button()
with col_h3:
    if st.button(t("p5_refresh_btn"), width="stretch"):
        refresh_feed_cache_and_rerun()

st.markdown("---")

# ===================================================
# 🌾 LOAD LIVE DATA
# ===================================================
(
    df_inv,
    df_ingredients,
    df_plans,
    df_ration_summary,
    df_inv_logs,
    df_tx,
    df_herd,
    df_weights,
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

# Live ration-eligible headcount resolution (1 row = 1 animal, Active/Healthy, excludes unweaned <= 61d)
live_eligible_counts: Dict[str, int] = {cat: 0 for cat in HERD_CATEGORIES}
_compute_live_ration_eligible_counts = getattr(
    db, "compute_live_ration_eligible_counts", None
)
if callable(_compute_live_ration_eligible_counts):
    _computed_live_counts = _compute_live_ration_eligible_counts(df_herd)
    if isinstance(_computed_live_counts, dict):
        for category, count in _computed_live_counts.items():
            live_eligible_counts[str(category)] = int(count or 0)
else:
    _live_herd = df_herd.copy() if df_herd is not None else pd.DataFrame()
    if not _live_herd.empty and "category" in _live_herd.columns:
        if "status" in _live_herd.columns:
            _live_herd = _live_herd[
                _live_herd["status"].fillna("").astype(str).str.strip().str.lower()
                == "active/healthy"
            ].copy()
        if "birth_date" in _live_herd.columns:
            _bdt = pd.to_datetime(_live_herd["birth_date"], errors="coerce")
            _age_days = (pd.Timestamp.today().normalize() - _bdt).dt.days
            _is_small = (
                _live_herd["category"]
                .fillna("")
                .astype(str)
                .str.contains("small", case=False, na=False)
            )
            _live_herd = _live_herd[~(_is_small & (_age_days <= 61))].copy()
        _live_herd["_cat_norm"] = _live_herd["category"].apply(db.normalize_category)
        _vc = _live_herd["_cat_norm"].value_counts()
        for category in HERD_CATEGORIES:
            live_eligible_counts[category] = int(_vc.get(category, 0))

ing_cost_lookup: Dict[str, float] = {}
ing_group_lookup: Dict[str, str] = {}
ing_id_lookup: Dict[str, int] = {}

if df_ingredients is not None and not df_ingredients.empty:
    for _, ir in df_ingredients.iterrows():
        iname = db.clean_item_name(ir.get("ingredient_name", ""))
        if iname:
            ing_cost_lookup[iname] = float(
                pd.to_numeric(ir.get("unit_cost_egp", 0.0), errors="coerce") or 0.0
            )
            ing_group_lookup[iname] = str(ir.get("feeding_group", "") or "").strip()
            raw_id = ir.get("ingredient_id")
            if raw_id is not None:
                try:
                    ing_id_lookup[iname] = int(float(str(raw_id)))
                except (TypeError, ValueError):
                    pass

stock_lookup: Dict[str, float] = {}
cost_lookup = dict(ing_cost_lookup)
if not df_inv.empty and "item_name" in df_inv.columns:
    for _, inv_row in df_inv.iterrows():
        i_name = db.clean_item_name(inv_row["item_name"])
        if not i_name:
            continue
        stock_lookup[i_name] = float(
            pd.to_numeric(inv_row.get("quantity_kg", 0.0), errors="coerce") or 0.0
        )
        if i_name not in cost_lookup:
            cost_lookup[i_name] = float(
                pd.to_numeric(inv_row.get("cost_per_kg", 0.0), errors="coerce") or 0.0
            )

inv_items_list = (
    sorted(ing_cost_lookup.keys())
    if ing_cost_lookup
    else sorted(stock_lookup.keys()) or DEFAULT_INGREDIENTS
)

rough_master = [m for m in inv_items_list if is_rough_ingredient(m, ing_group_lookup)]
dry_master = [m for m in inv_items_list if m not in rough_master]
unit_price_map = build_unit_price_map(inv_items_list, ing_cost_lookup, cost_lookup)

if ing_cost_lookup:
    st.markdown(
        f"**{t('p5_master_ingredients_hdr')}** "
        + " | ".join(
            f"**{format_ingredient_label(k)}** [{t(ing_group_lookup.get(k, ''))}]: {v:,.3f}{t('p5_per_kg')}"
            for k, v in sorted(ing_cost_lookup.items())
        )
    )

# ===================================================
# 🗂️ WORKSPACE TABS
# ===================================================
t_recv, t_rec, t_with, t_view, t_adv, t_proto = st.tabs(
    [
        tr("📥 Supplier Receiving", "📥 استلام الموردين"),
        t("p5_tab_plans"),
        t("p5_tab_withdrawals"),
        t("p5_tab_summary"),
        tr("💡 Ration Advisor & Price Sync", "💡 مستشار العلائق ومزامنة الأسعار"),
        tr(
            "🧪 Ration Prototype (30d + 3d Buffer)",
            "🧪 نموذج العليقة التجريبي (30 يوم + 3 أيام احتياطي)",
        ),
    ]
)

month_options = get_month_options()
default_month_idx = (
    month_options.index("2026-12")
    if "2026-12" in month_options
    else (
        month_options.index(date.today().strftime("%Y-%m"))
        if date.today().strftime("%Y-%m") in month_options
        else 0
    )
)

# ===================================================
# TAB 0: SUPPLIER RECEIVING (STOCK-IN)
# ===================================================
with t_recv:
    st.subheader(
        tr(
            "Inbound Supplier Receiving & Stock-In",
            "استلام واردات الموردين وإضافة الرصيد",
        )
    )
    st.caption(
        tr(
            "Records received feed quantities and unit prices directly into warehouse inventory (increases stock immediately).",
            "تسجيل الكميات المستلمة وأسعار الوحدة مباشرة في مخزون الأعلاف (يزيد الرصيد فوراً).",
        )
    )

    with st.form("p5_supplier_receiving_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            r_item = st.selectbox(
                tr("Feed Ingredient:", "صنف العلف:"),
                options=inv_items_list,
                format_func=format_ingredient_label,
                key="p5_recv_item",
            )
            r_qty = st.number_input(
                tr("Received Quantity (kg):", "الكمية المستلمة (كجم):"),
                min_value=0.5,
                step=50.0,
                value=100.0,
                key="p5_recv_qty",
            )
        with c2:
            default_cost_val = float(
                unit_price_map.get(r_item, cost_lookup.get(r_item, 0.0))
            )
            r_cost = st.number_input(
                tr("Unit Cost / kg (EGP):", "تكلفة الكيلوجرام (ج.م):"),
                min_value=0.0,
                step=0.25,
                value=default_cost_val,
                key="p5_recv_cost",
            )
            r_date = st.date_input(
                tr("Receiving Date:", "تاريخ الاستلام:"),
                value=date.today(),
                key="p5_recv_date",
            )
        with c3:
            r_supplier = st.text_input(
                tr("Supplier / Delivery Note:", "المورد / رقم الإذن:"),
                value="",
                key="p5_recv_supplier",
            )
            r_notes = st.text_input(
                tr("Operational Notes:", "ملاحظات التشغيل:"),
                value="",
                key="p5_recv_notes",
            )

        update_master_cost = st.checkbox(
            tr(
                "Also update master unit cost for this ingredient (unchecked by default)",
                "تحديث سعر المكون الأساسي أيضاً بهذا السعر (غير محدد افتراضياً)",
            ),
            value=False,
            key="p5_recv_update_cost",
        )

        st.caption(
            tr(
                f"Current stock of {r_item}: {stock_lookup.get(r_item, 0.0):,.2f} kg | Est. Receipt Value: {r_qty * r_cost:,.2f} EGP",
                f"الرصيد الحالي لـ {format_ingredient_label(r_item)}: {stock_lookup.get(r_item, 0.0):,.2f} كجم | قيمة الاستلام التقديرية: {r_qty * r_cost:,.2f} ج.م",
            )
        )

        submit_recv = st.form_submit_button(
            tr("📥 Post Supplier Receipt", "📥 تسجيل استلام المورد"),
            type="primary",
        )

        if submit_recv:
            try:
                note_joined = (
                    f"[{current_user}] Supplier: {r_supplier.strip()} | {r_notes.strip()}"
                ).strip(" |")
                db.log_warehouse_movement(
                    item_name=r_item,
                    quantity_shift=float(r_qty),
                    unit_cost=float(r_cost),
                    received_date=r_date.isoformat(),
                    comments=note_joined,
                )
                if update_master_cost and float(r_cost) > 0:
                    new_cost = round(float(r_cost), 3)
                    if r_item in ing_id_lookup:
                        db.execute_custom_query(
                            "UPDATE public.feed_ingredients SET unit_cost_egp = %s WHERE ingredient_id = %s;",
                            (new_cost, ing_id_lookup[r_item]),
                            is_select=False,
                        )
                    db.execute_custom_query(
                        "UPDATE public.inventory SET cost_per_kg = %s WHERE TRIM(item_name) = %s;",
                        (new_cost, r_item),
                        is_select=False,
                    )
                st.success(
                    tr(
                        f"Recorded inbound receipt of {r_qty:,.2f} kg for {r_item} ({r_qty * r_cost:,.2f} EGP).",
                        f"تم تسجيل استلام {r_qty:,.2f} كجم من {format_ingredient_label(r_item)} بقيمة ({r_qty * r_cost:,.2f} ج.م).",
                    )
                )
                refresh_feed_cache_and_rerun()
            except Exception as e:
                st.error(f"Database Error: {e}")

    # Recent Inbound Receipts Audit Table
    st.markdown("---")
    st.subheader(tr("Recent Inbound Receipts", "أحدث إيصالات الاستلام"))
    if isinstance(df_inv_logs, pd.DataFrame) and not df_inv_logs.empty:
        inbound_logs = df_inv_logs.copy()
        if "quantity_change" in inbound_logs.columns:
            inbound_logs["quantity_change"] = pd.to_numeric(
                inbound_logs["quantity_change"], errors="coerce"
            ).fillna(0.0)
            inbound_logs = inbound_logs[inbound_logs["quantity_change"] > 0]
        if "id" in inbound_logs.columns:
            inbound_logs = inbound_logs.sort_values("id", ascending=False)
        if not inbound_logs.empty:
            st.dataframe(inbound_logs.head(25), width="stretch", hide_index=True)
        else:
            st.info(tr("No inbound receipts found yet.", "لا توجد إيصالات استلام بعد."))
    else:
        st.info(tr("No warehouse movement logs available.", "لا توجد حركات مخزنية متاحة."))

# ===================================================
# TAB 1: MONTHLY RATION PLANS (STANDARDIZED STEP 1 LAYOUT)
# ===================================================
with t_rec:
    st.subheader(t("p5_plan_form_hdr"))
    rc1, rc2, rc3, rc4 = st.columns(4)
    with rc1:
        sched_month_value = st.selectbox(
            t("p5_sched_month"),
            options=month_options,
            index=default_month_idx,
            key="p5_t1_sched_month",
        )
        sched_month: str = (
            str(sched_month_value)
            if sched_month_value is not None
            else date.today().strftime("%Y-%m")
        )
    with rc2:
        recipe_type = st.selectbox(
            t("p5_recipe_type"),
            options=RECIPE_TYPES,
            format_func=t,
            key="p5_t1_recipe_type",
        )
    with rc3:
        category_val = st.selectbox(
            t("p5_category"),
            options=HERD_CATEGORIES,
            format_func=t,
            index=0 if recipe_type == "Fattening" else 1,
            key="p5_t1_category",
        )
    with rc4:
        weight_tier_val = st.selectbox(
            t("p5_weight_tier"),
            options=FATTENING_TIERS,
            format_func=t,
            index=(
                3
                if category_val == "Fattening"
                else (1 if recipe_type == "Fattening" else 3)
            ),
            key="p5_t1_weight_tier",
        )

    # Auto-load saved plan for selected cohort
    t1_cohort_key = f"{sched_month}_{category_val}_{weight_tier_val}"
    t1_saved_plan: Optional[dict] = None
    t1_saved_items_map: Dict[str, Tuple[str, float]] = {}

    if df_plans is not None and not df_plans.empty:
        matched_t1 = df_plans[
            (df_plans["schedule_month"].astype(str) == str(sched_month))
            & (
                df_plans["category"].apply(db.normalize_category)
                == db.normalize_category(category_val)
            )
            & (df_plans["weight_tier"].astype(str) == str(weight_tier_val))
        ]
        if not matched_t1.empty:
            t1_saved_plan = matched_t1.iloc[0].to_dict()
            t1_items_df = db.fetch_ration_plan_items(int(t1_saved_plan["plan_id"]))
            if t1_items_df is not None and not t1_items_df.empty:
                for _, it_r in t1_items_df.iterrows():
                    it_name = db.clean_item_name(it_r.get("ingredient_name", ""))
                    it_mode = str(it_r.get("allocation_mode") or "KG_PER_HEAD").strip()
                    it_val = float(
                        pd.to_numeric(it_r.get("allocation_val", 0.0), errors="coerce")
                        or 0.0
                    )
                    if it_name:
                        t1_saved_items_map[it_name] = (it_mode, it_val)

    if t1_saved_plan is not None:
        st.info(
            tr(
                f"Loaded saved plan #{int(t1_saved_plan['plan_id'])} ({len(t1_saved_items_map)} ingredient allocations) for {sched_month} | {category_val} | {weight_tier_val}.",
                f"تم تحميل الخطة المحفوظة رقم #{int(t1_saved_plan['plan_id'])} ({len(t1_saved_items_map)} مكونات) لشهر {sched_month} | {t(category_val)} | {t(weight_tier_val)}.",
            )
        )

    def_rough_val = (
        float(t1_saved_plan.get("rough_food_kg_head", 0.0) or 0.0)
        if t1_saved_plan is not None
        else 1.200
    )
    def_dry_val = (
        float(t1_saved_plan.get("dry_food_kg_head", 0.0) or 0.0)
        if t1_saved_plan is not None
        else 0.500
    )
    def_notes_val = (
        str(t1_saved_plan.get("notes") or "") if t1_saved_plan is not None else ""
    )

    t1_saved_rough_kg = {}
    for r_name in rough_master:
        if r_name in t1_saved_items_map:
            s_mode, s_val = t1_saved_items_map[r_name]
            t1_saved_rough_kg[r_name] = round(
                (
                    def_rough_val * (s_val / 100.0)
                    if s_mode == "PCT_OF_ROUGH"
                    else float(s_val)
                ),
                4,
            )
        else:
            t1_saved_rough_kg[r_name] = 0.0

    t1_saved_dry_kg = {
        d_name: (
            round(float(t1_saved_items_map[d_name][1]), 4)
            if d_name in t1_saved_items_map
            else 0.0
        )
        for d_name in dry_master
    }
    t1_dry_denom = def_dry_val if def_dry_val > 0 else sum(t1_saved_dry_kg.values())
    n_d = max(1, len(dry_master))
    even_p = round(100.0 / n_d, 2)
    t1_saved_dry_pct = {
        d_name: (
            round((t1_saved_dry_kg[d_name] / t1_dry_denom) * 100.0, 2)
            if t1_dry_denom > 0
            else (even_p if idx_d < n_d - 1 else round(100.0 - even_p * (n_d - 1), 2))
        )
        for idx_d, d_name in enumerate(dry_master)
    }

    with st.form("save_monthly_ration_plan_form"):
        plan_notes = st.text_input(
            t("p5_notes"),
            value=def_notes_val,
            key=f"p5_t1_notes_{t1_cohort_key}",
        )

        st.markdown(
            f"#### 🌾 {tr('Step 1: Split Daily Intake — Rough Food (kg/head/day) vs. Dry Food (% = 100%)', 'الخطوة 1: تقسيم الكمية اليومية — العلف الخشن (كجم/رأس/يوم) مقابل العلف المركز (% = 100%)')}"
        )

        t1_col_rough, t1_col_dry = st.columns(2)
        t1_rough_inputs: Dict[str, float] = {}
        t1_dry_pct_inputs: Dict[str, float] = {}

        with t1_col_rough:
            st.markdown(
                f"**{tr('Rough Food Group (kg/head/day)', 'مجموعة العلف الخشن (كجم / رأس / يوم)')}**"
            )
            for r_name in rough_master:
                rc_a, rc_b = st.columns([2, 2])
                t1_rough_inputs[r_name] = float(
                    rc_a.number_input(
                        f"{format_ingredient_label(r_name)} (kg/head/day)",
                        min_value=0.0,
                        step=0.05,
                        value=float(t1_saved_rough_kg.get(r_name, 0.0)),
                        key=f"p5_t1_r_kg_{t1_cohort_key}_{r_name}",
                    )
                )
                rc_b.caption(
                    f"{tr('Unit Cost', 'السعر')}: {unit_price_map.get(r_name, 0.0):,.2f} EGP/kg"
                )

            t1_rough_total_kg = round(sum(t1_rough_inputs.values()), 4)
            st.metric(
                tr(
                    "Total Rough Food (kg / head / day)",
                    "إجمالي العلف الخشن (كجم / رأس / يوم)",
                ),
                f"{t1_rough_total_kg:,.3f} kg",
            )

        with t1_col_dry:
            st.markdown(
                f"**{tr('Dry Food Group (% Share — Must Sum to 100%)', 'مجموعة العلف المركز (النسبة % — يجب أن تساوي 100%)')}**"
            )
            t1_dry_total_kg = float(
                st.number_input(
                    tr(
                        "Total Dry Food Allowance (kg / head / day)",
                        "إجمالي العلف المركز المقرر (كجم / رأس / يوم)",
                    ),
                    min_value=0.0,
                    step=0.05,
                    value=float(def_dry_val),
                    key=f"p5_t1_dry_tot_{t1_cohort_key}",
                )
            )
            for d_name in dry_master:
                dc_a, dc_b = st.columns([2, 2])
                t1_dry_pct_inputs[d_name] = float(
                    dc_a.number_input(
                        f"{format_ingredient_label(d_name)} (%)",
                        min_value=0.0,
                        max_value=100.0,
                        step=1.0,
                        value=float(t1_saved_dry_pct.get(d_name, 0.0)),
                        key=f"p5_t1_d_pct_{t1_cohort_key}_{d_name}",
                    )
                )
                lock_tag = (
                    " 🔒" if db.normalize_ingredient_key(d_name) == "Barley" else ""
                )
                dc_b.caption(
                    f"{tr('Unit Cost', 'السعر')}: {unit_price_map.get(d_name, 0.0):,.2f} EGP/kg{lock_tag}"
                )

            t1_dry_pct_sum = round(sum(t1_dry_pct_inputs.values()), 2)
            st.metric(
                tr(
                    "Dry Food % Sum (Target = 100.00%)",
                    "مجموع نسب العلف المركز (المطلوب = 100.00%)",
                ),
                f"{t1_dry_pct_sum:,.2f} %",
            )
            if abs(t1_dry_pct_sum - 100.0) > 0.05:
                st.warning(
                    tr(
                        f"Dry Food ingredient percentages currently sum to {t1_dry_pct_sum:.2f}% (must equal 100.00% before saving).",
                        f"مجموع نسب مكونات العلف المركز حالياً {t1_dry_pct_sum:.2f}% (يجب أن يساوي 100.00% قبل الحفظ).",
                    )
                )

        if st.form_submit_button(t("p5_save_plan_btn"), type="primary"):
            if t1_dry_total_kg > 0 and abs(t1_dry_pct_sum - 100.0) > 0.05:
                st.error(
                    tr(
                        f"Dry Food percentages must equal 100.00% before saving (currently {t1_dry_pct_sum:.2f}%).",
                        f"يجب أن يكون مجموع نسب العلف المركز 100.00% قبل الحفظ (الحالي {t1_dry_pct_sum:.2f}%).",
                    )
                )
            else:
                try:
                    items_to_save = [
                        (ing_id_lookup[r_name], "KG_PER_HEAD", round(float(r_kg), 4))
                        for r_name, r_kg in t1_rough_inputs.items()
                        if r_kg > 0 and r_name in ing_id_lookup
                    ]
                    for d_name, d_pct in t1_dry_pct_inputs.items():
                        d_kg = round(float(t1_dry_total_kg) * (float(d_pct) / 100.0), 4)
                        if d_kg > 0 and d_name in ing_id_lookup:
                            items_to_save.append(
                                (ing_id_lookup[d_name], "KG_PER_HEAD", d_kg)
                            )

                    db.save_monthly_ration_plan(
                        schedule_month=sched_month,
                        recipe_type=recipe_type,
                        category=category_val,
                        weight_tier=weight_tier_val,
                        rough_food_kg_head=t1_rough_total_kg,
                        dry_food_kg_head=t1_dry_total_kg,
                        notes=plan_notes,
                        items_to_save=items_to_save,
                    )
                    refresh_feed_cache_and_rerun()
                except Exception as e:
                    st.error(f"Database Error: {e}")

    # Saved Plans Table
    if df_plans is not None and not df_plans.empty:
        st.markdown("---")
        st.subheader(t("p5_saved_plans_hdr"))
        disp_plans = df_plans.copy()
        for col_nm in ("recipe_type", "category", "weight_tier"):
            if col_nm in disp_plans.columns:
                disp_plans[col_nm] = disp_plans[col_nm].apply(t)
        disp_plans = disp_plans.rename(
            columns={
                "plan_id": t("p5_col_plan_id"),
                "schedule_month": t("p5_col_month"),
                "recipe_type": t("p5_col_recipe_type"),
                "category": t("p5_col_category"),
                "weight_tier": t("p5_col_weight_tier"),
                "rough_food_kg_head": t("p5_col_rough_kg"),
                "dry_food_kg_head": t("p5_col_dry_kg"),
                "notes": t("p5_col_notes"),
            }
        )
        st.dataframe(disp_plans, width="stretch", hide_index=True)

# ===================================================
# TAB 2: RATION WITHDRAWAL EXPANSION
# ===================================================
with t_with:
    st.subheader(t("p5_withdraw_hdr"))
    if df_plans is None or df_plans.empty:
        st.info(t("p5_no_plans"))
    else:
        plan_labels = {
            f"#{int(r['plan_id'])} | {r['schedule_month']} | {t(str(r['category']))} ({t(str(r['weight_tier']))})": r.to_dict()
            for _, r in df_plans.iterrows()
        }
        sel_plan_lbl = st.selectbox(
            t("p5_select_plan"), options=list(plan_labels.keys())
        )
        chosen_plan = plan_labels[sel_plan_lbl]
        wc1, wc2, wc3 = st.columns(3)
        with wc1:
            heads_cnt = st.number_input(
                t("p5_head_count"), min_value=1, step=1, value=20
            )
        with wc2:
            days_cnt = st.number_input(
                t("p5_days_covered"), min_value=1, step=1, value=1
            )
        with wc3:
            w_dt = st.date_input(t("p5_withdrawal_date"), value=date.today())

        items_df = db.fetch_ration_plan_items(int(chosen_plan["plan_id"]))
        exp_df = db.expand_plan_withdrawal_kg(
            chosen_plan, items_df, heads_cnt, days_cnt
        )
        if not exp_df.empty:
            exp_df["Current Stock (kg)"] = exp_df["ingredient_name"].map(
                lambda x: round(
                    stock_lookup.get(
                        normalize_ingredient_key("" if pd.isna(x) else str(x)),
                        0.0,
                    ),
                    2,
                )
            )
            exp_df["Remaining Stock (kg)"] = (
                exp_df["Current Stock (kg)"] - exp_df["total_withdrawal_kg"]
            ).round(2)

            disp_exp = exp_df.copy()
            disp_exp["ingredient_name"] = disp_exp["ingredient_name"].apply(
                format_ingredient_label
            )
            disp_exp["feeding_group"] = disp_exp["feeding_group"].apply(t)
            disp_exp["allocation_mode"] = disp_exp["allocation_mode"].apply(t)
            disp_exp = disp_exp.rename(
                columns={
                    "ingredient_id": t("p5_col_ing_id"),
                    "ingredient_name": t("p5_col_ingredient"),
                    "feeding_group": t("p5_col_group"),
                    "allocation_mode": t("p5_col_mode"),
                    "allocation_val": t("p5_col_val"),
                    "kg_per_head_day": t("p5_col_kg_head_day"),
                    "total_withdrawal_kg": t("p5_col_total_withdraw"),
                    "Current Stock (kg)": t("p5_col_cur_stock"),
                    "Remaining Stock (kg)": t("p5_col_rem_stock"),
                }
            )
            st.dataframe(disp_exp, width="stretch", hide_index=True)

            shortages = exp_df[exp_df["Remaining Stock (kg)"] < 0.0]
            can_post = True
            if not shortages.empty:
                st.error(t("p5_insufficient_stock"))
                can_post = st.checkbox(t("p5_confirm_shortage"), value=False)

            if st.button(
                t("p5_post_withdrawal_btn"), type="primary", disabled=not can_post
            ):
                try:
                    for _, er in exp_df.iterrows():
                        qty_out = float(er["total_withdrawal_kg"] or 0.0)
                        ing_nm = str(er["ingredient_name"])
                        if qty_out > 0:
                            db.log_warehouse_movement(
                                item_name=ing_nm,
                                quantity_shift=-qty_out,
                                unit_cost=cost_lookup.get(ing_nm, 0.0),
                                received_date=w_dt.isoformat(),
                                comments=f"[{current_user}] {sel_plan_lbl} ({heads_cnt}h x {days_cnt}d)",
                            )
                    refresh_feed_cache_and_rerun()
                except Exception as e:
                    st.error(f"Database Error: {e}")

# ===================================================
# TAB 3: DAILY RATION SUMMARY
# ===================================================
with t_view:
    st.subheader(t("p5_summary_hdr"))
    if df_ration_summary is not None and not df_ration_summary.empty:
        disp_v = df_ration_summary.copy()
        disp_v["recipe_type"] = disp_v["recipe_type"].apply(t)
        disp_v["category"] = disp_v["category"].apply(t)
        disp_v["weight_tier"] = disp_v["weight_tier"].apply(t)
        plot_v = disp_v.copy()
        disp_v = disp_v.rename(
            columns={
                "plan_id": t("p5_col_plan_id"),
                "schedule_month": t("p5_col_month"),
                "recipe_type": t("p5_col_recipe_type"),
                "category": t("p5_col_category"),
                "weight_tier": t("p5_col_weight_tier"),
                "total_daily_kg_head": t("p5_col_total_daily_kg"),
                "daily_cost_per_head_egp": t("p5_col_daily_cost_head"),
                "blended_cost_per_kg_egp": t("p5_col_blended_cost_kg"),
            }
        )
        st.dataframe(disp_v, width="stretch", hide_index=True)

        fig = px.bar(
            plot_v,
            x="category",
            y="total_daily_kg_head",
            color="schedule_month",
            barmode="group",
            text_auto=True,
            title=t("p5_chart_title"),
            labels={
                "category": t("p5_col_category"),
                "total_daily_kg_head": t("p5_col_total_daily_kg"),
                "schedule_month": t("p5_col_month"),
            },
        )
        st.plotly_chart(fig, width="stretch")
    else:
        st.info(t("p5_no_summary"))

# ===================================================
# TAB 4: RATION ADVISOR & PRICE SYNC
# ===================================================
with t_adv:
    st.subheader(
        tr(
            "💡 Ration Advisor & Actual Purchase Price Sync",
            "💡 مستشار العلائق ومزامنة أسعار الشراء الفعلية",
        )
    )
    lookback_map = {
        tr(
            "All Actual Purchases (Full History)",
            "جميع المشتريات الفعلية (السجل الكامل)",
        ): None,
        tr("Last 180 Days", "آخر 180 يوماً"): 180,
        tr("Last 90 Days", "آخر 90 يوماً"): 90,
    }
    adv_c1, adv_c2 = st.columns([3, 2])
    with adv_c1:
        sel_lookback_lbl = st.selectbox(
            tr("Reference Purchase Window", "نطاق المشتريات المرجعي"),
            options=list(lookback_map.keys()),
            index=0,
            key="p5_adv_lookback",
        )
    with adv_c2:
        price_basis = st.selectbox(
            tr("Price Sync Basis", "أساس تحديث السعر"),
            options=["Weighted Average Price", "Latest Purchase Price"],
            index=0,
            format_func=lambda x: (
                tr("Weighted Average Price", "المتوسط المرجح للسعر")
                if x == "Weighted Average Price"
                else tr("Latest Purchase Price", "أحدث سعر شراء")
            ),
            key="p5_adv_price_basis",
        )

    df_pur_sum, _ = db.build_actual_purchase_intelligence(
        df_inv_logs=df_inv_logs,
        df_tx=df_tx,
        master_names=inv_items_list,
        ing_cost_lookup=ing_cost_lookup,
        stock_lookup=stock_lookup,
        lookback_days=lookback_map[sel_lookback_lbl],
    )

    if df_pur_sum.empty:
        st.info(
            tr(
                "No actual feed purchase receipts found in the selected window.",
                "لا توجد فواتير شراء أعلاف فعلية في النطاق الزمني المحدد.",
            )
        )
    else:
        disp_pur = df_pur_sum.copy()
        disp_pur["Ingredient"] = disp_pur["master_name"].apply(format_ingredient_label)
        st.dataframe(
            disp_pur[
                [
                    "Ingredient",
                    "deliveries",
                    "total_purchased_kg",
                    "weighted_avg_price",
                    "latest_price",
                    "min_price",
                    "max_price",
                    "current_master_cost",
                    "current_stock_kg",
                    "purchase_mix_pct",
                ]
            ],
            width="stretch",
            hide_index=True,
        )

        if st.button(
            tr(
                f"🔄 Sync Master Unit Costs ({price_basis})",
                "🔄 مزامنة أسعار المكونات الأساسية",
            ),
            key="p5_sync_master_prices_btn",
        ):
            updated_cnt = 0
            try:
                for _, pr in df_pur_sum.iterrows():
                    m_name = pr["master_name"]
                    chosen_price = (
                        pr["weighted_avg_price"]
                        if price_basis == "Weighted Average Price"
                        else pr["latest_price"]
                    )
                    if (
                        chosen_price is None
                        or pd.isna(chosen_price)
                        or float(chosen_price) <= 0
                    ):
                        continue
                    new_cost = round(float(chosen_price), 3)
                    if m_name in ing_id_lookup:
                        db.execute_custom_query(
                            "UPDATE public.feed_ingredients SET unit_cost_egp = %s WHERE ingredient_id = %s;",
                            (new_cost, ing_id_lookup[m_name]),
                            is_select=False,
                        )
                        updated_cnt += 1
                    db.execute_custom_query(
                        "UPDATE public.inventory SET cost_per_kg = %s WHERE TRIM(item_name) = %s;",
                        (new_cost, m_name),
                        is_select=False,
                    )
                if updated_cnt > 0:
                    refresh_feed_cache_and_rerun()
            except Exception as e:
                st.error(f"Database Error: {e}")

# ===================================================
# TAB 5: ISOLATED PROTOTYPE MODULE
# ===================================================
with t_proto:
    st.subheader(
        tr(
            "🧪 Monthly Ration Prototype (2026-12 Pilot → 2027-01 Rollout)",
            "🧪 النموذج التجريبي للعليقة الشهرية (تجربة 2026-12 ثم تعميم 2027-01)",
        )
    )
    total_proto_active = sum(live_eligible_counts.values())
    st.markdown(
        f"**{tr('Active/Healthy Ration-Eligible Baseline', 'أساس القطيع السليم المشمول بالعليقة')} ({total_proto_active} {tr('head', 'رأس')}):** "
        + " | ".join(
            f"**{t(cat)}**: {cnt}" for cat, cnt in live_eligible_counts.items()
        )
    )

    proto_month_opts = sorted(
        set(month_options + ["2026-12", "2027-01", "2027-02", "2027-03"])
    )
    def_p_month_idx = (
        proto_month_opts.index("2026-12") if "2026-12" in proto_month_opts else 0
    )

    pc1, pc2, pc3, pc4 = st.columns(4)
    with pc1:
        proto_month = st.selectbox(
            tr("Prototype Schedule Month", "شهر الخطة التجريبي"),
            options=proto_month_opts,
            index=def_p_month_idx,
            key="p5_proto_month",
        )
    with pc2:
        proto_category = st.selectbox(
            tr("Target Cohort Category", "فئة القطيع المستهدفة"),
            options=HERD_CATEGORIES,
            index=0,
            format_func=t,
            key="p5_proto_category",
        )
    with pc3:
        proto_recipe_type = st.selectbox(
            tr("Recipe Type", "نوع الخلطة"),
            options=RECIPE_TYPES,
            index=0 if proto_category == "Fattening" else 1,
            format_func=t,
            key="p5_proto_recipe_type",
        )
    with pc4:
        proto_tier = st.selectbox(
            tr("Weight Tier", "فئة الوزن"),
            options=FATTENING_TIERS,
            index=3,
            format_func=t,
            key="p5_proto_tier",
        )

    cohort_key = f"{proto_month}_{proto_category}_{proto_tier}"
    saved_plan_row: Optional[dict] = None
    saved_ing_kg_map: Dict[str, float] = {}

    if df_plans is not None and not df_plans.empty:
        matched_plans = df_plans[
            (df_plans["schedule_month"].astype(str) == str(proto_month))
            & (df_plans["category"].apply(db.normalize_category) == proto_category)
            & (df_plans["weight_tier"].astype(str) == str(proto_tier))
        ]
        if not matched_plans.empty:
            saved_plan_row = matched_plans.iloc[0].to_dict()
            saved_items_df = db.fetch_ration_plan_items(int(saved_plan_row["plan_id"]))
            if saved_items_df is not None and not saved_items_df.empty:
                for _, si in saved_items_df.iterrows():
                    s_ing_name = db.clean_item_name(si.get("ingredient_name", ""))
                    s_val = float(
                        pd.to_numeric(si.get("allocation_val", 0.0), errors="coerce")
                        or 0.0
                    )
                    if s_ing_name:
                        saved_ing_kg_map[s_ing_name] = s_val

    default_cat_heads = max(1, live_eligible_counts.get(proto_category, 1))
    hc1, hc2, hc3, hc4 = st.columns(4)
    with hc1:
        proto_heads = st.number_input(
            tr("Active Headcount Used (Live)", "عدد الرؤوس النشطة المعتمد (حي)"),
            min_value=1,
            step=1,
            value=default_cat_heads,
            key=f"p5_proto_heads_{cohort_key}",
        )
    with hc2:
        proto_cover_days = st.number_input(
            tr("Coverage Horizon (Days)", "فترة التغطية (أيام)"),
            min_value=1,
            max_value=60,
            step=1,
            value=30,
            key="p5_proto_cover_days",
        )
    with hc3:
        proto_buffer_days = st.number_input(
            tr("Pre-Stockout Buffer (Days)", "احتياطي قبل النفاد (أيام)"),
            min_value=0,
            max_value=14,
            step=1,
            value=3,
            key="p5_proto_buffer_days",
        )
    with hc4:
        default_note_val = (
            str(saved_plan_row.get("notes") or "")
            if saved_plan_row is not None
            else f"{proto_month} | live: {proto_heads}h | {proto_cover_days}d+{proto_buffer_days}d buffer"
        )
        proto_notes = st.text_input(
            tr("Prototype Plan Notes", "ملاحظات الخطة التجريبية"),
            value=default_note_val,
            key=f"p5_proto_notes_{cohort_key}",
        )

    st.markdown("---")
    st.markdown(
        f"#### 🌾 {tr('Step 1: Split Daily Intake — Rough Food (kg/head/day) vs. Dry Food (% = 100%)', 'الخطوة 1: تقسيم الكمية اليومية — العلف الخشن (كجم/رأس/يوم) مقابل العلف المركز (% = 100%)')}"
    )

    col_rough, col_dry = st.columns(2)
    proto_rows = []

    with col_rough:
        st.markdown(
            f"**{tr('Rough Food Group (kg/head/day)', 'مجموعة العلف الخشن (كجم / رأس / يوم)')}**"
        )
        rough_kg_inputs = {}
        for r_name in rough_master:
            rc_a, rc_b = st.columns([2, 2])
            rough_kg_inputs[r_name] = float(
                rc_a.number_input(
                    f"{format_ingredient_label(r_name)} (kg/head/day)",
                    min_value=0.0,
                    step=0.05,
                    value=round(float(saved_ing_kg_map.get(r_name, 0.0)), 3),
                    key=f"p5_proto_r_kg_{cohort_key}_{r_name}",
                )
            )
            rc_b.caption(
                f"{tr('Unit Cost', 'السعر')}: {unit_price_map.get(r_name, 0.0):,.2f} EGP/kg"
            )

        proto_rough_total_kg = round(sum(rough_kg_inputs.values()), 4)
        st.metric(
            tr(
                "Total Rough Food (kg / head / day)",
                "إجمالي العلف الخشن (كجم / رأس / يوم)",
            ),
            f"{proto_rough_total_kg:,.3f} kg",
        )
        for r_name, r_kg in rough_kg_inputs.items():
            kg_hd = round(r_kg, 4)
            proto_rows.append(
                {
                    "ingredient_name": r_name,
                    "feeding_group": "Rough Food",
                    "input_val": kg_hd,
                    "db_allocation_mode": "KG_PER_HEAD" if kg_hd > 0 else "NONE",
                    "db_allocation_val": kg_hd,
                    "kg_per_head_day": kg_hd,
                    "unit_cost_egp": unit_price_map.get(r_name, 0.0),
                }
            )

    with col_dry:
        st.markdown(
            f"**{tr('Dry Food Group (% Share — Must Sum to 100%)', 'مجموعة العلف المركز (النسبة % — يجب أن تساوي 100%)')}**"
        )
        saved_dry_sum = sum(saved_ing_kg_map.get(d_name, 0.0) for d_name in dry_master)
        default_dry_tot = (
            round(float(saved_dry_sum), 3)
            if saved_dry_sum > 0
            else round(
                (
                    float(saved_plan_row.get("dry_food_kg_head", 0.0))
                    if saved_plan_row
                    else 0.0
                ),
                3,
            )
        )
        proto_dry_total_kg = st.number_input(
            tr(
                "Total Dry Food Allowance (kg / head / day)",
                "إجمالي العلف المركز المقرر (كجم / رأس / يوم)",
            ),
            min_value=0.0,
            step=0.05,
            value=default_dry_tot,
            key=f"p5_proto_dry_tot_kg_{cohort_key}",
        )

        n_dry = max(1, len(dry_master))
        even_pct = round(100.0 / n_dry, 2)
        default_dry_pcts = (
            {
                d_name: round(
                    (saved_ing_kg_map.get(d_name, 0.0) / saved_dry_sum) * 100.0, 2
                )
                for d_name in dry_master
            }
            if saved_dry_sum > 0
            else {
                d_name: (
                    even_pct
                    if idx_d < n_dry - 1
                    else round(100.0 - even_pct * (n_dry - 1), 2)
                )
                for idx_d, d_name in enumerate(dry_master)
            }
        )
        if saved_dry_sum > 0:
            pct_diff = round(100.0 - sum(default_dry_pcts.values()), 2)
            if abs(pct_diff) > 0:
                top_d = max(
                    default_dry_pcts, key=lambda k: default_dry_pcts.get(k, 0.0)
                )
                default_dry_pcts[top_d] = round(default_dry_pcts[top_d] + pct_diff, 2)

        dry_pct_inputs = {}
        for d_name in dry_master:
            dc_a, dc_b = st.columns([2, 2])
            dry_pct_inputs[d_name] = float(
                dc_a.number_input(
                    f"{format_ingredient_label(d_name)} (%)",
                    min_value=0.0,
                    max_value=100.0,
                    step=1.0,
                    value=float(default_dry_pcts[d_name]),
                    key=f"p5_proto_d_pct_{cohort_key}_{d_name}",
                )
            )
            lock_tag = " 🔒" if db.normalize_ingredient_key(d_name) == "Barley" else ""
            dc_b.caption(
                f"{tr('Unit Cost', 'السعر')}: {unit_price_map.get(d_name, 0.0):,.2f} EGP/kg{lock_tag}"
            )

        dry_pct_sum = round(sum(dry_pct_inputs.values()), 2)
        st.metric(
            tr(
                "Dry Food % Sum (Target = 100.00%)",
                "مجموع نسب العلف المركز (المطلوب = 100.00%)",
            ),
            f"{dry_pct_sum:,.2f} %",
        )
        if abs(dry_pct_sum - 100.0) > 0.05:
            st.warning(
                tr(
                    f"Dry Food ingredient percentages currently sum to {dry_pct_sum:.2f}% (must equal 100.00% before saving).",
                    f"مجموع نسب مكونات العلف المركز حالياً {dry_pct_sum:.2f}% (يجب أن يساوي 100.00% قبل الحفظ).",
                )
            )

        for d_name, d_pct in dry_pct_inputs.items():
            pct_clean = round(d_pct, 4)
            kg_hd = round(float(proto_dry_total_kg) * (pct_clean / 100.0), 4)
            proto_rows.append(
                {
                    "ingredient_name": d_name,
                    "feeding_group": "Dry Food",
                    "input_val": pct_clean,
                    "db_allocation_mode": "KG_PER_HEAD" if kg_hd > 0 else "NONE",
                    "db_allocation_val": kg_hd,
                    "kg_per_head_day": kg_hd,
                    "unit_cost_egp": unit_price_map.get(d_name, 0.0),
                }
            )

    df_proto = pd.DataFrame(proto_rows)
    df_proto["daily_head_cost_egp"] = (
        df_proto["kg_per_head_day"] * df_proto["unit_cost_egp"]
    ).round(3)
    df_proto["daily_cohort_kg"] = (df_proto["kg_per_head_day"] * proto_heads).round(2)
    df_proto["need_30d_kg"] = (df_proto["daily_cohort_kg"] * proto_cover_days).round(2)
    df_proto["buffer_3d_kg"] = (df_proto["daily_cohort_kg"] * proto_buffer_days).round(
        2
    )
    df_proto["current_stock_kg"] = df_proto["ingredient_name"].map(
        lambda x: (
            round(float(stock_lookup.get(str(x).strip(), 0.0)), 2)
            if pd.notna(x)
            else 0.0
        )
    )
    df_proto["suggested_order_kg"] = (
        (
            df_proto["need_30d_kg"]
            + df_proto["buffer_3d_kg"]
            - df_proto["current_stock_kg"]
        )
        .clip(lower=0.0)
        .round(2)
    )
    df_proto["est_order_cost_egp"] = (
        df_proto["suggested_order_kg"] * df_proto["unit_cost_egp"]
    ).round(2)
    df_proto["days_of_cover"] = df_proto.apply(
        lambda r: (
            round(r["current_stock_kg"] / r["daily_cohort_kg"], 1)
            if r["daily_cohort_kg"] > 0
            else None
        ),
        axis=1,
    )
    df_proto["reorder_alert"] = df_proto.apply(
        lambda r: (
            tr("🚨 ORDER NOW (<=3d Cover)", "🚨 اطلب فوراً (<= 3 أيام)")
            if r["daily_cohort_kg"] > 0
            and (r["days_of_cover"] or 0.0) <= float(proto_buffer_days)
            else (
                tr("✅ OK", "✅ كافٍ")
                if r["daily_cohort_kg"] > 0
                else tr("— Not Used", "— غير مستخدم")
            )
        ),
        axis=1,
    )

    st.markdown("---")
    tot_daily_kg = float(df_proto["kg_per_head_day"].sum())
    pm1, pm2, pm3, pm4, pm5 = st.columns(5)
    pm1.metric(
        tr("Daily Intake / Head", "الكمية اليومية / رأس"), f"{tot_daily_kg:,.3f} kg"
    )
    pm2.metric(
        tr("Daily Cost / Head", "التكلفة اليومية / رأس"),
        f"{df_proto['daily_head_cost_egp'].sum():,.2f} EGP",
    )
    pm3.metric(
        tr(
            f"{proto_cover_days}d Need + {proto_buffer_days}d Buffer",
            f"احتياج {proto_cover_days} يوم + {proto_buffer_days} احتياطي",
        ),
        f"{(df_proto['need_30d_kg'].sum() + df_proto['buffer_3d_kg'].sum()):,.1f} kg",
    )
    pm4.metric(
        tr("Net Suggested Order", "صافي كمية الطلب المقترحة"),
        f"{df_proto['suggested_order_kg'].sum():,.1f} kg",
    )
    pm5.metric(
        tr("Est. Order Budget", "التكلفة التقديرية للطلب"),
        f"{df_proto['est_order_cost_egp'].sum():,.2f} EGP",
    )

    disp_proto = df_proto.copy()
    disp_proto["Ingredient"] = disp_proto["ingredient_name"].apply(
        format_ingredient_label
    )
    disp_proto["Group"] = disp_proto["feeding_group"].apply(t)
    st.dataframe(
        disp_proto[
            [
                "Ingredient",
                "Group",
                "input_val",
                "kg_per_head_day",
                "unit_cost_egp",
                "daily_cohort_kg",
                "need_30d_kg",
                "buffer_3d_kg",
                "current_stock_kg",
                "suggested_order_kg",
                "est_order_cost_egp",
                "days_of_cover",
                "reorder_alert",
            ]
        ],
        width="stretch",
        hide_index=True,
    )

    if st.button(
        tr(
            f"💾 Save Prototype Plan ({proto_month} | {proto_category} | {proto_tier})",
            f"💾 حفظ الخطة التجريبية ({proto_month} | {t(proto_category)} | {t(proto_tier)})",
        ),
        type="primary",
        key="p5_proto_save_btn",
    ):
        if abs(dry_pct_sum - 100.0) > 0.05:
            st.error(
                tr(
                    f"Dry Food percentages must equal 100.00% before saving (currently {dry_pct_sum:.2f}%).",
                    f"يجب أن يكون مجموع نسب العلف المركز 100.00% قبل الحفظ (الحالي {dry_pct_sum:.2f}%).",
                )
            )
        elif tot_daily_kg <= 0:
            st.warning(
                tr(
                    "Please enter at least one positive intake value before saving.",
                    "يرجى إدخال قيمة موجبة لمكون واحد على الأقل قبل الحفظ.",
                )
            )
        else:
            try:
                items_to_save = [
                    (
                        ing_id_lookup[str(dr["ingredient_name"])],
                        str(dr["db_allocation_mode"]),
                        float(dr["db_allocation_val"] or 0.0),
                    )
                    for _, dr in df_proto.iterrows()
                    if str(dr["db_allocation_mode"]) != "NONE"
                    and float(dr["db_allocation_val"] or 0.0) > 0
                    and str(dr["ingredient_name"]) in ing_id_lookup
                ]
                db.save_monthly_ration_plan(
                    schedule_month=str(proto_month or "").strip(),
                    recipe_type=proto_recipe_type,
                    category=proto_category,
                    weight_tier=proto_tier,
                    rough_food_kg_head=proto_rough_total_kg,
                    dry_food_kg_head=proto_dry_total_kg,
                    notes=proto_notes,
                    items_to_save=items_to_save,
                )
                refresh_feed_cache_and_rerun()
            except Exception as e:
                st.error(f"Database Error: {e}")