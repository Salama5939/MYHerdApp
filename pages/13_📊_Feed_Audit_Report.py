from datetime import date, timedelta
import os
import re
import sys
from typing import Dict, List, Optional, Tuple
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
    st.set_page_config(page_title="Feed Audit", page_icon="📊", layout="wide")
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


def fmt_kg(val: float, decimals: int = 1) -> str:
    unit = "كجم" if is_arabic else "kg"
    return f"{val:,.{decimals}f} {unit}"


def fmt_head(cnt: int) -> str:
    unit = "رأس" if is_arabic else "head"
    return f"{cnt} {unit}"


def fmt_money(
    val: float, currency: str, decimals: int = 2, signed: bool = False
) -> str:
    curr_disp = (
        "ج.م."
        if (is_arabic and currency.strip().upper() in ("EGP", "LE", "ج.م"))
        else currency.strip()
    )
    num_str = f"{val:+,.{decimals}f}" if signed else f"{val:,.{decimals}f}"
    return f"{num_str} {curr_disp}".strip()


def clean_item_name(val: str) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()


def _norm_tag(val) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    s = str(val).strip()
    if s.endswith(".0"):
        s = s[:-2]
    s_clean = s.lstrip("0")
    return s_clean if s_clean else "0"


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


def format_category_label(cat_str: str) -> str:
    ar_fallback = {
        "Fattening": "تسمين",
        "Ewes": "نعاج",
        "Pregnant": "حامل",
        "Permanent Sire": "كبش فحل",
        "(Small) (Female)": "صغير - أنثى",
        "(Small) (Male)": "صغير - ذكر",
    }
    if not is_arabic:
        return cat_str
    translated = t(cat_str)
    if translated and translated != cat_str:
        return translated
    return ar_fallback.get(cat_str, cat_str)


def format_tier_label(tier_str: str) -> str:
    ar_tier = {
        "ALL": "الكل",
        "< 30 kg": "أقل من 30 كجم",
        "30-45 kg": "30 - 45 كجم",
        "> 45 kg": "أكثر من 45 كجم",
    }
    if not is_arabic:
        return tier_str
    translated = t(tier_str)
    if translated and translated != tier_str:
        return translated
    return ar_tier.get(tier_str, tier_str)


def format_ingredient_label(item_name: str) -> str:
    ar_ing = {
        "Corn": "ذرة صفراء مجروشة",
        "Wheat": "قمح مجروش",
        "Soybeans": "فول صويا",
        "Soybean": "فول صويا",
        "Radda": "ردة",
        "Barseem Hegazy": "برسيم حجازي",
        "Barseem Heghaz": "برسيم حجازي",
        "Bean Hay": "تبن / دريس بقولي",
        "Hay Bean": "تبن / دريس بقولي",
        "Barley": "شعير",
    }
    if not is_arabic:
        return item_name
    translated = t(item_name)
    if translated and translated != item_name:
        return translated
    return ar_ing.get(item_name, item_name)


def classify_fattening_tier(weight_kg: Optional[float]) -> str:
    if weight_kg is None or pd.isna(weight_kg) or weight_kg <= 0:
        return "30-45 kg"
    if weight_kg < 30.0:
        return "< 30 kg"
    if weight_kg <= 45.0:
        return "30-45 kg"
    return "> 45 kg"


def split_period_by_month(start_dt: date, end_dt: date) -> List[Tuple[str, int]]:
    """Splits [start_dt, end_dt] inclusive into (YYYY-MM, active_days) slices."""
    slices: List[Tuple[str, int]] = []
    cur = start_dt
    while cur <= end_dt:
        if cur.month == 12:
            next_month_first = date(cur.year + 1, 1, 1)
        else:
            next_month_first = date(cur.year, cur.month + 1, 1)
        slice_end = min(end_dt, next_month_first - timedelta(days=1))
        days_in_slice = (slice_end - cur).days + 1
        slices.append((f"{cur.year:04d}-{cur.month:02d}", days_in_slice))
        cur = next_month_first
    return slices


