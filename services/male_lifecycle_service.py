from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd

try:
    import database as db
except Exception:
    db = None


ALLOWED_MALE_TARGETS = (
    ("Fattening", "Active/Healthy", "MALE_TO_FATTENING"),
    ("Permanant Sire", "Active/Healthy", "MALE_TO_PERMANANT_SIRE"),
    ("(Small) (Male)", "Sold", "MALE_MARK_SOLD"),
    ("(Small) (Male)", "Slaughtered", "MALE_MARK_SLAUGHTERED"),
)


def _read_df(sql: str, params: tuple[Any, ...] = ()) -> pd.DataFrame:
    if db is None:
        return pd.DataFrame()
    for fn_name in ("execute_custom_query", "run_query", "read_sql", "fetch_df"):
        fn = getattr(db, fn_name, None)
        if callable(fn):
            try:
                if fn_name == "execute_custom_query":
                    res = fn(sql, params, is_select=True)
                else:
                    res = fn(sql, params) if params else fn(sql)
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


def _write_sql(sql: str, params: tuple[Any, ...] = ()) -> tuple[bool, str]:
    if db is None:
        return False, "Database module is not available."
    for fn_name in ("execute_custom_query", "execute_query"):
        fn = getattr(db, fn_name, None)
        if callable(fn):
            try:
                if fn_name == "execute_custom_query":
                    fn(sql, params, is_select=False)
                else:
                    fn(sql, params)
                return True, ""
            except Exception as exc:
                return False, str(exc)
    return False, "No compatible write helper found in database.py."


def _to_iso_date(val: date | str | None, fallback: date | None = None) -> date:
    if isinstance(val, date):
        return val
    if isinstance(val, str) and val.strip():
        return pd.to_datetime(val.strip()).date()
    return fallback or date.today()


def classify_male_stage(age_days: int | None) -> str:
    if age_days is None:
        return "MISSING_BIRTH_DATE"
    if age_days <= 60:
        return "Nursing (0-60d)"
    if age_days <= 150:
        return "Early Feeding (61-150d)"
    if age_days <= 240:
        return "Growing / Fattening Eval (151-240d)"
    if age_days <= 300:
        return "Decision / Finishing Window (241-300d)"
    return "Overdue / Past Decision Window (>300d)"


