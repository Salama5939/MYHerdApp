from datetime import date, datetime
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
    page_title="Growth Performance Logs",
    page_icon="⚖️",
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
# 🔒 SECURITY ACCESS LOCK & LANGUAGE INITIALIZATION
# ===================================================
if not st.session_state.get("authenticated", False):
    st.warning("🔒 Access Denied. Please log in on the main Home Page first.")
    st.stop()

init_language_state()
apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"


def safe_float(val) -> float:
    try:
        if val is None or pd.isna(val) or str(val).strip() == "":
            return 0.0
        return float(val)
    except Exception:
        return 0.0


def safe_comment(val) -> str:
    if val is None or pd.isna(val):
        return ""
    text = str(val).strip()
    return "" if text.lower() == "nan" else text


def safe_date_str(val, fallback_date: date) -> str:
    try:
        if val is None or pd.isna(val) or str(val).strip() == "":
            return fallback_date.isoformat()
        parsed = pd.to_datetime(val, errors="coerce")
        if pd.isna(parsed):
            return fallback_date.isoformat()
        return parsed.strftime("%Y-%m-%d")
    except Exception:
        return fallback_date.isoformat()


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


def classify_fattening_weight(weight_kg: float) -> str:
    if weight_kg < 30.0:
        return "< 30 kg"
    if weight_kg <= 45.0:
        return "30-45 kg"
    return "> 45 kg"


def extract_date_from_text(text_val) -> date | None:
    """Extracts YYYY-MM-DD or DD/MM/YYYY date from comments if present."""
    if text_val is None or pd.isna(text_val):
        return None
    s = str(text_val).strip()
    if not s:
        return None
    iso_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", s)
    if iso_match:
        parsed = pd.to_datetime(iso_match.group(1), errors="coerce")
        if pd.notna(parsed):
            return parsed.date()
    slash_match = re.search(r"\b(\d{1,2}/\d{1,2}/20\d{2})\b", s)
    if slash_match:
        parsed = pd.to_datetime(slash_match.group(1), dayfirst=True, errors="coerce")
        if pd.notna(parsed):
            return parsed.date()
    return None


def load_monthly_schedules() -> pd.DataFrame:
    try:
        res = db.execute_custom_query(
            """
        SELECT effective_month, category, weight_tier,
               daily_ration_kg, calculated_mix_cost_per_kg
        FROM public.monthly_feed_schedules
        ORDER BY effective_month DESC, category, weight_tier;
        """,
            is_select=True,
        )
        return res if isinstance(res, pd.DataFrame) else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def get_latest_prior_weighing(
    df_weights_sorted: pd.DataFrame, tag_no: str, target_weigh_date: date
):
    """Returns (prev_weigh_date, prev_weight_kg, latest_any_weight) for tag_no."""
    if df_weights_sorted is None or df_weights_sorted.empty:
        return None, None, None

    t_clean = str(tag_no).strip()
    sub = df_weights_sorted[
        df_weights_sorted["tag_no"].astype(str).str.strip() == t_clean
    ].copy()
    if sub.empty:
        return None, None, None

    weight_values = (
        sub["weight_kg"]
        if "weight_kg" in sub.columns
        else pd.Series(index=sub.index, dtype="object")
    )
    sub["w_num"] = pd.to_numeric(weight_values, errors="coerce")
    valid_sub = sub[sub["w_num"].notna() & (sub["w_num"] > 0)].copy()

    latest_any_weight = (
        float(valid_sub.iloc[-1]["w_num"]) if not valid_sub.empty else None
    )

    if "weigh_date" not in sub.columns:
        return None, None, latest_any_weight

    sub = sub.dropna(subset=["weigh_date"]).sort_values(
        by=["weigh_date"] + (["id"] if "id" in sub.columns else [])
    )
    target_ts = pd.Timestamp(target_weigh_date)
    prior = sub[sub["weigh_date"] <= target_ts]
    if prior.empty:
        return None, None, latest_any_weight

    last_row = prior.iloc[-1]
    p_date = last_row["weigh_date"].date()
    p_weight = last_row["w_num"]
    return (
        p_date,
        (float(p_weight) if pd.notna(p_weight) and float(p_weight) > 0 else None),
        latest_any_weight,
    )


