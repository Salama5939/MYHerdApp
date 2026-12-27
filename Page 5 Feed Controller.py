from datetime import date, timedelta
import os
import re
import sys
from typing import Dict, List, Optional, Tuple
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

RECIPE_TYPES = [
    "Fattening",
    "General Herd",
]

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


def clean_item_name(val: str) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()


def normalize_ingredient_key(val: str) -> str:
    """Maps variant ingredient names from inventory_logs/GL 5010 to canonical keys."""
    s = clean_item_name(val).lower()
    if not s:
        return ""
    if "barseem" in s or "برسيم" in s:
        return "Barseem Hegazy"
    if "hay" in s or "bean" in s or "تبن" in s:
        return "Hay Bean"
    if "corn" in s or "ذرة" in s:
        return "Corn"
    if "wheat" in s or "غلة" in s or "قمح" in s:
        return "Wheat"
    if "radda" in s or "bran" in s or "ردة" in s:
        return "Radda"
    if "soy" in s or "صويا" in s:
        return "Soybeans"
    if "barley" in s or "شعير" in s:
        return "Barley"
    return clean_item_name(val)


def match_master_ingredient_name(
    canonical_key: str, master_names: List[str]
) -> Optional[str]:
    """Finds the exact ingredient_name in feed_ingredients matching a canonical key."""
    if not canonical_key or not master_names:
        return None
    for m in master_names:
        if normalize_ingredient_key(m) == canonical_key:
            return m
    return None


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


def is_under_two_months(birth_date_val, ref_date: Optional[date] = None) -> bool:
    """Returns True if birth_date falls within 0 to 61 days (~0-2 months) before ref_date."""
    if birth_date_val is None or pd.isna(birth_date_val):
        return False
    b_dt = pd.to_datetime(birth_date_val, errors="coerce")
    if pd.isna(b_dt):
        return False
    ref_dt = pd.Timestamp(ref_date or date.today())
    age_days = (ref_dt - b_dt).days
    return 0 <= age_days <= 61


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


def compute_live_ration_eligible_counts(
    df_herd: pd.DataFrame, ref_date: Optional[date] = None
) -> Dict[str, int]:
    """
    Dynamically counts Active/Healthy ration-eligible animals per category.
    Excludes 0-2 month (Small) (Female) and (Small) (Male) lambs where age_days <= 61.
    """
    counts = {c: 0 for c in HERD_CATEGORIES}
    if df_herd is None or df_herd.empty or "status" not in df_herd.columns:
        return counts
    act_only = df_herd[
        df_herd["status"].fillna("").astype(str).str.strip() == "Active/Healthy"
    ].copy()
    for _, hr in act_only.iterrows():
        nc = normalize_category(hr.get("category", ""))
        if nc not in counts:
            continue
        if nc in ("(Small) (Female)", "(Small) (Male)") and is_under_two_months(
            hr.get("birth_date"), ref_date=ref_date
        ):
            continue
        counts[nc] += 1
    return counts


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


def _norm_tag(val) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    s = str(val).strip()
    if s.endswith(".0"):
        s = s[:-2]
    s_clean = s.lstrip("0")
    return s_clean if s_clean else "0"


def classify_fattening_tier(weight_kg: Optional[float]) -> str:
    if weight_kg is None or pd.isna(weight_kg) or weight_kg <= 0:
        return "30-45 kg"
    if weight_kg < 30.0:
        return "< 30 kg"
    if weight_kg <= 45.0:
        return "30-45 kg"
    return "> 45 kg"


def _extract_logged_total(comment_val) -> Optional[float]:
    if comment_val is None or (isinstance(comment_val, float) and pd.isna(comment_val)):
        return None
    m = re.search(r"Total:\s*\$?([\d,]+(?:\.\d+)?)", str(comment_val))
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            return None
    return None