def record_male_checkpoint_weight(
    tag_no: str,
    weight_kg: float,
    weigh_date: date | str | None = None,
    recorded_by: str = "admin",
    notes: str | None = None,
) -> dict[str, Any]:
    """Saves a (Small) (Male) checkpoint weight strictly to public.male_checkpoint_weights
    (leaving public.growth_logs dedicated to Fattening and mating_readiness_weights to Females).
    """
    clean_tag = str(tag_no).strip()
    if not clean_tag:
        return {"ok": False, "error": "Tag # is required."}

    try:
        w_val = round(float(weight_kg), 2)
    except Exception:
        return {"ok": False, "error": "Invalid weight value."}

    if w_val <= 0:
        return {"ok": False, "error": "Weight must be greater than 0 kg."}

    w_date = _to_iso_date(weigh_date)
    df_h = _read_df(
        "SELECT birth_date FROM public.herd WHERE TRIM(tag_no) = %s LIMIT 1",
        (clean_tag,),
    )
    age_days_val: int | None = None
    if not df_h.empty and pd.notna(df_h.iloc[0]["birth_date"]):
        b_date = _to_iso_date(str(df_h.iloc[0]["birth_date"]))
        age_days_val = int((w_date - b_date).days)

    stage_str = classify_male_stage(age_days_val)
    ok_ins, err_ins = _write_sql(
        """
        INSERT INTO public.male_checkpoint_weights (
            tag_no,
            weigh_date,
            weight_kg,
            age_days_at_weigh,
            stage_name,
            recorded_by,
            notes
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            clean_tag,
            w_date.isoformat(),
            w_val,
            age_days_val,
            stage_str,
            recorded_by,
            notes,
        ),
    )
    if not ok_ins:
        return {"ok": False, "error": err_ins}

    return {
        "ok": True,
        "tag_no": clean_tag,
        "weigh_date": w_date,
        "weight_kg": w_val,
        "age_days_at_weigh": age_days_val,
        "stage_name": stage_str,
    }


def stage_male_transition(
    tag_no: str,
    target_category: str,
    target_status: str = "Active/Healthy",
    event_date: date | str | None = None,
    confirmed_by: str = "admin",
    notes: str | None = None,
) -> dict[str, Any]:
    """Stages a (Small) (Male) transition ('Fattening', 'Permanant Sire', 'Sold', or 'Slaughtered')
    using ONE_CLICK_CONFIRM in public.animal_lifecycle_events.
    """
    clean_tag = str(tag_no).strip()
    ev_d = _to_iso_date(event_date)

    df_h = _read_df(
        "SELECT TRIM(category) AS category, TRIM(status) AS status FROM public.herd WHERE TRIM(tag_no) = %s LIMIT 1",
        (clean_tag,),
    )
    if df_h.empty:
        return {"ok": False, "error": f"Tag #{clean_tag} not found in public.herd."}

    cur_cat = str(df_h.iloc[0]["category"] or "").strip()
    cur_stat = str(df_h.iloc[0]["status"] or "").strip()

    ev_type = "MALE_LIFECYCLE_TRANSITION"
    for cat_t, stat_t, code_t in ALLOWED_MALE_TARGETS:
        if target_category == cat_t and target_status == stat_t:
            ev_type = code_t
            break

    composed_notes = (
        f"target_category={target_category}|target_status={target_status}"
        + (f"|{notes}" if notes else "")
    )

    ok_ins, err_ins = _write_sql(
        """
        INSERT INTO public.animal_lifecycle_events (
            tag_no,
            event_type,
            event_date,
            category_before,
            category_after,
            confirmation_mode,
            confirmed_by,
            notes
        )
        VALUES (%s, %s, %s, %s, %s, 'ONE_CLICK_CONFIRM', NULL, %s)
        """,
        (clean_tag, ev_type, ev_d.isoformat(), cur_cat, cur_cat, composed_notes),
    )
    if not ok_ins:
        return {"ok": False, "error": err_ins}

    return {
        "ok": True,
        "tag_no": clean_tag,
        "current_category": cur_cat,
        "current_status": cur_stat,
        "proposed_category": target_category,
        "proposed_status": target_status,
        "event_date": ev_d,
        "confirmed_by": confirmed_by,
    }


def get_pending_male_confirmations() -> pd.DataFrame:
    return _read_df("""
        SELECT
            e.event_id,
            TRIM(e.tag_no) AS tag_no,
            TRIM(h.category) AS current_category,
            TRIM(h.status) AS current_status,
            e.event_type,
            e.event_date,
            e.notes
        FROM public.animal_lifecycle_events e
        LEFT JOIN public.herd h
            ON TRIM(h.tag_no) = TRIM(e.tag_no)
        WHERE e.confirmation_mode = 'ONE_CLICK_CONFIRM'
          AND e.confirmed_by IS NULL
          AND e.event_type IN (
              'MALE_TO_FATTENING',
              'MALE_TO_PERMANANT_SIRE',
              'MALE_MARK_SOLD',
              'MALE_MARK_SLAUGHTERED',
              'MALE_LIFECYCLE_TRANSITION'
          )
        ORDER BY e.event_date DESC, e.event_id DESC
        """)


def _parse_target_from_notes(notes_val: Any) -> tuple[str, str, str]:
    raw = str(notes_val or "")
    t_cat = "Fattening"
    t_stat = "Active/Healthy"
    extra_parts: list[str] = []
    for part in raw.split("|"):
        if part.startswith("target_category="):
            t_cat = part.split("=", 1)[1].strip() or t_cat
        elif part.startswith("target_status="):
            t_stat = part.split("=", 1)[1].strip() or t_stat
        elif part.strip():
            extra_parts.append(part.strip())
    return t_cat, t_stat, " | ".join(extra_parts)


def confirm_male_staged_event(
    event_id: int, confirmed_by: str = "admin"
) -> tuple[bool, str]:
    df_ev = _read_df(
        "SELECT * FROM public.animal_lifecycle_events WHERE event_id = %s LIMIT 1",
        (int(event_id),),
    )
    if df_ev.empty:
        return False, f"Lifecycle event #{event_id} not found."

    row = df_ev.iloc[0]
    tag_no = str(row["tag_no"]).strip()
    ev_type = str(row["event_type"]).strip()
    old_cat = str(row.get("category_before") or "(Small) (Male)").strip()

    t_cat, t_stat, clean_notes = _parse_target_from_notes(row.get("notes"))
    if ev_type == "MALE_TO_FATTENING":
        t_cat, t_stat = "Fattening", "Active/Healthy"
    elif ev_type == "MALE_TO_PERMANANT_SIRE":
        t_cat, t_stat = "Permanant Sire", "Active/Healthy"
    elif ev_type == "MALE_MARK_SOLD":
        t_cat, t_stat = "(Small) (Male)", "Sold"
    elif ev_type == "MALE_MARK_SLAUGHTERED":
        t_cat, t_stat = "(Small) (Male)", "Slaughtered"

    ok_u, err_u = _write_sql(
        "UPDATE public.herd SET category = %s, status = %s WHERE TRIM(tag_no) = %s",
        (t_cat, t_stat, tag_no),
    )
    if not ok_u:
        return False, err_u

    ok_h, err_h = _write_sql(
        """
        INSERT INTO public.category_transition_history (
            tag_no,
            old_category,
            new_category,
            trigger_event_type,
            trigger_event_id,
            confirmation_mode,
            confirmed_by,
            notes
        )
        VALUES (%s, %s, %s, %s, %s, 'ONE_CLICK_CONFIRM', %s, %s)
        """,
        (
            tag_no,
            old_cat,
            t_cat,
            ev_type,
            int(event_id),
            confirmed_by,
            f"status={t_stat}" + (f" | {clean_notes}" if clean_notes else ""),
        ),
    )
    if not ok_h:
        return False, err_h

    _write_sql(
        """
        UPDATE public.animal_lifecycle_events
        SET category_before = %s,
            category_after = %s,
            confirmed_by = %s
        WHERE event_id = %s
        """,
        (old_cat, t_cat, confirmed_by, int(event_id)),
    )
    return True, ""


def build_male_manager_alerts(male_df: pd.DataFrame) -> dict[str, str]:
    if male_df is None or male_df.empty:
        return {
            "weigh_alert": "To: Farm Manager & Farm Operations Manager | No Active/Healthy (Small) (Male) tags require checkpoint weighing right now.",
            "overdue_alert": "To: Farm Manager & Farm Operations Manager | No Active/Healthy (Small) (Male) tags are past 300 days without decision.",
            "culling_alert": "To: Farm Manager & Farm Operations Manager | No Active/Healthy (Small) (Male) tags flagged with ADG < 150 g/day.",
        }

    w_tags = (
        male_df[male_df.get("male_weigh_alert_required", False) == True]["tag_no"]
        .astype(str)
        .tolist()
    )
    o_tags = (
        male_df[male_df.get("overdue_decision_alert_300p", False) == True]["tag_no"]
        .astype(str)
        .tolist()
    )
    c_tags = (
        male_df[male_df.get("low_adg_culling_alert", False) == True]["tag_no"]
        .astype(str)
        .tolist()
    )

    weigh_msg = (
        f"To: Farm Manager & Farm Operations Manager | Weigh Active/Healthy (Small) (Male) tags (>=61d) "
        f"and record checkpoint weights (Early Feeding 20-25 kg, Growing 35-45 kg, Decision 45-55 kg). "
        f"Tags ({len(w_tags)}): {', '.join(w_tags)}."
        if w_tags
        else "To: Farm Manager & Farm Operations Manager | No Active/Healthy (Small) (Male) tags currently require checkpoint weighing."
    )
    overdue_msg = (
        f"To: Farm Manager & Farm Operations Manager | Overdue Decision (>300d): Active/Healthy (Small) (Male) tags "
        f"past day 300 needing transition/disposition review. Tags ({len(o_tags)}): {', '.join(o_tags)}."
        if o_tags
        else "To: Farm Manager & Farm Operations Manager | No Active/Healthy (Small) (Male) tags are past 300 days."
    )
    culling_msg = (
        f"To: Farm Manager & Farm Operations Manager | Culling Check Alert (ADG < 150 g/day): "
        f"Review slow-gaining (Small) (Male) tags. Tags ({len(c_tags)}): {', '.join(c_tags)}."
        if c_tags
        else "To: Farm Manager & Farm Operations Manager | No Active/Healthy (Small) (Male) tags have ADG < 150 g/day."
    )
    return {
        "weigh_alert": weigh_msg,
        "overdue_alert": overdue_msg,
        "culling_alert": culling_msg,
    }