def lookup_exact_schedule(
    df_schedules: pd.DataFrame, sched_month: str, weight_tier: str
) -> tuple[bool, float, float]:
    """Returns (found_valid, daily_ration_kg, mix_cost_per_kg) for exact month + tier."""
    if df_schedules is None or df_schedules.empty:
        return False, 0.0, 0.0

    matched = df_schedules[
        (df_schedules["effective_month"].astype(str).str.strip() == sched_month)
        & (
            df_schedules["category"].astype(str).str.strip().apply(normalize_category)
            == "Fattening"
        )
        & (df_schedules["weight_tier"].astype(str).str.strip() == weight_tier)
    ]
    if matched.empty:
        return False, 0.0, 0.0

    row = matched.iloc[0]
    daily_ration = safe_float(row.get("daily_ration_kg", 0.0))
    mix_cost_per_kg = safe_float(row.get("calculated_mix_cost_per_kg", 0.0))
    is_valid = daily_ration > 0.0 and mix_cost_per_kg > 0.0
    return is_valid, daily_ration, mix_cost_per_kg


def compute_strict_schedule_feed(
    df_weights_sorted: pd.DataFrame,
    df_schedules: pd.DataFrame,
    tag_no: str,
    weigh_date_val: date,
    fallback_weight_kg: float = 0.0,
) -> dict:
    """Calculates feed_consumed_kg and feed_cost strictly from exact monthly_feed_schedules."""
    prev_date, prev_weight, latest_any_weight = get_latest_prior_weighing(
        df_weights_sorted, tag_no, weigh_date_val
    )
    days_elapsed = (
        max(0, (weigh_date_val - prev_date).days) if prev_date is not None else 0
    )

    has_valid_weight = False
    if prev_weight is not None and prev_weight > 0:
        tier_weight = prev_weight
        has_valid_weight = True
    elif latest_any_weight is not None and latest_any_weight > 0:
        tier_weight = latest_any_weight
        has_valid_weight = True
    elif fallback_weight_kg > 0:
        tier_weight = fallback_weight_kg
        has_valid_weight = True
    else:
        tier_weight = 25.0

    weight_tier = classify_fattening_weight(tier_weight)
    sched_month = weigh_date_val.strftime("%Y-%m")

    has_valid_schedule, daily_ration, mix_cost_per_kg = lookup_exact_schedule(
        df_schedules, sched_month, weight_tier
    )

    feed_consumed_kg = round(days_elapsed * daily_ration, 2)
    feed_cost_val = round(feed_consumed_kg * mix_cost_per_kg, 2)

    return {
        "prev_date": prev_date,
        "days_elapsed": days_elapsed,
        "sched_month": sched_month,
        "weight_tier": weight_tier,
        "tier_weight": tier_weight,
        "has_valid_weight": has_valid_weight,
        "daily_ration": daily_ration,
        "mix_cost_per_kg": mix_cost_per_kg,
        "has_valid_schedule": has_valid_schedule,
        "feed_consumed_kg": feed_consumed_kg,
        "feed_cost": feed_cost_val,
    }