def resolve_plan_for_cohort(
    df_plans: pd.DataFrame,
    target_month: str,
    category: str,
    weight_tier: str,
) -> Tuple[Optional[dict], str]:
    """
    Finds the best matching monthly_ration_plans row for (target_month, category, weight_tier).
    Returns (plan_dict_or_None, match_note).
    """
    if df_plans is None or df_plans.empty:
        return None, "No plans in DB"

    cat_df = df_plans[df_plans["_norm_cat"] == category].copy()
    if cat_df.empty:
        return None, f"No plan for category '{category}'"

    tier_candidates = [weight_tier]
    if "ALL" not in tier_candidates:
        tier_candidates.append("ALL")
    for fallback_t in ["30-45 kg", "< 30 kg", "> 45 kg"]:
        if fallback_t not in tier_candidates:
            tier_candidates.append(fallback_t)

    exact_m = cat_df[cat_df["schedule_month"] == target_month]
    if not exact_m.empty:
        for tc in tier_candidates:
            sub = exact_m[exact_m["weight_tier"] == tc]
            if not sub.empty:
                note = "Exact" if tc == weight_tier else f"Exact month, tier '{tc}'"
                return sub.iloc[0].to_dict(), note

    prior_m = cat_df[cat_df["schedule_month"] <= target_month].sort_values(
        "schedule_month", ascending=False
    )
    if not prior_m.empty:
        best_m = prior_m.iloc[0]["schedule_month"]
        sub_m = prior_m[prior_m["schedule_month"] == best_m]
        for tc in tier_candidates:
            sub = sub_m[sub_m["weight_tier"] == tc]
            if not sub.empty:
                return sub.iloc[0].to_dict(), f"Carried from {best_m} ({tc})"

    latest_m = cat_df.sort_values("schedule_month", ascending=True).iloc[0][
        "schedule_month"
    ]
    sub_f = cat_df[cat_df["schedule_month"] == latest_m]
    for tc in tier_candidates:
        sub = sub_f[sub_f["weight_tier"] == tc]
        if not sub.empty:
            return sub.iloc[0].to_dict(), f"Fallback to {latest_m} ({tc})"

    return None, "Unmatched"