def build_actual_purchase_intelligence(
    df_inv_logs: pd.DataFrame,
    df_tx: pd.DataFrame,
    master_names: List[str],
    ing_cost_lookup: Dict[str, float],
    stock_lookup: Dict[str, float],
    lookback_days: Optional[int] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Reconciles actual feed purchases from inventory_logs (excluding STOCKTAKE_ADJ)
    and approved GL 5010 DEBIT rows in financial_transactions (excluding legacy tag syncs,
    land plot rentals, and seeds) to compute Weighted Average Price and purchase mix.
    """
    cutoff_dt: Optional[date] = None
    if lookback_days is not None and lookback_days > 0:
        cutoff_dt = date.today() - timedelta(days=lookback_days)

    # 1. Clean inventory_logs (actual positive receipts only, excluding STOCKTAKE_ADJ)
    inv_rows = pd.DataFrame()
    if df_inv_logs is not None and not df_inv_logs.empty:
        il = df_inv_logs.copy()
        if "comments" in il.columns:
            il = il[
                ~il["comments"]
                .astype(str)
                .str.contains("STOCKTAKE_ADJ", case=False, na=False)
            ].copy()
        qty_values = (
            il["quantity_change"]
            if "quantity_change" in il.columns
            else pd.Series(0.0, index=il.index)
        )
        il["_qty"] = pd.to_numeric(qty_values, errors="coerce").fillna(0.0)
        il = il[il["_qty"] > 0].copy()
        received_dates = (
            il["received_date"]
            if "received_date" in il.columns
            else pd.Series(pd.NaT, index=il.index)
        )
        il["_dt"] = pd.to_datetime(received_dates, errors="coerce").dt.date
        if cutoff_dt is not None:
            il = il[il["_dt"].notna() & (il["_dt"] >= cutoff_dt)].copy()
        item_names = (
            il["item_name"]
            if "item_name" in il.columns
            else pd.Series("", index=il.index)
        )
        il["_canon"] = item_names.apply(normalize_ingredient_key)
        il["_logged_total"] = (
            il["comments"].apply(_extract_logged_total)
            if "comments" in il.columns
            else None
        )
        il = il[il["_canon"] != ""].copy()

        if not il.empty:
            inv_rows = il.groupby(["_dt", "_canon"], as_index=False).agg(
                purchased_kg=("_qty", "sum"),
                inv_logged_total=(
                    "_logged_total",
                    lambda s: s.dropna().sum() if s.notna().any() else None,
                ),
            )

    # 2. Clean GL 5010 DEBIT transactions (actual ingredient purchases only)
    tx_rows = pd.DataFrame()
    if df_tx is not None and not df_tx.empty and "account_code" in df_tx.columns:
        gl = df_tx[df_tx["account_code"].astype(str).str.strip() == "5010"].copy()
        if "approved" in gl.columns:
            gl = gl[pd.to_numeric(gl["approved"], errors="coerce") == 1].copy()
        if "tx_flow" in gl.columns:
            gl = gl[gl["tx_flow"].astype(str).str.upper().str.strip() == "DEBIT"].copy()

        desc_s = (
            gl["description"].astype(str)
            if "description" in gl.columns
            else pd.Series("", index=gl.index)
        )
        exclude_mask = (
            desc_s.str.startswith("Audited Feed Sync", na=False)
            | desc_s.str.contains("Manual feed cost allocation", case=False, na=False)
            | desc_s.str.contains(
                "Payment for feed consumed by Tag", case=False, na=False
            )
            | desc_s.str.contains("تقاوي", na=False)
            | desc_s.str.contains("ايجار", na=False)
        )
        gl = gl[~exclude_mask].copy()
        gl["_dt"] = (
            pd.to_datetime(gl["date"], errors="coerce").dt.date
            if "date" in gl.columns
            else pd.NaT
        )
        if cutoff_dt is not None:
            gl = gl[gl["_dt"].notna() & (gl["_dt"] >= cutoff_dt)].copy()
        desc_s = (
            gl["description"]
            if "description" in gl.columns
            else pd.Series("", index=gl.index)
        )
        gl["_canon"] = desc_s.apply(normalize_ingredient_key)
        amount_s = (
            gl["amount"] if "amount" in gl.columns else pd.Series(0.0, index=gl.index)
        )
        gl["_amt"] = pd.to_numeric(amount_s, errors="coerce").fillna(0.0)
        gl = gl[(gl["_canon"] != "") & (gl["_amt"] > 0)].copy()

        if not gl.empty:
            tx_rows = gl.groupby(["_dt", "_canon"], as_index=False).agg(
                gl_amount=("_amt", "sum"),
            )

    if inv_rows.empty and tx_rows.empty:
        return pd.DataFrame(), pd.DataFrame()

    if inv_rows.empty:
        paired = tx_rows.copy()
        paired["purchased_kg"] = 0.0
        paired["inv_logged_total"] = None
    elif tx_rows.empty:
        paired = inv_rows.copy()
        paired["gl_amount"] = None
    else:
        paired = pd.merge(inv_rows, tx_rows, on=["_dt", "_canon"], how="outer")

    paired["purchased_kg"] = pd.to_numeric(
        paired["purchased_kg"], errors="coerce"
    ).fillna(0.0)
    paired["resolved_cost"] = paired["inv_logged_total"].fillna(paired["gl_amount"])
    paired["unit_price_egp"] = paired.apply(
        lambda r: (
            round(float(r["resolved_cost"]) / float(r["purchased_kg"]), 3)
            if pd.notna(r["resolved_cost"]) and float(r["purchased_kg"]) > 0
            else None
        ),
        axis=1,
    )
    paired = paired.sort_values(["_dt", "_canon"]).reset_index(drop=True)

    valid_kg = paired[paired["purchased_kg"] > 0].copy()
    if valid_kg.empty:
        return pd.DataFrame(), paired

    summary_rows = []
    total_all_purchased_kg = float(valid_kg["purchased_kg"].sum())

    for canon_key, grp in valid_kg.groupby("_canon"):
        master_nm = match_master_ingredient_name(str(canon_key), master_names) or str(
            canon_key
        )
        tot_kg = float(grp["purchased_kg"].sum())
        priced_sub = grp[grp["resolved_cost"].notna() & (grp["purchased_kg"] > 0)]
        priced_kg = (
            float(priced_sub["purchased_kg"].sum()) if not priced_sub.empty else 0.0
        )
        tot_cost = (
            float(priced_sub["resolved_cost"].sum()) if not priced_sub.empty else 0.0
        )
        w_avg = round(tot_cost / priced_kg, 3) if priced_kg > 0 else None
        prices_series = grp["unit_price_egp"].dropna()
        min_p = (
            round(float(prices_series.min()), 3) if not prices_series.empty else None
        )
        max_p = (
            round(float(prices_series.max()), 3) if not prices_series.empty else None
        )
        latest_p = (
            round(float(prices_series.iloc[-1]), 3) if not prices_series.empty else None
        )

        summary_rows.append(
            {
                "canonical_key": canon_key,
                "master_name": master_nm,
                "deliveries": int(len(grp)),
                "total_purchased_kg": round(tot_kg, 2),
                "priced_kg": round(priced_kg, 2),
                "total_cost_egp": round(tot_cost, 2),
                "weighted_avg_price": w_avg,
                "latest_price": latest_p,
                "min_price": min_p,
                "max_price": max_p,
                "current_master_cost": round(
                    float(ing_cost_lookup.get(master_nm, 0.0)), 3
                ),
                "current_stock_kg": round(float(stock_lookup.get(master_nm, 0.0)), 2),
                "purchase_mix_pct": (
                    round((tot_kg / total_all_purchased_kg) * 100.0, 2)
                    if total_all_purchased_kg > 0
                    else 0.0
                ),
            }
        )

    df_summary = (
        pd.DataFrame(summary_rows)
        .sort_values("total_purchased_kg", ascending=False)
        .reset_index(drop=True)
    )
    return df_summary, paired


def draft_ration_from_purchases(
    df_purchase_summary: pd.DataFrame,
    master_names: List[str],
    ing_group_lookup: Dict[str, str],
    ing_cost_lookup: Dict[str, float],
    recipe_type_sel: str,
    category_sel: str,
    weight_tier_sel: str,
) -> Tuple[float, float, pd.DataFrame]:
    """
    Generates a balanced draft monthly ration plan grounded in actual purchased
    roughage proportions and concentrate cost-efficiency.
    """
    # Baseline daily intake standards (kg/head/day) by category & tier
    if category_sel == "Fattening":
        if weight_tier_sel == "< 30 kg":
            rough_kg_head, dry_kg_head = 0.80, 0.45
        elif weight_tier_sel == "> 45 kg":
            rough_kg_head, dry_kg_head = 1.40, 0.85
        else:
            rough_kg_head, dry_kg_head = 1.20, 0.65
    elif category_sel == "Pregnant":
        rough_kg_head, dry_kg_head = 1.30, 0.45
    elif category_sel == "Permanent Sire":
        rough_kg_head, dry_kg_head = 1.50, 0.60
    elif category_sel in ("(Small) (Female)", "(Small) (Male)"):
        rough_kg_head, dry_kg_head = 0.60, 0.30
    else:  # Ewes / General Herd
        rough_kg_head, dry_kg_head = 1.20, 0.35

    purchase_kg_map = {}
    price_map = dict(ing_cost_lookup)
    if df_purchase_summary is not None and not df_purchase_summary.empty:
        for _, r in df_purchase_summary.iterrows():
            m_name = r["master_name"]
            purchase_kg_map[m_name] = float(r["total_purchased_kg"] or 0.0)
            if pd.notna(r["weighted_avg_price"]) and float(r["weighted_avg_price"]) > 0:
                price_map[m_name] = float(r["weighted_avg_price"])

    rough_items = [m for m in master_names if ing_group_lookup.get(m) == "Rough Food"]
    dry_items = [m for m in master_names if ing_group_lookup.get(m) != "Rough Food"]

    if not rough_items:
        rough_items = [
            m
            for m in master_names
            if normalize_ingredient_key(m) in ("Barseem Hegazy", "Hay Bean")
        ]
        dry_items = [m for m in master_names if m not in rough_items]

    # Compute roughage shares from actual purchased kg (fallback 50/50 if none)
    rough_weights = {}
    tot_rough_purchased = sum(purchase_kg_map.get(m, 0.0) for m in rough_items)
    for m in rough_items:
        if tot_rough_purchased > 0:
            rough_weights[m] = purchase_kg_map.get(m, 0.0) / tot_rough_purchased
        else:
            rough_weights[m] = 1.0 / max(1, len(rough_items))

    # Normalize roughage percentages to sum to exactly 100.00%
    rough_pcts = {m: round(w * 100.0, 2) for m, w in rough_weights.items()}
    if rough_pcts:
        diff_pct = round(100.0 - sum(rough_pcts.values()), 2)
        first_r = max(rough_pcts.keys(), key=lambda k: rough_pcts[k])
        rough_pcts[first_r] = round(rough_pcts[first_r] + diff_pct, 2)

    # Compute concentrate shares weighted by (purchased_kg / unit_price) so cheaper, stocked grains lead
    dry_scores = {}
    for m in dry_items:
        canon = normalize_ingredient_key(m)
        p_kg = purchase_kg_map.get(m, 0.0)
        u_cost = max(price_map.get(m, 12.0), 1.0)
        if canon == "Soybeans" and category_sel != "Fattening":
            dry_scores[m] = 0.0
        elif p_kg > 0:
            dry_scores[m] = p_kg / u_cost
        else:
            dry_scores[m] = 0.0

    tot_dry_score = sum(dry_scores.values())
    if tot_dry_score <= 0 and dry_items:
        for m in dry_items:
            dry_scores[m] = 1.0
        tot_dry_score = float(len(dry_items))

    draft_rows = []
    for m in master_names:
        u_cost = round(float(price_map.get(m, 0.0)), 3)
        if m in rough_pcts and rough_kg_head > 0:
            pct_val = rough_pcts[m]
            if recipe_type_sel == "Fattening":
                mode = "PCT_OF_ROUGH"
                alloc_val = pct_val
                kg_head_day = round(rough_kg_head * (pct_val / 100.0), 3)
            else:
                mode = "KG_PER_HEAD"
                kg_head_day = round(rough_kg_head * (pct_val / 100.0), 3)
                alloc_val = kg_head_day
        elif m in dry_scores and dry_kg_head > 0 and dry_scores[m] > 0:
            share = dry_scores[m] / tot_dry_score
            kg_head_day = round(dry_kg_head * share, 3)
            mode = "KG_PER_HEAD" if kg_head_day > 0 else "NONE"
            alloc_val = kg_head_day
        else:
            mode = "NONE"
            alloc_val = 0.0
            kg_head_day = 0.0

        draft_rows.append(
            {
                "ingredient_name": m,
                "feeding_group": ing_group_lookup.get(m, ""),
                "allocation_mode": mode,
                "allocation_val": alloc_val,
                "kg_per_head_day": kg_head_day,
                "unit_cost_egp": u_cost,
                "daily_cost_egp": round(kg_head_day * u_cost, 3),
            }
        )

    return rough_kg_head, dry_kg_head, pd.DataFrame(draft_rows)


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

# Dynamic live ration-eligible headcounts (always excludes 0-2m small lambs)
live_eligible_counts = compute_live_ration_eligible_counts(df_herd)

ing_cost_lookup = {}
ing_group_lookup = {}
ing_id_lookup = {}
if df_ingredients is not None and not df_ingredients.empty:
    for _, ir in df_ingredients.iterrows():
        iname = clean_item_name(ir.get("ingredient_name", ""))
        if iname:
            ing_cost_lookup[iname] = float(
                pd.to_numeric(ir.get("unit_cost_egp", 0.0), errors="coerce") or 0.0
            )
            ing_group_lookup[iname] = str(ir.get("feeding_group", "") or "").strip()
            ingredient_id_raw = ir.get("ingredient_id")
            if ingredient_id_raw is not None:
                try:
                    ingredient_id = int(float(str(ingredient_id_raw)))
                    ing_id_lookup[iname] = ingredient_id
                except (TypeError, ValueError):
                    pass

stock_lookup = {}
cost_lookup = dict(ing_cost_lookup)
if not df_inv.empty and "item_name" in df_inv.columns:
    for _, inv_row in df_inv.iterrows():
        i_name = clean_item_name(inv_row["item_name"])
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

if ing_cost_lookup:
    st.markdown(
        f"**{t('p5_master_ingredients_hdr')}** "
        + " | ".join(
            f"**{format_ingredient_label(k)}** [{t(ing_group_lookup.get(k, ''))}]: {v:,.3f}{t('p5_per_kg')}"
            for k, v in sorted(ing_cost_lookup.items())
        )
    )

# ===================================================
# 🗂️ WORKSPACE TABS: RECIPES, WITHDRAWALS, SUMMARY, ADVISOR & PROTOTYPE
# ===================================================
t_rec, t_with, t_view, t_adv, t_proto = st.tabs(
    [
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

with t_rec:
    st.subheader(t("p5_plan_form_hdr"))
    rc1, rc2, rc3, rc4 = st.columns(4)
    with rc1:
        sched_month = st.selectbox(
            t("p5_sched_month"),
            options=month_options,
            index=default_month_idx,
        )
    with rc2:
        recipe_type = st.selectbox(
            t("p5_recipe_type"),
            options=RECIPE_TYPES,
            format_func=t,
        )
    with rc3:
        category_val = st.selectbox(
            t("p5_category"),
            options=HERD_CATEGORIES,
            format_func=t,
            index=0 if recipe_type == "Fattening" else 1,
        )
    with rc4:
        weight_tier_val = st.selectbox(
            t("p5_weight_tier"),
            options=FATTENING_TIERS,
            format_func=t,
            index=1 if recipe_type == "Fattening" else 3,
        )

    with st.form("save_monthly_ration_plan_form"):
        f1, f2, f3 = st.columns(3)
        with f1:
            rough_kg_head = st.number_input(
                t("p5_rough_kg_head"),
                min_value=0.0,
                step=0.05,
                value=1.200,
            )
        with f2:
            dry_kg_head = st.number_input(
                t("p5_dry_kg_head"),
                min_value=0.0,
                step=0.05,
                value=0.500,
            )
        with f3:
            plan_notes = st.text_input(t("p5_notes"), value="")

        st.markdown(f"#### {t('p5_alloc_subhdr')}")
        alloc_entries = {}
        mode_options = ["NONE", "PCT_OF_ROUGH", "KG_PER_HEAD"]
        cols = st.columns(4)
        for idx, ing_n in enumerate(inv_items_list):
            with cols[idx % 4]:
                default_mode = (
                    "PCT_OF_ROUGH"
                    if (
                        recipe_type == "Fattening"
                        and ing_group_lookup.get(ing_n) == "Rough Food"
                    )
                    else "KG_PER_HEAD"
                )
                ing_disp = format_ingredient_label(ing_n)
                mode_sel = st.selectbox(
                    f"{ing_disp} - {t('p5_mode_suffix')}",
                    options=mode_options,
                    index=mode_options.index(default_mode),
                    format_func=t,
                    key=f"mode_{ing_n}",
                )
                val_inp = st.number_input(
                    f"{ing_disp} {t('p5_val_suffix')}",
                    min_value=0.0,
                    step=0.05,
                    value=0.0,
                    key=f"val_{ing_n}",
                )
                alloc_entries[ing_n] = (mode_sel, float(val_inp))

        if st.form_submit_button(t("p5_save_plan_btn"), type="primary"):
            rough_pct_sum = sum(
                v for m, v in alloc_entries.values() if m == "PCT_OF_ROUGH"
            )
            if (
                recipe_type == "Fattening"
                and rough_kg_head > 0
                and abs(rough_pct_sum - 100.0) > 0.01
            ):
                st.error(f"{t('p5_pct_err')} ({rough_pct_sum:.2f}%)")
            else:
                try:
                    db.execute_custom_query(
                        """
                        INSERT INTO public.monthly_ration_plans (
                            schedule_month, recipe_type, category, weight_tier,
                            rough_food_kg_head, dry_food_kg_head, notes
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (schedule_month, category, weight_tier)
                        DO UPDATE SET
                            recipe_type = EXCLUDED.recipe_type,
                            rough_food_kg_head = EXCLUDED.rough_food_kg_head,
                            dry_food_kg_head = EXCLUDED.dry_food_kg_head,
                            notes = EXCLUDED.notes;
                        """,
                        (
                            sched_month,
                            recipe_type,
                            category_val,
                            weight_tier_val,
                            float(rough_kg_head),
                            float(dry_kg_head),
                            plan_notes.strip(),
                        ),
                        is_select=False,
                    )
                    plan_df = db.execute_custom_query(
                        """
                        SELECT plan_id FROM public.monthly_ration_plans
                        WHERE schedule_month = %s AND category = %s AND weight_tier = %s;
                        """,
                        (sched_month, category_val, weight_tier_val),
                        is_select=True,
                    )
                    if isinstance(plan_df, pd.DataFrame) and not plan_df.empty:
                        pid = int(plan_df.iloc[0]["plan_id"])
                        db.execute_custom_query(
                            "DELETE FROM public.monthly_ration_items WHERE plan_id = %s;",
                            (pid,),
                            is_select=False,
                        )
                        for ing_n, (m_sel, v_num) in alloc_entries.items():
                            if m_sel != "NONE" and v_num > 0 and ing_n in ing_id_lookup:
                                db.execute_custom_query(
                                    """
                                    INSERT INTO public.monthly_ration_items (plan_id, ingredient_id, allocation_mode, allocation_val)
                                    VALUES (%s, %s, %s, %s);
                                    """,
                                    (pid, ing_id_lookup[ing_n], m_sel, float(v_num)),
                                    is_select=False,
                                )
                    refresh_feed_cache_and_rerun()
                except Exception as e:
                    st.error(f"Database Error: {e}")

    if df_plans is not None and not df_plans.empty:
        st.markdown("---")
        st.subheader(t("p5_saved_plans_hdr"))
        disp_plans = df_plans.copy()
        if "recipe_type" in disp_plans.columns:
            disp_plans["recipe_type"] = disp_plans["recipe_type"].apply(t)
        if "category" in disp_plans.columns:
            disp_plans["category"] = disp_plans["category"].apply(t)
        if "weight_tier" in disp_plans.columns:
            disp_plans["weight_tier"] = disp_plans["weight_tier"].apply(t)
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

        # ---------------------------------------------------
        # 🔁 BUILT-IN MONTH CLONER (DYNAMIC LIVE HEADCOUNTS)
        # ---------------------------------------------------
        st.markdown("---")
        st.subheader(
            tr(
                "🔁 Clone Plans to New Month (Dynamic Live Headcounts)",
                "🔁 نسخ الخطط إلى شهر جديد (مع تحديث أعداد القطيع الحية تلقائياً)",
            )
        )
        st.caption(
            tr(
                "Copies all per-head ration recipes and ingredient rows from a source month into a target month, automatically stamping today's live ration-eligible headcount (excluding 0–2 month small lambs where age_days <= 61) into each plan's note.",
                "ينسخ جميع وصفات العلائق ومكوناتها من شهر مصدر إلى شهر مستهدف، مع تسجيل عدد الرؤوس الحية المشمولة بالعليقة تلقائياً (باستثناء صغار 0–2 شهر أي age_days <= 61) في ملاحظات كل خطة.",
            )
        )
        existing_months = sorted(
            df_plans["schedule_month"].dropna().astype(str).unique().tolist(),
            reverse=True,
        )
        clone_target_opts = sorted(
            set(month_options + ["2026-12", "2027-01", "2027-02", "2027-03"])
        )
        cl1, cl2, cl3 = st.columns([2, 2, 2])
        with cl1:
            src_month = st.selectbox(
                tr("Source Month", "الشهر المصدر"),
                options=existing_months,
                index=0,
                key="p5_clone_src_month",
            )
        with cl2:
            def_tgt_idx = (
                clone_target_opts.index("2027-01")
                if "2027-01" in clone_target_opts
                else 0
            )
            tgt_month = st.selectbox(
                tr("Target Month", "الشهر المستهدف"),
                options=clone_target_opts,
                index=def_tgt_idx,
                key="p5_clone_tgt_month",
            )
        with cl3:
            clone_ref_date = st.date_input(
                tr("Headcount As-Of Date", "تاريخ احتساب أعداد القطيع"),
                value=date.today(),
                key="p5_clone_ref_date",
            )

        src_plans_df = df_plans[df_plans["schedule_month"].astype(str) == str(src_month)].copy()
        clone_live_counts = compute_live_ration_eligible_counts(
            df_herd, ref_date=clone_ref_date
        )

        if not src_plans_df.empty:
            prev_rows = []
            for _, sr in src_plans_df.iterrows():
                c_norm = normalize_category(sr.get("category", ""))
                live_h = clone_live_counts.get(c_norm, 0)
                excl_txt = (
                    " (excl. 0-2m)"
                    if c_norm in ("(Small) (Female)", "(Small) (Male)")
                    else ""
                )
                prev_rows.append(
                    {
                        "source_plan_id": int(sr["plan_id"]),
                        "category": c_norm,
                        "weight_tier": str(sr["weight_tier"]),
                        "live_heads": live_h,
                        "target_note": f"Cloned from {src_month} | {tgt_month} live: {live_h}h{excl_txt} | 30d+3d buffer",
                    }
                )
            st.dataframe(pd.DataFrame(prev_rows), width="stretch", hide_index=True)

            if st.button(
                tr(
                    f"🚀 Clone {len(src_plans_df)} Plan(s): {src_month} → {tgt_month}",
                    f"🚀 نسخ {len(src_plans_df)} خطة: {src_month} ← {tgt_month}",
                ),
                type="primary",
                key="p5_clone_execute_btn",
                disabled=(str(src_month) == str(tgt_month)),
            ):
                if str(src_month) == str(tgt_month):
                    st.warning(
                        tr(
                            "Source and Target months must be different.",
                            "يجب أن يكون الشهر المصدر والشهر المستهدف مختلفين.",
                        )
                    )
                else:
                    try:
                        cloned_count = 0
                        for _, sr in src_plans_df.iterrows():
                            src_pid = int(sr["plan_id"])
                            c_norm = normalize_category(sr.get("category", ""))
                            live_h = clone_live_counts.get(c_norm, 0)
                            excl_txt = (
                                " (excl. 0-2m)"
                                if c_norm in ("(Small) (Female)", "(Small) (Male)")
                                else ""
                            )
                            new_note = f"Cloned from {src_month} | {tgt_month} live: {live_h}h{excl_txt} | 30d+3d buffer"

                            db.execute_custom_query(
                                """
                                INSERT INTO public.monthly_ration_plans (
                                    schedule_month, recipe_type, category, weight_tier,
                                    rough_food_kg_head, dry_food_kg_head, notes
                                )
                                VALUES (%s, %s, %s, %s, %s, %s, %s)
                                ON CONFLICT (schedule_month, category, weight_tier)
                                DO UPDATE SET
                                    recipe_type = EXCLUDED.recipe_type,
                                    rough_food_kg_head = EXCLUDED.rough_food_kg_head,
                                    dry_food_kg_head = EXCLUDED.dry_food_kg_head,
                                    notes = EXCLUDED.notes;
                                """,
                                (
                                    str(tgt_month),
                                    str(sr["recipe_type"]),
                                    str(sr["category"]),
                                    str(sr["weight_tier"]),
                                    float(sr["rough_food_kg_head"] or 0.0),
                                    float(sr["dry_food_kg_head"] or 0.0),
                                    new_note,
                                ),
                                is_select=False,
                            )

                            tgt_df = db.execute_custom_query(
                                """
                                SELECT plan_id FROM public.monthly_ration_plans
                                WHERE schedule_month = %s AND category = %s AND weight_tier = %s;
                                """,
                                (
                                    str(tgt_month),
                                    str(sr["category"]),
                                    str(sr["weight_tier"]),
                                ),
                                is_select=True,
                            )
                            if isinstance(tgt_df, pd.DataFrame) and not tgt_df.empty:
                                tgt_pid = int(tgt_df.iloc[0]["plan_id"])
                                db.execute_custom_query(
                                    "DELETE FROM public.monthly_ration_items WHERE plan_id = %s;",
                                    (tgt_pid,),
                                    is_select=False,
                                )
                                src_items = db.fetch_ration_plan_items(src_pid)
                                if src_items is not None and not src_items.empty:
                                    for _, si in src_items.iterrows():
                                        db.execute_custom_query(
                                            """
                                            INSERT INTO public.monthly_ration_items (
                                                plan_id, ingredient_id, allocation_mode, allocation_val
                                            )
                                            VALUES (%s, %s, %s, %s);
                                            """,
                                            (
                                                tgt_pid,
                                                int(si["ingredient_id"]),
                                                str(si["allocation_mode"]),
                                                float(si["allocation_val"]),
                                            ),
                                            is_select=False,
                                        )
                                cloned_count += 1

                        st.success(
                            tr(
                                f"Cloned {cloned_count} plan(s) from {src_month} to {tgt_month} with live headcount notes.",
                                f"تم نسخ {cloned_count} خطة من {src_month} إلى {tgt_month} مع تحديث ملاحظات الأعداد الحية.",
                            )
                        )
                        refresh_feed_cache_and_rerun()
                    except Exception as e:
                        st.error(f"Database Error: {e}")

with t_with:
    st.subheader(t("p5_withdraw_hdr"))
    if df_plans is None or df_plans.empty:
        st.info(t("p5_no_plans"))
    else:
        plan_labels = {
            (
                f"#{int(r['plan_id'])} | {r['schedule_month']} | "
                f"{t(str(r['category']))} ({t(str(r['weight_tier']))})"
            ): r.to_dict()
            for _, r in df_plans.iterrows()
        }
        sel_plan_lbl = st.selectbox(
            t("p5_select_plan"),
            options=list(plan_labels.keys()),
        )
        chosen_plan = plan_labels[sel_plan_lbl]
        chosen_cat_norm = normalize_category(chosen_plan.get("category", ""))
        default_with_heads = max(1, live_eligible_counts.get(chosen_cat_norm, 20))

        wc1, wc2, wc3 = st.columns(3)
        with wc1:
            heads_cnt = st.number_input(
                t("p5_head_count"),
                min_value=1,
                step=1,
                value=default_with_heads,
                key=f"p5_with_heads_{int(chosen_plan['plan_id'])}",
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
                lambda x: round(stock_lookup.get(x, 0.0), 2)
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
                t("p5_post_withdrawal_btn"),
                type="primary",
                disabled=not can_post,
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

with t_adv:
    st.subheader(
        tr(
            "💡 Ration Advisor & Actual Purchase Price Sync",
            "💡 مستشار العلائق ومزامنة أسعار الشراء الفعلية",
        )
    )
    st.caption(
        tr(
            "Reconciles actual feed purchases from inventory_logs (excluding STOCKTAKE_ADJ) and cleaned GL 5010 receipts to sync weighted-average unit prices and draft monthly ration plans.",
            "يطابق مشتريات الأعلاف الفعلية من سجل المخزون (باستثناء تسويات الجرد STOCKTAKE_ADJ) وفواتير حساب 5010 لمزامنة متوسط الأسعار المرجح واقتراح خطط العلائق الشهرية.",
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

    df_pur_sum, _ = build_actual_purchase_intelligence(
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
        st.markdown(
            f"#### 📊 {tr('1. Actual Ingredient Purchase & Unit Cost Intelligence', '1. تحليل المشتريات الفعلية وتكلفة الوحدة لكل مكون')}"
        )
        disp_pur = df_pur_sum.copy()
        disp_pur["Ingredient"] = disp_pur["master_name"].apply(format_ingredient_label)
        if not is_arabic:
            show_pur = disp_pur[
                [
                    "Ingredient",
                    "deliveries",
                    "total_purchased_kg",
                    "priced_kg",
                    "weighted_avg_price",
                    "latest_price",
                    "min_price",
                    "max_price",
                    "current_master_cost",
                    "current_stock_kg",
                    "purchase_mix_pct",
                ]
            ].rename(
                columns={
                    "deliveries": "Receipts",
                    "total_purchased_kg": "Purchased (kg)",
                    "priced_kg": "Priced Vol (kg)",
                    "weighted_avg_price": "Weighted Avg (EGP/kg)",
                    "latest_price": "Latest Price (EGP/kg)",
                    "min_price": "Min (EGP/kg)",
                    "max_price": "Max (EGP/kg)",
                    "current_master_cost": "Master Cost (EGP/kg)",
                    "current_stock_kg": "Current Stock (kg)",
                    "purchase_mix_pct": "Purchase Share (%)",
                }
            )
        else:
            show_pur = disp_pur[
                [
                    "Ingredient",
                    "deliveries",
                    "total_purchased_kg",
                    "priced_kg",
                    "weighted_avg_price",
                    "latest_price",
                    "min_price",
                    "max_price",
                    "current_master_cost",
                    "current_stock_kg",
                    "purchase_mix_pct",
                ]
            ].rename(
                columns={
                    "deliveries": "عدد التوريدات",
                    "total_purchased_kg": "الكمية المشتراة (كجم)",
                    "priced_kg": "الكمية المسعرة (كجم)",
                    "weighted_avg_price": "المتوسط المرجح (ج.م./كجم)",
                    "latest_price": "أحدث سعر (ج.م./كجم)",
                    "min_price": "أقل سعر (ج.م./كجم)",
                    "max_price": "أعلى سعر (ج.م./كجم)",
                    "current_master_cost": "السعر المسجل حالياً (ج.م./كجم)",
                    "current_stock_kg": "المخزون الحالي (كجم)",
                    "purchase_mix_pct": "نسبة الشراء (%)",
                }
            )
        st.dataframe(show_pur, width="stretch", hide_index=True)

        if st.button(
            tr(
                f"🔄 Sync Master Unit Costs ({price_basis})",
                f"🔄 مزامنة أسعار المكونات الأساسية ({'المتوسط المرجح' if price_basis == 'Weighted Average Price' else 'أحدث سعر'})",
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
                    st.success(
                        tr(
                            f"Updated {updated_cnt} ingredient unit cost(s) in feed_ingredients & inventory.",
                            f"تم تحديث تكلفة الوحدة لعدد {updated_cnt} من المكونات العلفية بنجاح.",
                        )
                    )
                    refresh_feed_cache_and_rerun()
                else:
                    st.warning(
                        tr(
                            "No matched master ingredients had valid priced receipts to update.",
                            "لا توجد مكونات مطابقة ذات أسعار صالحة للتحديث.",
                        )
                    )
            except Exception as e:
                st.error(f"Database Error: {e}")

        # --- Section 2: Purchase-Driven Monthly Ration Plan Draft ---
        st.markdown("---")
        st.markdown(
            f"#### 📝 {tr('2. Draft Monthly Ration Plan from Purchase History', '2. إعداد مسودة خطة عليقة شهرية من واقع المشتريات')}"
        )

        excluded_statuses = {
            "Died",
            "Slaughtered",
            "Sold",
            "Zakate",
            "Donate",
            "LostTag#",
        }
        latest_w_map: Dict[str, float] = {}
        if df_weights is not None and not df_weights.empty:
            w_col = next(
                (
                    c
                    for c in ["weight", "weight_kg", "current_weight", "live_weight"]
                    if c in df_weights.columns
                ),
                None,
            )
            t_col = next(
                (
                    c
                    for c in ["tag_no", "tag_id", "tag", "animal_id"]
                    if c in df_weights.columns
                ),
                None,
            )
            d_col = next(
                (
                    c
                    for c in ["date", "log_date", "weigh_date"]
                    if c in df_weights.columns
                ),
                None,
            )
            if w_col and t_col:
                wl = df_weights.copy()
                wl["_nt"] = wl[t_col].apply(_norm_tag)
                wl["_wn"] = pd.to_numeric(wl[w_col], errors="coerce")
                wl = wl[(wl["_nt"] != "") & (wl["_wn"] > 0)].copy()
                if not wl.empty:
                    if d_col:
                        wl["_dt"] = pd.to_datetime(wl[d_col], errors="coerce")
                        wl = wl.sort_values("_dt").groupby("_nt", as_index=False).last()
                    else:
                        wl = wl.groupby("_nt", as_index=False).last()
                    latest_w_map = dict(zip(wl["_nt"], wl["_wn"]))

        active_cohort_heads: Dict[Tuple[str, str], int] = {}
        if df_herd is not None and not df_herd.empty:
            act_h = df_herd.copy()
            if "status" in act_h.columns:
                act_h = act_h[
                    ~act_h["status"]
                    .fillna("")
                    .astype(str)
                    .str.strip()
                    .isin(excluded_statuses)
                ].copy()
            tag_c = next(
                (c for c in ["tag_no", "tag_id", "tag"] if c in act_h.columns), None
            )
            for _, hr in act_h.iterrows():
                ncat = normalize_category(hr.get("category", ""))
                if not ncat:
                    continue
                if ncat in ("(Small) (Female)", "(Small) (Male)") and is_under_two_months(
                    hr.get("birth_date")
                ):
                    continue
                if ncat == "Fattening":
                    nt = _norm_tag(hr.get(tag_c)) if tag_c else ""
                    tier_k = classify_fattening_tier(latest_w_map.get(nt))
                else:
                    tier_k = "ALL"
                active_cohort_heads[(ncat, tier_k)] = (
                    active_cohort_heads.get((ncat, tier_k), 0) + 1
                )

        dc1, dc2, dc3, dc4 = st.columns(4)
        with dc1:
            adv_month = st.selectbox(
                t("p5_sched_month"),
                options=month_options,
                index=default_month_idx,
                key="p5_adv_month",
            )
        with dc2:
            adv_recipe_type = st.selectbox(
                t("p5_recipe_type"),
                options=RECIPE_TYPES,
                format_func=t,
                key="p5_adv_recipe_type",
            )
        with dc3:
            adv_category = st.selectbox(
                t("p5_category"),
                options=HERD_CATEGORIES,
                format_func=t,
                index=0 if adv_recipe_type == "Fattening" else 1,
                key="p5_adv_category",
            )
        with dc4:
            adv_tier = st.selectbox(
                t("p5_weight_tier"),
                options=FATTENING_TIERS,
                format_func=t,
                index=1 if adv_recipe_type == "Fattening" else 3,
                key="p5_adv_tier",
            )

        cohort_heads = active_cohort_heads.get((adv_category, adv_tier), 0)
        if cohort_heads == 0 and adv_category == "Fattening" and adv_tier == "ALL":
            cohort_heads = sum(
                cnt
                for (cat_k, _), cnt in active_cohort_heads.items()
                if cat_k == "Fattening"
            )

        sug_rough, sug_dry, df_draft = draft_ration_from_purchases(
            df_purchase_summary=df_pur_sum,
            master_names=inv_items_list,
            ing_group_lookup=ing_group_lookup,
            ing_cost_lookup=ing_cost_lookup,
            recipe_type_sel=adv_recipe_type,
            category_sel=adv_category,
            weight_tier_sel=adv_tier,
        )

        adj1, adj2, adj3 = st.columns(3)
        with adj1:
            final_rough_kg = st.number_input(
                tr(
                    "Suggested Roughage (kg/head/day)",
                    "العلف الخشن المقترح (كجم/رأس/يوم)",
                ),
                min_value=0.0,
                step=0.05,
                value=float(sug_rough),
                key="p5_adv_rough_inp",
            )
        with adj2:
            final_dry_kg = st.number_input(
                tr(
                    "Suggested Concentrate (kg/head/day)",
                    "العلف المركز المقترح (كجم/رأس/يوم)",
                ),
                min_value=0.0,
                step=0.05,
                value=float(sug_dry),
                key="p5_adv_dry_inp",
            )
        with adj3:
            adv_notes = st.text_input(
                t("p5_notes"),
                value=f"Drafted from actual purchase mix ({sel_lookback_lbl})",
                key="p5_adv_notes",
            )

        if not df_draft.empty:
            for idx_d, dr in df_draft.iterrows():
                if dr["allocation_mode"] == "PCT_OF_ROUGH":
                    k_day = round(
                        final_rough_kg * (float(dr["allocation_val"]) / 100.0), 3
                    )
                    df_draft.at[idx_d, "kg_per_head_day"] = k_day
                    df_draft.at[idx_d, "daily_cost_egp"] = round(
                        k_day * float(dr["unit_cost_egp"]), 3
                    )
                elif (
                    dr["allocation_mode"] == "KG_PER_HEAD"
                    and sug_rough > 0
                    and dr["feeding_group"] == "Rough Food"
                ):
                    scale_r = final_rough_kg / sug_rough
                    new_v = round(float(dr["allocation_val"]) * scale_r, 3)
                    df_draft.at[idx_d, "allocation_val"] = new_v
                    df_draft.at[idx_d, "kg_per_head_day"] = new_v
                    df_draft.at[idx_d, "daily_cost_egp"] = round(
                        new_v * float(dr["unit_cost_egp"]), 3
                    )
                elif (
                    dr["allocation_mode"] == "KG_PER_HEAD"
                    and sug_dry > 0
                    and dr["feeding_group"] != "Rough Food"
                ):
                    scale_d = final_dry_kg / sug_dry
                    new_v = round(float(dr["allocation_val"]) * scale_d, 3)
                    df_draft.at[idx_d, "allocation_val"] = new_v
                    df_draft.at[idx_d, "kg_per_head_day"] = new_v
                    df_draft.at[idx_d, "daily_cost_egp"] = round(
                        new_v * float(dr["unit_cost_egp"]), 3
                    )

            df_draft["30d_cohort_kg"] = (
                df_draft["kg_per_head_day"] * max(cohort_heads, 1) * 30
            ).round(1)
            df_draft["stock_kg"] = df_draft["ingredient_name"].map(
                lambda x: round(stock_lookup.get(x, 0.0), 1)
            )
            df_draft["stock_days_cover"] = df_draft.apply(
                lambda r: (
                    round(
                        r["stock_kg"] / (r["kg_per_head_day"] * max(cohort_heads, 1)), 1
                    )
                    if r["kg_per_head_day"] > 0 and cohort_heads > 0
                    else None
                ),
                axis=1,
            )

            tot_daily_kg_head = float(df_draft["kg_per_head_day"].sum())
            tot_daily_cost_head = float(df_draft["daily_cost_egp"].sum())
            tot_30d_demand = float(df_draft["30d_cohort_kg"].sum())

            k1, k2, k3, k4 = st.columns(4)
            k1.metric(
                tr("Active Cohort Heads", "عدد رؤوس الفئة النشطة"),
                f"{cohort_heads} {tr('head', 'رأس')}",
            )
            k2.metric(
                tr("Draft Daily Intake / Head", "الكمية اليومية المقترحة / رأس"),
                f"{tot_daily_kg_head:,.3f} {tr('kg', 'كجم')}",
            )
            k3.metric(
                tr("Draft Daily Cost / Head", "التكلفة اليومية المقترحة / رأس"),
                f"{tot_daily_cost_head:,.2f} {tr('EGP', 'ج.م.')}",
            )
            k4.metric(
                tr("30-Day Cohort Demand", "احتياج الفئة لـ 30 يوماً"),
                f"{tot_30d_demand:,.1f} {tr('kg', 'كجم')}",
            )

            disp_draft = df_draft.copy()
            disp_draft["Ingredient"] = disp_draft["ingredient_name"].apply(
                format_ingredient_label
            )
            disp_draft["Group"] = disp_draft["feeding_group"].apply(t)
            disp_draft["Mode"] = disp_draft["allocation_mode"].apply(t)
            if not is_arabic:
                show_draft = disp_draft[
                    [
                        "Ingredient",
                        "Group",
                        "Mode",
                        "allocation_val",
                        "kg_per_head_day",
                        "unit_cost_egp",
                        "daily_cost_egp",
                        "30d_cohort_kg",
                        "stock_kg",
                        "stock_days_cover",
                    ]
                ].rename(
                    columns={
                        "allocation_val": "Allocation Val",
                        "kg_per_head_day": "Daily kg/head",
                        "unit_cost_egp": "Unit Cost (EGP/kg)",
                        "daily_cost_egp": "Daily Cost/head (EGP)",
                        "30d_cohort_kg": "30-Day Demand (kg)",
                        "stock_kg": "Warehouse Stock (kg)",
                        "stock_days_cover": "Stock Cover (Days)",
                    }
                )
            else:
                show_draft = disp_draft[
                    [
                        "Ingredient",
                        "Group",
                        "Mode",
                        "allocation_val",
                        "kg_per_head_day",
                        "unit_cost_egp",
                        "daily_cost_egp",
                        "30d_cohort_kg",
                        "stock_kg",
                        "stock_days_cover",
                    ]
                ].rename(
                    columns={
                        "Ingredient": "المكون العلفي",
                        "Group": "المجموعة",
                        "Mode": "نظام التوزيع",
                        "allocation_val": "قيمة التوزيع",
                        "kg_per_head_day": "كجم / رأس / يوم",
                        "unit_cost_egp": "سعر الكجم (ج.م.)",
                        "daily_cost_egp": "التكلفة اليومية / رأس (ج.م.)",
                        "30d_cohort_kg": "احتياج 30 يوم (كجم)",
                        "stock_kg": "المخزون الحالي (كجم)",
                        "stock_days_cover": "كفاية المخزون (يوم)",
                    }
                )
            st.dataframe(show_draft, width="stretch", hide_index=True)

            if st.button(
                tr(
                    "✅ Save Suggested Plan to Monthly Ration Plans",
                    "✅ اعتماد وحفظ الخطة المقترحة في خطط العلائق الشهرية",
                ),
                type="primary",
                key="p5_adv_save_plan_btn",
            ):
                rough_pct_sum = float(
                    df_draft.loc[
                        df_draft["allocation_mode"] == "PCT_OF_ROUGH", "allocation_val"
                    ].sum()
                )
                if (
                    adv_recipe_type == "Fattening"
                    and final_rough_kg > 0
                    and abs(rough_pct_sum - 100.0) > 0.05
                ):
                    st.error(f"{t('p5_pct_err')} ({rough_pct_sum:.2f}%)")
                else:
                    try:
                        db.execute_custom_query(
                            """
                            INSERT INTO public.monthly_ration_plans (
                                schedule_month, recipe_type, category, weight_tier,
                                rough_food_kg_head, dry_food_kg_head, notes
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (schedule_month, category, weight_tier)
                            DO UPDATE SET
                                recipe_type = EXCLUDED.recipe_type,
                                rough_food_kg_head = EXCLUDED.rough_food_kg_head,
                                dry_food_kg_head = EXCLUDED.dry_food_kg_head,
                                notes = EXCLUDED.notes;
                            """,
                            (
                                adv_month,
                                adv_recipe_type,
                                adv_category,
                                adv_tier,
                                float(final_rough_kg),
                                float(final_dry_kg),
                                adv_notes.strip(),
                            ),
                            is_select=False,
                        )
                        st.success(
                            tr(
                                "Suggested plan saved successfully.",
                                "تم حفظ الخطة المقترحة بنجاح.",
                            )
                        )
                    except Exception as e:
                        st.error(
                            tr(
                                "Failed to save the suggested plan: " + str(e),
                                "فشل حفظ الخطة المقترحة: " + str(e),
                            )
                        )