def build_historical_summary_df(
    hist_logs_df: pd.DataFrame,
    df_herd: pd.DataFrame,
    df_schedules: pd.DataFrame,
) -> pd.DataFrame:
    """Builds per-tag historical summary from start date to slaughter/exit/last date."""
    if hist_logs_df is None or hist_logs_df.empty:
        return pd.DataFrame()

    herd_lookup = {}
    if df_herd is not None and not df_herd.empty and "tag_no" in df_herd.columns:
        for _, h_row in df_herd.iterrows():
            t_key = str(h_row.get("tag_no", "")).strip()
            if t_key:
                herd_lookup[t_key] = h_row

    summary_rows = []
    for tag_no, grp in hist_logs_df.groupby("tag_no", sort=False):
        t_str = str(tag_no).strip()
        g = grp.copy()
        g["w_num"] = pd.to_numeric(
            (
                g["weight_kg"]
                if "weight_kg" in g.columns
                else pd.Series(index=g.index, dtype="float64")
            ),
            errors="coerce",
        )
        g["f_kg_num"] = pd.to_numeric(
            (
                g["feed_consumed_since_last_kg"]
                if "feed_consumed_since_last_kg" in g.columns
                else pd.Series(index=g.index, dtype="float64")
            ),
            errors="coerce",
        ).fillna(0.0)
        g["f_cost_num"] = pd.to_numeric(
            (
                g["feed_cost"]
                if "feed_cost" in g.columns
                else pd.Series(index=g.index, dtype="float64")
            ),
            errors="coerce",
        ).fillna(0.0)

        sort_c = [c for c in ["weigh_date", "id"] if c in g.columns]
        if sort_c:
            g = g.sort_values(by=sort_c).reset_index(drop=True)

        valid_w = g[g["w_num"].notna() & (g["w_num"] > 0)].reset_index(drop=True)
        if valid_w.empty:
            continue

        start_row = valid_w.iloc[0]
        last_row = valid_w.iloc[-1]

        start_w = float(start_row["w_num"])
        last_w = float(last_row["w_num"])
        start_dt = (
            start_row["weigh_date"].date()
            if pd.notna(start_row.get("weigh_date"))
            else None
        )
        last_weigh_dt = (
            last_row["weigh_date"].date()
            if pd.notna(last_row.get("weigh_date"))
            else None
        )

        # Resolve Slaughter / Exit Date from herd.sale_date, herd.comments, or weight_logs.comments
        h_info = herd_lookup.get(t_str, {})
        status_str = (
            str(h_info.get("status", "Historical")).strip()
            if isinstance(h_info, pd.Series)
            else "Historical"
        )
        cat_str = (
            str(h_info.get("category", "")).strip()
            if isinstance(h_info, pd.Series)
            else ""
        )

        exit_dt = None
        if isinstance(h_info, pd.Series) and "sale_date" in h_info.index:
            raw_sale_value = h_info.get("sale_date")
            if raw_sale_value is not None:
                raw_sale_dt = pd.to_datetime(str(raw_sale_value), errors="coerce")
                if pd.notna(raw_sale_dt):
                    exit_dt = raw_sale_dt.date()

        if exit_dt is None and isinstance(h_info, pd.Series):
            exit_dt = extract_date_from_text(h_info.get("comments"))

        if exit_dt is None and "comments" in g.columns:
            for c_txt in reversed(g["comments"].dropna().tolist()):
                parsed_c_dt = extract_date_from_text(c_txt)
                if parsed_c_dt is not None:
                    exit_dt = parsed_c_dt
                    break

        effective_end_dt = (
            exit_dt
            if (exit_dt is not None and (start_dt is None or exit_dt >= start_dt))
            else last_weigh_dt
        )

        total_days = (
            max(0, (effective_end_dt - start_dt).days)
            if (start_dt is not None and effective_end_dt is not None)
            else 0
        )
        total_gained = round(last_w - start_w, 2)
        avg_gain_kg_day = round(total_gained / total_days, 3) if total_days > 0 else 0.0
        avg_gain_g_day = (
            round((total_gained / total_days) * 1000.0, 1) if total_days > 0 else 0.0
        )

        # Sum stored feed/cost from weight_logs, plus schedule-derived feed/cost if stored is 0
        # or for trailing days between last_weigh_dt and effective_end_dt (slaughter/exit date)
        stored_feed_kg = float(g["f_kg_num"].sum())
        stored_feed_cost = float(g["f_cost_num"].sum())

        total_feed_kg = stored_feed_kg
        total_feed_cost = stored_feed_cost

        if total_feed_kg <= 0.0 and total_days > 0 and effective_end_dt is not None:
            tier = classify_fattening_weight(start_w)
            _, daily_r, mix_c = lookup_exact_schedule(
                df_schedules, effective_end_dt.strftime("%Y-%m"), tier
            )
            if daily_r > 0.0:
                total_feed_kg = round(total_days * daily_r, 2)
                total_feed_cost = round(total_feed_kg * mix_c, 2)
        elif (
            effective_end_dt is not None
            and last_weigh_dt is not None
            and effective_end_dt > last_weigh_dt
        ):
            extra_days = (effective_end_dt - last_weigh_dt).days
            tier = classify_fattening_weight(last_w)
            _, daily_r, mix_c = lookup_exact_schedule(
                df_schedules, effective_end_dt.strftime("%Y-%m"), tier
            )
            if extra_days > 0 and daily_r > 0.0:
                extra_kg = round(extra_days * daily_r, 2)
                total_feed_kg = round(total_feed_kg + extra_kg, 2)
                total_feed_cost = round(total_feed_cost + (extra_kg * mix_c), 2)

        summary_rows.append(
            {
                "Tag #": t_str,
                "Category": cat_str,
                "Status": status_str,
                "Start Date": start_dt.isoformat() if start_dt else "",
                "Starting Weight (kg)": round(start_w, 2),
                "Last / Exit Date": (
                    effective_end_dt.isoformat() if effective_end_dt else ""
                ),
                "Last Weight (kg)": round(last_w, 2),
                "Total Days": total_days,
                "Total Gained (kg)": total_gained,
                "Avg Gain (kg/day)": avg_gain_kg_day,
                "Avg Gain (g/day)": avg_gain_g_day,
                "Total Feed Consumed (kg)": round(total_feed_kg, 2),
                "Total Feeding Cost (EGP)": round(total_feed_cost, 2),
            }
        )

    if not summary_rows:
        return pd.DataFrame()

    res_df = pd.DataFrame(summary_rows)
    res_df["_tag_sort"] = pd.to_numeric(res_df["Tag #"], errors="coerce")
    res_df = (
        res_df.sort_values(by=["_tag_sort", "Tag #"])
        .drop(columns=["_tag_sort"])
        .reset_index(drop=True)
    )
    return res_df