# --- Compact Metric Styling ---
st.markdown(
    """
    <style>
        [data-testid="stMetricValue"] {
            font-size: 1.5rem !important;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.85rem !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=60)
def fetch_audit_data() -> (
    Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]
):
    df_tx = db.get_table_data("financial_transactions")
    if df_tx is not None and not df_tx.empty and "approved" in df_tx.columns:
        df_tx = df_tx[pd.to_numeric(df_tx["approved"], errors="coerce") == 1].copy()

    df_weights = db.get_table_data("weight_logs")
    df_herd = db.get_table_data("herd")
    df_ingredients = db.fetch_feed_ingredients()

    try:
        plans_res = db.execute_custom_query(
            "SELECT * FROM public.monthly_ration_plans ORDER BY schedule_month DESC, category, weight_tier;",
            is_select=True,
        )
        df_plans = plans_res if isinstance(plans_res, pd.DataFrame) else pd.DataFrame()
    except Exception:
        df_plans = pd.DataFrame()

    return df_tx, df_weights, df_herd, df_plans, df_ingredients


# --- Header & Standard Navigation Bar ---
st.title(
    t("feed_audit_title")
    or tr(
        "📊 Biological Feed Variance & Audit Report",
        "📊 تقرير تدقيق وانحراف الأعلاف البيولوجي",
    )
)
st.caption(
    tr(
        "Dynamically calculates expected feed consumption from Page 5 Monthly Ration Plans & Items and audits against approved GL 5010 feed expenses.",
        "يحسب الاستهلاك البيولوجي المتوقع ديناميكياً من خطط وبنود العلائق الشهرية (صفحة 5) ويطابقه مع مصروفات الأعلاف المعتمدة في الحساب 5010.",
    )
)

col_nav1, col_nav2, col_nav3 = st.columns([2, 5, 2])
with col_nav1:
    db.draw_home_button()
with col_nav3:
    if st.button(tr("🔄 Refresh Data", "🔄 تحديث البيانات"), width="stretch"):
        try:
            db.get_table_data.clear()
        except Exception:
            pass
        st.cache_data.clear()
        st.rerun()

# --- Sidebar Parameters ---
st.sidebar.header(tr("📋 Audit Parameters", "📋 إعدادات التدقيق"))
start_date = st.sidebar.date_input(
    tr("Start Date", "تاريخ البداية"),
    value=date(2026, 1, 1),
    key="p13_start_date",
)
end_date = st.sidebar.date_input(
    tr("End Date", "تاريخ النهاية"),
    value=date.today(),
    key="p13_end_date",
)

if start_date > end_date:
    st.error(
        tr(
            "Start Date must be on or before End Date.",
            "يجب أن يكون تاريخ البداية مساوياً لتاريخ النهاية أو أقدم منه.",
        )
    )
    st.stop()

days_diff = (end_date - start_date).days + 1
month_slices = split_period_by_month(start_date, end_date)
st.sidebar.info(
    f"{tr('📅 Active Period', '📅 الفترة المحددة')}: **{days_diff} {tr('days', 'يوم')}** ({len(month_slices)} {tr('month slice(s)', 'شهر/أشهر')})"
)

currency_label = st.sidebar.text_input(
    tr("Currency Code", "رمز العملة"),
    value="EGP",
    key="p13_currency",
)

# --- Load Live Data ---
df_tx, df_weights, df_herd, df_plans, df_ingredients = fetch_audit_data()

if df_plans is None or df_plans.empty:
    st.warning(
        tr(
            "No Monthly Ration Plans found in `public.monthly_ration_plans`. Please define ration plans in Page 5 (Feed Inventory Controller) first.",
            "لم يتم العثور على خطط علائق شهرية في جدول `monthly_ration_plans`. يرجى إعداد خطط العلائق في الصفحة 5 أولاً.",
        )
    )
    st.stop()

df_plans = df_plans.copy()
df_plans["schedule_month"] = df_plans["schedule_month"].astype(str).str.strip()
df_plans["_norm_cat"] = df_plans["category"].apply(normalize_category)
df_plans["weight_tier"] = df_plans["weight_tier"].astype(str).str.strip()

ing_cost_lookup: Dict[str, float] = {}
if df_ingredients is not None and not df_ingredients.empty:
    for _, ir in df_ingredients.iterrows():
        iname = clean_item_name(ir.get("ingredient_name", ""))
        if iname:
            ing_cost_lookup[iname] = float(
                pd.to_numeric(ir.get("unit_cost_egp", 0.0), errors="coerce") or 0.0
            )

# --- Active Herd & Weight Tier Mapping ---
excluded_statuses = {"Died", "Slaughtered", "Sold", "Zakate", "Donate", "LostTag#"}
latest_weight_map: Dict[str, float] = {}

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
        (c for c in ["date", "log_date", "weigh_date"] if c in df_weights.columns),
        None,
    )
    if w_col and t_col:
        wl = df_weights.copy()
        wl["_norm_tag"] = wl[t_col].apply(_norm_tag)
        wl["_w_num"] = pd.to_numeric(wl[w_col], errors="coerce")
        wl = wl[(wl["_norm_tag"] != "") & (wl["_w_num"] > 0)].copy()
        if not wl.empty:
            if d_col:
                wl["_dt"] = pd.to_datetime(wl[d_col], errors="coerce")
                wl = wl.sort_values("_dt").groupby("_norm_tag", as_index=False).last()
            else:
                wl = wl.groupby("_norm_tag", as_index=False).last()
            latest_weight_map = dict(zip(wl["_norm_tag"], wl["_w_num"]))

fat_head_count = 0
gen_head_count = 0
cohort_counts: Dict[Tuple[str, str], int] = {}

if df_herd is not None and not df_herd.empty:
    active = df_herd.copy()
    if "status" in active.columns:
        active = active[
            ~active["status"].fillna("").astype(str).str.strip().isin(excluded_statuses)
        ].copy()

    tag_col = next(
        (c for c in ["tag_no", "tag_id", "tag"] if c in active.columns), None
    )
    for _, hrow in active.iterrows():
        norm_cat = normalize_category(hrow.get("category", ""))
        if not norm_cat:
            continue
        if norm_cat == "Fattening":
            fat_head_count += 1
            nt = _norm_tag(hrow.get(tag_col)) if tag_col else ""
            w_val = latest_weight_map.get(nt)
            tier = classify_fattening_tier(w_val)
        else:
            gen_head_count += 1
            tier = "ALL"
        cohort_counts[(norm_cat, tier)] = cohort_counts.get((norm_cat, tier), 0) + 1

# --- Expand Dynamic Ration Plans Across Month Slices & Cohorts ---
plan_items_cache: Dict[int, pd.DataFrame] = {}
ing_agg: Dict[str, Dict[str, float]] = {}
cohort_audit_rows: List[dict] = []
unmatched_warnings: List[str] = []

for (cat_name, tier_name), heads_cnt in sorted(cohort_counts.items()):
    if heads_cnt <= 0:
        continue
    is_fat = cat_name == "Fattening"
    cat_disp = format_category_label(cat_name)
    tier_disp = format_tier_label(tier_name)

    for sched_m, slice_days in month_slices:
        plan_row, match_note = resolve_plan_for_cohort(
            df_plans, sched_m, cat_name, tier_name
        )
        if plan_row is None:
            if is_arabic:
                unmatched_warnings.append(
                    f"{sched_m} | {cat_disp} ({tier_disp}): {heads_cnt} رأس — لا توجد خطة للفئة '{cat_disp}'"
                )
            else:
                unmatched_warnings.append(
                    f"{sched_m} | {cat_name} ({tier_name}): {heads_cnt} head — {match_note}"
                )
            continue

        pid = int(plan_row["plan_id"])
        if pid not in plan_items_cache:
            plan_items_cache[pid] = db.fetch_ration_plan_items(pid)
        items_df = plan_items_cache[pid]

        exp_df = db.expand_plan_withdrawal_kg(plan_row, items_df, heads_cnt, slice_days)
        slice_kg = 0.0
        slice_egp = 0.0

        if exp_df is not None and not exp_df.empty:
            for _, er in exp_df.iterrows():
                ing_name = clean_item_name(er.get("ingredient_name", ""))
                qty_kg = float(
                    pd.to_numeric(er.get("total_withdrawal_kg", 0.0), errors="coerce")
                    or 0.0
                )
                if not ing_name or qty_kg <= 0:
                    continue
                unit_cost = ing_cost_lookup.get(ing_name, 0.0)
                est_cost = qty_kg * unit_cost
                slice_kg += qty_kg
                slice_egp += est_cost

                if ing_name not in ing_agg:
                    ing_agg[ing_name] = {
                        "fat_kg": 0.0,
                        "gen_kg": 0.0,
                        "total_kg": 0.0,
                        "est_cost": 0.0,
                    }
                if is_fat:
                    ing_agg[ing_name]["fat_kg"] += qty_kg
                else:
                    ing_agg[ing_name]["gen_kg"] += qty_kg
                ing_agg[ing_name]["total_kg"] += qty_kg
                ing_agg[ing_name]["est_cost"] += est_cost

        cohort_audit_rows.append(
            {
                "Month": sched_m,
                "Days": slice_days,
                "Category": cat_disp,
                "Weight Tier": tier_disp,
                "Heads": heads_cnt,
                "Plan ID": pid,
                "Plan Schedule": plan_row.get("schedule_month", ""),
                "Match Rule": match_note,
                "Expected Feed (kg)": round(slice_kg, 2),
                f"Standard Cost ({currency_label})": round(slice_egp, 2),
            }
        )

fat_total_period = sum(v["fat_kg"] for v in ing_agg.values())
gen_total_period = sum(v["gen_kg"] for v in ing_agg.values())
total_bio_kg = fat_total_period + gen_total_period
standard_expected_cost = sum(v["est_cost"] for v in ing_agg.values())
standard_cost_per_kg = (
    (standard_expected_cost / total_bio_kg) if total_bio_kg > 0 else 0.0
)

# --- GL 5010 Actual Feed Expenses ---
period_feed_spent = 0.0
total_spent_all = 0.0

if df_tx is not None and not df_tx.empty and "account_code" in df_tx.columns:
    gl = df_tx[df_tx["account_code"].astype(str).str.strip() == "5010"].copy()
    feed_keywords = [
        "feed",
        "corn",
        "wheat",
        "soy",
        "bran",
        "radda",
        "barseem",
        "hay",
        "bean",
        "additive",
        "barley",
        "ذرة",
        "برسيم",
        "تبن",
        "صويا",
        "ردة",
        "شعير",
        "علف",
    ]
    text_cols = [c for c in gl.columns if gl[c].dtype == object]
    if text_cols and not gl.empty:
        feed_mask = pd.Series(False, index=gl.index)
        for col in text_cols:
            feed_mask |= (
                gl[col]
                .astype(str)
                .str.lower()
                .str.contains("|".join(feed_keywords), na=False)
            )
        feed_tx = gl[feed_mask].copy() if feed_mask.sum() > 0 else gl.copy()
    else:
        feed_tx = gl.copy()

    if not feed_tx.empty and "amount" in feed_tx.columns:
        feed_tx["_amt"] = pd.to_numeric(feed_tx["amount"], errors="coerce").fillna(0.0)
        total_spent_all = float(feed_tx["_amt"].sum())
        if "date" in feed_tx.columns:
            feed_tx["_dt"] = pd.to_datetime(feed_tx["date"], errors="coerce").dt.date
            period_feed_spent = float(
                feed_tx.loc[
                    (feed_tx["_dt"] >= start_date) & (feed_tx["_dt"] <= end_date),
                    "_amt",
                ].sum()
            )
        else:
            period_feed_spent = total_spent_all

actual_avg_cost_kg = (period_feed_spent / total_bio_kg) if total_bio_kg > 0 else 0.0
cost_variance = period_feed_spent - standard_expected_cost

# --- 1. Head Count & Total Consumption Summary ---
st.markdown(
    f"### 📋 {tr('1. Active Head Count & Expected Feed Demand', '1. أعداد القطيع النشط والطلب المتوقع على الأعلاف')} ({days_diff} {tr('days', 'يوم')})"
)
c1, c2, c3, c4 = st.columns(4)
c1.metric(tr("Fattening Head Count", "عدد حيوانات التسمين"), fmt_head(fat_head_count))
c2.metric(tr("General Herd Head Count", "عدد القطيع العام"), fmt_head(gen_head_count))
c3.metric(
    tr("Fattening Total Feed (Plan)", "إجمالي علف التسمين (حسب الخطة)"),
    fmt_kg(fat_total_period, 1),
)
c4.metric(
    tr("General Herd Total Feed (Plan)", "إجمالي علف القطيع العام (حسب الخطة)"),
    fmt_kg(gen_total_period, 1),
)

if unmatched_warnings:
    if is_arabic:
        lines_html = "<br>".join(f"• {w}" for w in unmatched_warnings)
        st.markdown(
            f"""
            <div dir="rtl" style="
                background-color: #fff8e1;
                border-right: 4px solid #f59e0b;
                padding: 12px 16px;
                border-radius: 6px;
                color: #78350f;
                text-align: right;
                margin: 8px 0 14px 0;
            ">
                <div style="font-weight: 700; margin-bottom: 6px;">
                    ⚠️ بعض الفئات النشطة لا توجد لها خطة علائق مطابقة في جدول monthly_ration_plans:
                </div>
                <div style="font-size: 0.95rem; line-height: 1.7;">
                    {lines_html}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.warning(
            "⚠️ Some active cohorts had no matching ration plan in `monthly_ration_plans`:\n- "
            + "\n- ".join(unmatched_warnings)
        )

# --- 2. Average Daily Intake & Standard Cost per Head ---
st.markdown("---")
st.markdown(
    f"### 🐑 {tr('2. Average Daily Intake & Standard Ration Cost per Head', '2. متوسط الاستهلاك اليومي وتكلفة العليقة القياسية للرأس')}"
)
avg_fat_kg_day = (
    (fat_total_period / fat_head_count) / days_diff if fat_head_count > 0 else 0.0
)
avg_gen_kg_day = (
    (gen_total_period / gen_head_count) / days_diff if gen_head_count > 0 else 0.0
)

ac1, ac2, ac3, ac4 = st.columns(4)
ac1.metric(
    tr("Fattening Avg Intake / Day", "متوسط استهلاك التسمين / يوم"),
    fmt_kg(avg_fat_kg_day, 2),
)
ac2.metric(
    tr("Fattening Standard Cost / Day", "التكلفة القياسية للتسمين / يوم"),
    fmt_money(avg_fat_kg_day * standard_cost_per_kg, currency_label, 2),
)
ac3.metric(
    tr("General Herd Avg Intake / Day", "متوسط استهلاك القطيع / يوم"),
    fmt_kg(avg_gen_kg_day, 2),
)
ac4.metric(
    tr("General Herd Standard Cost / Day", "التكلفة القياسية للقطيع / يوم"),
    fmt_money(avg_gen_kg_day * standard_cost_per_kg, currency_label, 2),
)

# --- 3. Detailed Ingredient Breakdown & CSV Export ---
st.markdown("---")
st.markdown(
    f"### 🔬 {tr('3. Ingredient Consumption Breakdown (From Page 5 Plans)', '3. تفصيل استهلاك المكونات العلفية (من خطط صفحة 5)')}"
)

rows_report = []
for ing_name in sorted(ing_agg.keys()):
    vals = ing_agg[ing_name]
    disp_ing = format_ingredient_label(ing_name)
    unit_c = ing_cost_lookup.get(ing_name, 0.0)
    if not is_arabic:
        rows_report.append(
            {
                "Ingredient": disp_ing,
                "Fattening (kg)": round(vals["fat_kg"], 2),
                "General Herd (kg)": round(vals["gen_kg"], 2),
                "Total Plan Demand (kg)": round(vals["total_kg"], 2),
                f"Unit Cost ({currency_label}/kg)": round(unit_c, 3),
                f"Standard Ration Cost ({currency_label})": round(vals["est_cost"], 2),
            }
        )
    else:
        rows_report.append(
            {
                "المكون العلفي": disp_ing,
                "التسمين (كجم)": round(vals["fat_kg"], 2),
                "القطيع العام (كجم)": round(vals["gen_kg"], 2),
                "إجمالي طلب الخطة (كجم)": round(vals["total_kg"], 2),
                "سعر الوحدة (ج.م./كجم)": round(unit_c, 3),
                "التكلفة القياسية (ج.م.)": round(vals["est_cost"], 2),
            }
        )

df_report = pd.DataFrame(rows_report)
st.dataframe(df_report, width="stretch", hide_index=True)

if not df_report.empty:
    csv_bytes = df_report.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label=tr(
            "⬇️ Download Ingredient Audit (CSV)", "⬇️ تحميل جدول تدقيق المكونات (CSV)"
        ),
        data=csv_bytes,
        file_name="feed_audit_ingredients_report.csv",
        mime="text/csv",
    )