# ===================================================
# 🧭 HEADER & LIVE REFRESH CONTROLS
# ===================================================
st.title(t("nav_4"))

col_h1, col_h2, col_h3 = st.columns([2, 4, 2])
with col_h1:
    db.draw_home_button()
with col_h3:
    refresh_label = (
        "🔄 Refresh Growth Logs" if not is_arabic else "🔄 تحديث سجلات النمو"
    )
    if st.button(refresh_label, width="stretch"):
        st.session_state.pop("df_herd_cached", None)
        try:
            db.get_table_data.clear()
        except Exception:
            pass
        st.rerun()

st.markdown("---")

# ===================================================
# 🌾 FETCH HERD, WEIGHT LOG & SCHEDULE DATA
# ===================================================
try:
    df_herd = db.get_table_data("herd")
except Exception:
    df_herd = pd.DataFrame(columns=["tag_no", "category", "status"])

if df_herd is not None and not df_herd.empty and "category" in df_herd.columns:
    df_herd = df_herd.copy()
    df_herd["category"] = df_herd["category"].apply(normalize_category)

active_fattening_tags = []
if df_herd is not None and not df_herd.empty and "tag_no" in df_herd.columns:
    fat_mask = df_herd["category"].astype(str).str.strip() == "Fattening"
    if "status" in df_herd.columns:
        fat_mask = fat_mask & (
            df_herd["status"].astype(str).str.strip() == "Active/Healthy"
        )
    active_fattening_tags = sorted(
        df_herd.loc[fat_mask, "tag_no"]
        .dropna()
        .astype(str)
        .str.strip()
        .unique()
        .tolist()
    )

active_fattening_set = set(active_fattening_tags)

try:
    df_weights = db.get_table_data("weight_logs")
except Exception as e:
    st.error(
        f"🚨 DATABASE CONNECTION ERROR: {e}"
        if not is_arabic
        else f"🚨 خطأ في الاتصال بقاعدة البيانات: {e}"
    )
    st.stop()

if df_weights is None:
    df_weights = pd.DataFrame()

if not df_weights.empty:
    prepared_df = df_weights.copy()
    prepared_df["tag_no"] = prepared_df["tag_no"].astype(str).str.strip()
    if "weigh_date" in prepared_df.columns:
        prepared_df["weigh_date"] = pd.to_datetime(
            prepared_df["weigh_date"], errors="coerce"
        )
    if "entry_date" in prepared_df.columns:
        prepared_df["entry_date"] = pd.to_datetime(
            prepared_df["entry_date"], errors="coerce"
        )

    sort_cols = [c for c in ["tag_no", "weigh_date", "id"] if c in prepared_df.columns]
    if sort_cols:
        prepared_df = prepared_df.sort_values(by=sort_cols)
    prepared_df = prepared_df.reset_index(drop=True)
else:
    prepared_df = pd.DataFrame(
        columns=[
            "id",
            "tag_no",
            "weight_kg",
            "feed_consumed_since_last_kg",
            "feed_cost",
            "weigh_date",
            "entry_date",
            "comments",
        ]
    )

df_schedules = load_monthly_schedules()

active_logs_df = prepared_df[
    prepared_df["tag_no"].isin(active_fattening_set)
].reset_index(drop=True)
historical_logs_df = prepared_df[
    ~prepared_df["tag_no"].isin(active_fattening_set)
].reset_index(drop=True)

# ===================================================
# 🗂️ TWO-TAB WORKSPACE: ACTIVE FATTENING VS HISTORICAL DATA
# ===================================================
tab_active, tab_hist = st.tabs(
    [
        (
            "⚖️ Active Fattening Entry & Live Dashboard"
            if not is_arabic
            else "⚖️ إدخال أوزان التسمين النشط ولوحة المتابعة"
        ),
        (
            "📜 Historical Data & Slaughtered Cohort Summary"
            if not is_arabic
            else "📜 البيانات التاريخية وملخص القطيع المنتهي/المذبوح"
        ),
    ]
)

# ---------------------------------------------------
# TAB 1: ACTIVE FATTENING ENTRY + ACTIVE DASHBOARD & TABLE
# ---------------------------------------------------
with tab_active:
    st.subheader(
        "⚖️ Add New Weight Entry (Active/Healthy Fattening)"
        if not is_arabic
        else "⚖️ إضافة قراءة وزن جديدة (تسمين نشط / سليم)"
    )

    if not active_fattening_tags:
        st.warning(
            (
                "⚠️ No Active/Healthy Fattening animals found in the herd registry."
                if not is_arabic
                else (
                    "⚠️ لم يتم العثور على حيوانات تسمين بحالة (Active/Healthy) في"
                    " سجل القطيع."
                )
            )
        )
    else:
        c_top1, c_top2, c_top3 = st.columns(3)
        with c_top1:
            selected_fat_tag = st.selectbox(
                (
                    "Fattening Ear Tag # (Active/Healthy):"
                    if not is_arabic
                    else "رقم أذن حيوان التسمين (نشط / سليم):"
                ),
                options=active_fattening_tags,
                key="fat_entry_tag",
            )
        with c_top2:
            weigh_date_val = st.date_input(
                "Weigh Date:" if not is_arabic else "تاريخ الوزن:",
                value=date.today(),
                key="fat_entry_weigh_date",
            )
        with c_top3:
            entry_date_val = st.date_input(
                "Entry Date:" if not is_arabic else "تاريخ الإدخال:",
                value=date.today(),
                key="fat_entry_entry_date",
            )

        calc_info = compute_strict_schedule_feed(
            df_weights_sorted=prepared_df,
            df_schedules=df_schedules,
            tag_no=str(selected_fat_tag),
            weigh_date_val=weigh_date_val,
        )

        prev_date_str = (
            calc_info["prev_date"].isoformat()
            if calc_info["prev_date"] is not None
            else ("None" if not is_arabic else "لا يوجد")
        )
        st.caption(
            (
                f"Schedule Month: **{calc_info['sched_month']}** | Weight Tier:"
                f" **{calc_info['weight_tier']}** | Previous Weighing:"
                f" **{prev_date_str}** | Interval: **{calc_info['days_elapsed']}** day(s)"
                f" | Ration: **{calc_info['daily_ration']:.2f} kg/day** | Mix Cost:"
                f" **{calc_info['mix_cost_per_kg']:.2f}/kg**"
                if not is_arabic
                else (
                    f"شهر الجدول: **{calc_info['sched_month']}** | شريحة الوزن:"
                    f" **{calc_info['weight_tier']}** | آخر وزنة سابقة:"
                    f" **{prev_date_str}** | المدة: **{calc_info['days_elapsed']}** يوم"
                    f" | المقرّر: **{calc_info['daily_ration']:.2f} كجم/يوم** | تكلفة"
                    f" الخلطة: **{calc_info['mix_cost_per_kg']:.2f}/كجم**"
                )
            )
        )

        missing_schedule_triggered = not calc_info["has_valid_schedule"]
        missing_weight_history_triggered = (
            calc_info["prev_date"] is None or not calc_info["has_valid_weight"]
        )

        if missing_schedule_triggered or missing_weight_history_triggered:
            st.warning(
                (
                    "⚠️ **Schedule Warning:** No valid monthly schedule (daily"
                    " ration and mix cost greater than 0) found for **Fattening**,"
                    f" month **{calc_info['sched_month']}**, weight tier"
                    f" **{calc_info['weight_tier']}**. Enter it in **Page 5 (Feed"
                    " Inventory Controller) → Tab 5 (Monthly & Weight Recipes)**."
                    if not is_arabic
                    else (
                        "⚠️ **تنبيه الجدول الشهري:** لا يوجد جدول شهري صالح (الوجبة"
                        " اليومية وتكلفة الخلطة أكبر من صفر) لفئة **التسمين**، شهر"
                        f" **{calc_info['sched_month']}**، شريحة الوزن"
                        f" **{calc_info['weight_tier']}**. أدخلها في **صفحة 5 (إدارة"
                        " المخزون والأعلاف) ← تبويب 5 (خلطات الشهور وأوزان"
                        " التسمين)**."
                    )
                )
            )
            st.warning(
                (
                    "⚠️ **Weighing History Warning:** No prior weighing date or valid"
                    f" weight found for Tag **#{selected_fat_tag}** on or before"
                    f" **{weigh_date_val.isoformat()}** (tier currently evaluated as"
                    f" **{calc_info['weight_tier']}**, interval"
                    f" **{calc_info['days_elapsed']}** day(s)). Record prior weight"
                    " in **Page 4 (Growth Performance Logs)** if needed."
                    if not is_arabic
                    else (
                        "⚠️ **تنبيه سجل الأوزان:** لا يوجد تاريخ وزنة سابقة أو وزن"
                        f" صالح للرقم **#{selected_fat_tag}** في أو قبل"
                        f" **{weigh_date_val.isoformat()}** (الشريحة الحالية"
                        f" **{calc_info['weight_tier']}**، المدة"
                        f" **{calc_info['days_elapsed']}** يوم). سجل الوزن السابق في"
                        " **صفحة 4 (سجلات النمو والأداء)** إذا لزم الأمر."
                    )
                )
            )

        save_blocked = missing_schedule_triggered

        with st.form("add_fattening_weight_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                new_weight_kg = st.number_input(
                    "Current Weight (kg):" if not is_arabic else "الوزن الحالي (كجم):",
                    min_value=0.0,
                    step=0.5,
                    value=0.0,
                )
                comments_val = st.text_area(
                    "Notes / Observations:" if not is_arabic else "ملاحظات / مشاهدات:"
                )
            with c2:
                st.number_input(
                    (
                        "Feed Consumed Since Last Weighing (kg) [Auto / Read-Only]:"
                        if not is_arabic
                        else (
                            "العلف المستهلك منذ آخر وزنة (كجم) [تلقائي / للقراءة فقط]:"
                        )
                    ),
                    value=float(calc_info["feed_consumed_kg"]),
                    format="%.2f",
                    disabled=True,
                )
                st.number_input(
                    (
                        "Feed Cost [Auto / Read-Only]:"
                        if not is_arabic
                        else "تكلفة العلف [تلقائي / للقراءة فقط]:"
                    ),
                    value=float(calc_info["feed_cost"]),
                    format="%.2f",
                    disabled=True,
                )

            submit_weight = st.form_submit_button(
                (
                    "💾 Save Fattening Weight Record"
                    if not is_arabic
                    else "💾 حفظ سجل وزن التسمين"
                ),
                type="primary",
                disabled=save_blocked,
            )

            if submit_weight:
                if save_blocked:
                    st.error(
                        (
                            "Save Blocked: Missing or zero monthly schedule in **Page 5"
                            " → Tab 5 (Monthly & Weight Recipes)**."
                            if not is_arabic
                            else (
                                "تم منع الحفظ: الجدول الشهري مفقود أو صفري في **صفحة 5"
                                " ← تبويب 5 (خلطات الشهور وأوزان التسمين)**."
                            )
                        )
                    )
                elif float(new_weight_kg) <= 0.0:
                    st.error(
                        "Validation Error: Weight (kg) must be greater than zero."
                        if not is_arabic
                        else "خطأ في التحقق: يجب أن يكون الوزن (كجم) أكبر من صفر."
                    )
                else:
                    try:
                        db.insert_weight_log(
                            str(selected_fat_tag).strip(),
                            float(new_weight_kg),
                            float(calc_info["feed_consumed_kg"]),
                            float(calc_info["feed_cost"]),
                            weigh_date_val.isoformat(),
                            comments_val.strip(),
                            entry_date_val.isoformat(),
                        )
                        st.success(
                            (
                                f"Saved weight ({new_weight_kg:.2f} kg) for Fattening Tag"
                                f" #{selected_fat_tag} | Feed:"
                                f" {calc_info['feed_consumed_kg']:.2f} kg | Cost:"
                                f" {calc_info['feed_cost']:.2f}."
                                if not is_arabic
                                else (
                                    f"تم حفظ الوزن ({new_weight_kg:.2f} كجم) لرقم الأذن"
                                    f" #{selected_fat_tag} | العلف:"
                                    f" {calc_info['feed_consumed_kg']:.2f} كجم | التكلفة:"
                                    f" {calc_info['feed_cost']:.2f}."
                                )
                            )
                        )
                        try:
                            db.get_table_data.clear()
                        except Exception:
                            pass
                        st.rerun()
                    except Exception as e:
                        st.error(
                            (
                                "Database Error: Could not save weight record. Details:"
                                f" {e}"
                                if not is_arabic
                                else (
                                    "خطأ في قاعدة البيانات: تعذر حفظ سجل الوزن. التفاصيل:"
                                    f" {e}"
                                )
                            )
                        )

    st.markdown("---")
    st.subheader(
        "📊 Active Fattening Growth Dashboard & Entered Logs"
        if not is_arabic
        else "📊 لوحة متابعة وسجلات التسمين النشط"
    )

    if active_logs_df.empty:
        st.info(
            "No weight logs entered yet for Active/Healthy Fattening tags."
            if not is_arabic
            else "لا توجد سجلات وزن مدخلة بعد لحيوانات التسمين النشطة."
        )
    else:
        act_choices = ["All Active Fattening"] + sorted(
            active_logs_df["tag_no"].dropna().astype(str).unique().tolist()
        )
        sel_act_tag = st.selectbox(
            (
                "Filter Active Fattening Tag:"
                if not is_arabic
                else "تصفية برقم أذن التسمين النشط:"
            ),
            options=act_choices,
            key="tab1_active_tag_filter",
        )
        act_view = (
            active_logs_df
            if sel_act_tag == "All Active Fattening"
            else active_logs_df[active_logs_df["tag_no"] == sel_act_tag].copy()
        )

        a1, a2, a3, a4 = st.columns(4)
        a1.metric(
            "Active Weighing Records" if not is_arabic else "سجلات التسمين النشط",
            len(act_view),
        )
        a2.metric(
            "Latest Weight (kg)" if not is_arabic else "آخر وزن (كجم)",
            f"{safe_float(act_view.iloc[-1]['weight_kg']):,.2f}",
        )
        a3.metric(
            "Feed Consumed (kg)" if not is_arabic else "العلف المستهلك (كجم)",
            f"{pd.to_numeric(act_view['feed_consumed_since_last_kg'], errors='coerce').fillna(0.0).sum():,.2f}",
        )
        a4.metric(
            "Total Feed Cost (EGP)" if not is_arabic else "إجمالي تكلفة العلف",
            f"{pd.to_numeric(act_view['feed_cost'], errors='coerce').fillna(0.0).sum():,.2f}",
        )

        if sel_act_tag != "All Active Fattening":
            act_plot = act_view.dropna(subset=["weigh_date"]).sort_values(
                by="weigh_date"
            )
            if not act_plot.empty:
                fig_act = px.line(
                    act_plot,
                    x="weigh_date",
                    y="weight_kg",
                    markers=True,
                    title=(
                        f"Active Fattening Weight Progression — Tag #{sel_act_tag}"
                        if not is_arabic
                        else f"تطور وزن التسمين النشط — رقم الأذن #{sel_act_tag}"
                    ),
                )
                st.plotly_chart(fig_act, width="stretch")

        st.dataframe(act_view, width="stretch", hide_index=True)