# --- 4. Visual Ingredient Comparison ---
st.markdown("---")
st.markdown(
    f"### 📈 {tr('4. Visual Ingredient Comparison', '4. مقارنة مرئية للمكونات')}"
)
if not df_report.empty:
    if not is_arabic:
        fig = px.bar(
            df_report,
            x="Ingredient",
            y=["Fattening (kg)", "General Herd (kg)"],
            barmode="stack",
            title="Expected Ingredient Demand by Herd Group (kg)",
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
    else:
        fig = px.bar(
            df_report,
            x="المكون العلفي",
            y=["التسمين (كجم)", "القطيع العام (كجم)"],
            barmode="stack",
            title="الطلب المتوقع على المكونات حسب فئة القطيع (كجم)",
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
    st.plotly_chart(fig, use_container_width=True)

# --- 5. Financial Ledger & Variance Audit (GL 5010 vs. Ration Plan Standard) ---
st.markdown("---")
st.markdown(
    f"### ⚖️ {tr('5. Financial Ledger & Variance Audit (GL 5010 vs. Ration Plans)', '5. التدقيق المالي وانحراف المصروفات (حساب 5010 مقابل خطط العلائق)')}"
)
v1, v2, v3, v4, v5 = st.columns(5)
v1.metric(tr("Total Plan Demand", "إجمالي طلب الخطة"), fmt_kg(total_bio_kg, 1))
v2.metric(
    tr("Standard Ration Cost", "تكلفة العليقة القياسية"),
    fmt_money(standard_expected_cost, currency_label, 2),
)
v3.metric(
    tr("Actual Period Feed (GL 5010)", "المصروف الفعلي للفترة (5010)"),
    fmt_money(period_feed_spent, currency_label, 2),
)
v4.metric(
    tr("Cost Variance (Actual - Plan)", "انحراف التكلفة (الفعلي - الخطة)"),
    fmt_money(cost_variance, currency_label, 2, signed=True),
)
v5.metric(
    tr("Blended Plan vs. Actual / kg", "متوسط الكجم (خطة / فعلي)"),
    f"{standard_cost_per_kg:,.2f} / {actual_avg_cost_kg:,.2f} {'ج.م.' if is_arabic else currency_label}",
)

# --- 6. Applied Ration Plan Traceability Table ---
with st.expander(
    tr(
        "🔍 View Applied Ration Plans by Month & Herd Cohort",
        "🔍 عرض تفاصيل خطط العلائق المطبقة حسب الشهر والفئة",
    ),
    expanded=False,
):
    if cohort_audit_rows:
        df_cohorts = pd.DataFrame(cohort_audit_rows)
        if is_arabic:
            df_cohorts = df_cohorts.rename(
                columns={
                    "Month": "الشهر",
                    "Days": "الأيام",
                    "Category": "الفئة",
                    "Weight Tier": "شريحة الوزن",
                    "Heads": "عدد الرؤوس",
                    "Plan ID": "رقم الخطة",
                    "Plan Schedule": "شهر الخطة المرجعي",
                    "Match Rule": "قاعدة المطابقة",
                    "Expected Feed (kg)": "العلف المتوقع (كجم)",
                    f"Standard Cost ({currency_label})": "التكلفة القياسية (ج.م.)",
                }
            )
        st.dataframe(df_cohorts, width="stretch", hide_index=True)