# ---------------------------------------------------
# TAB 2: HISTORICAL DATA DASHBOARD + SUMMARY & AUDIT LOG TABLE
# ---------------------------------------------------
with tab_hist:
    st.subheader(
        "📜 Historical Growth & Slaughter/Exit Summary Dashboard"
        if not is_arabic
        else "📜 لوحة ملخص النمو التاريخي وبيانات الذبح / الخروج"
    )

    hist_summary_df = build_historical_summary_df(
        historical_logs_df, df_herd, df_schedules
    )

    if historical_logs_df.empty:
        st.info(
            "No historical weight logs found outside Active/Healthy Fattening."
            if not is_arabic
            else "لا توجد سجلات أوزان تاريخية خارج التسمين النشط."
        )
    else:
        # Dashboard KPI Header for Historical Cohort
        h_tags_cnt = len(hist_summary_df)
        h_tot_gain = (
            float(hist_summary_df["Total Gained (kg)"].sum())
            if not hist_summary_df.empty
            else 0.0
        )
        h_avg_adg = (
            float(hist_summary_df["Avg Gain (g/day)"].mean())
            if not hist_summary_df.empty
            else 0.0
        )
        h_tot_feed = (
            float(hist_summary_df["Total Feed Consumed (kg)"].sum())
            if not hist_summary_df.empty
            else 0.0
        )
        h_tot_cost = (
            float(hist_summary_df["Total Feeding Cost (EGP)"].sum())
            if not hist_summary_df.empty
            else 0.0
        )

        hk1, hk2, hk3, hk4, hk5 = st.columns(5)
        hk1.metric(
            "Historical Tags" if not is_arabic else "الأكواد التاريخية",
            h_tags_cnt,
        )
        hk2.metric(
            "Total Weight Gained (kg)" if not is_arabic else "إجمالي الزيادة (كجم)",
            f"{h_tot_gain:,.2f}",
        )
        hk3.metric(
            "Avg Daily Gain (g/day)" if not is_arabic else "متوسط الزيادة اليومية",
            f"{h_avg_adg:,.1f}",
        )
        hk4.metric(
            "Total Feed Consumed (kg)" if not is_arabic else "إجمالي العلف (كجم)",
            f"{h_tot_feed:,.2f}",
        )
        hk5.metric(
            "Total Feeding Cost (EGP)" if not is_arabic else "إجمالي تكلفة العلف",
            f"{h_tot_cost:,.2f}",
        )

        st.markdown("---")
        st.subheader(
            "📋 Historical Cohort Performance Summary (Start to Slaughter/Exit)"
            if not is_arabic
            else "📋 ملخص أداء القطيع التاريخي (من البداية حتى الذبح / الخروج)"
        )

        if not hist_summary_df.empty:
            disp_hist_summary = hist_summary_df.copy()
            if is_arabic:
                disp_hist_summary = disp_hist_summary.rename(
                    columns={
                        "Tag #": "رقم الأذن",
                        "Category": "الفئة",
                        "Status": "الحالة",
                        "Start Date": "تاريخ البداية",
                        "Starting Weight (kg)": "الوزن الابتدائي (كجم)",
                        "Last / Exit Date": "تاريخ النهاية / الذبح",
                        "Last Weight (kg)": "الوزن النهائي (كجم)",
                        "Total Days": "إجمالي الأيام",
                        "Total Gained (kg)": "إجمالي الزيادة (كجم)",
                        "Avg Gain (kg/day)": "متوسط الزيادة (كجم/يوم)",
                        "Avg Gain (g/day)": "متوسط الزيادة (جم/يوم)",
                        "Total Feed Consumed (kg)": "إجمالي العلف المستهلك (كجم)",
                        "Total Feeding Cost (EGP)": "إجمالي تكلفة التغذية (ج.م)",
                    }
                )
            st.dataframe(disp_hist_summary, width="stretch", hide_index=True)

        st.markdown("---")
        st.subheader(
            "📈 Historical Tag Progression & Audit Log Table"
            if not is_arabic
            else "📈 تطور الوزن التاريخي وجدول مراجعة السجلات"
        )

        hist_tag_choices = ["All Historical Tags"] + sorted(
            historical_logs_df["tag_no"].dropna().astype(str).unique().tolist()
        )
        selected_hist_tag = st.selectbox(
            (
                "Select Historical Ear Tag for Chart & Audit Filter:"
                if not is_arabic
                else "اختر رقم الأذن التاريخي للرسم البياني وتصفية السجلات:"
            ),
            options=hist_tag_choices,
            format_func=lambda x: (
                ("جميع الأكواد التاريخية" if x == "All Historical Tags" else x)
                if is_arabic
                else x
            ),
            key="tab2_hist_tag_selector",
        )

        hist_view_df = (
            historical_logs_df
            if selected_hist_tag == "All Historical Tags"
            else historical_logs_df[
                historical_logs_df["tag_no"].astype(str) == selected_hist_tag
            ].copy()
        )

        if (
            selected_hist_tag != "All Historical Tags"
            and "weigh_date" in hist_view_df.columns
            and "weight_kg" in hist_view_df.columns
        ):
            plot_hist_df = hist_view_df.dropna(subset=["weigh_date"]).sort_values(
                by="weigh_date"
            )
            if not plot_hist_df.empty:
                fig_hist = px.line(
                    plot_hist_df,
                    x="weigh_date",
                    y="weight_kg",
                    markers=True,
                    title=(
                        f"Historical Weight Progression — Tag #{selected_hist_tag}"
                        if not is_arabic
                        else f"تطور الوزن التاريخي — رقم الأذن #{selected_hist_tag}"
                    ),
                    labels={
                        "weigh_date": "Weigh Date" if not is_arabic else "تاريخ الوزن",
                        "weight_kg": "Weight (kg)" if not is_arabic else "الوزن (كجم)",
                    },
                )
                st.plotly_chart(fig_hist, width="stretch")

        st.dataframe(hist_view_df, width="stretch", hide_index=True)
