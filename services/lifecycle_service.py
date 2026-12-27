from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd

try:
    import database as db
except Exception:
    db = None


ALLOWED_CONFIRMATION_MODES = ("ONE_CLICK_CONFIRM", "IMMEDIATE")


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


def compute_gestation_window(gestation_start: date | str) -> dict[str, date | int]:
    start_d = _to_iso_date(gestation_start)
    return {
        "gestation_start_date": start_d,
        "min_days": 155,
        "max_days": 160,
        "expected_lambing_min_date": start_d + timedelta(days=155),
        "expected_lambing_max_date": start_d + timedelta(days=160),
    }


def get_current_category(tag_no: str) -> tuple[str | None, str | None]:
    clean_tag = str(tag_no).strip()
    df = _read_df(
        "SELECT TRIM(tag_no) AS tag_no, TRIM(category) AS category, TRIM(status) AS status "
        "FROM public.herd WHERE TRIM(tag_no) = %s LIMIT 1",
        (clean_tag,),
    )
    if df.empty:
        return None, None
    return (
        str(df.iloc[0]["category"] or "").strip(),
        str(df.iloc[0]["status"] or "").strip(),
    )


def _insert_lifecycle_event(
    tag_no: str,
    event_type: str,
    event_date: date,
    gestation_start_date: date | None = None,
    expected_lambing_min_date: date | None = None,
    expected_lambing_max_date: date | None = None,
    newborn_tag_no: str | None = None,
    category_before: str | None = None,
    category_after: str | None = None,
    confirmation_mode: str = "ONE_CLICK_CONFIRM",
    confirmed_by: str | None = None,
    notes: str | None = None,
) -> tuple[bool, int | None, str]:
    sql = """
        INSERT INTO public.animal_lifecycle_events (
            tag_no,
            event_type,
            event_date,
            gestation_start_date,
            expected_lambing_min_date,
            expected_lambing_max_date,
            newborn_tag_no,
            category_before,
            category_after,
            confirmation_mode,
            confirmed_by,
            notes
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING event_id
    """
    params = (
        str(tag_no).strip(),
        event_type,
        event_date.isoformat(),
        gestation_start_date.isoformat() if gestation_start_date else None,
        expected_lambing_min_date.isoformat() if expected_lambing_min_date else None,
        expected_lambing_max_date.isoformat() if expected_lambing_max_date else None,
        str(newborn_tag_no).strip() if newborn_tag_no else None,
        category_before,
        category_after,
        confirmation_mode,
        confirmed_by,
        notes,
    )
    if db is not None and callable(getattr(db, "execute_custom_query", None)):
        try:
            res = db.execute_custom_query(sql, params, is_select=True)
            if (
                isinstance(res, pd.DataFrame)
                and not res.empty
                and "event_id" in res.columns
            ):
                return True, int(res.iloc[0]["event_id"]), ""
            if isinstance(res, list) and len(res) > 0 and "event_id" in res[0]:
                return True, int(res[0]["event_id"]), ""
        except Exception as exc:
            return False, None, str(exc)

    ok, err = _write_sql(sql, params)
    return ok, None, err


def apply_category_transition(
    tag_no: str,
    target_category: str,
    trigger_event_type: str,
    trigger_event_id: int | None = None,
    confirmation_mode: str = "ONE_CLICK_CONFIRM",
    confirmed_by: str = "admin",
    notes: str | None = None,
) -> tuple[bool, str]:
    clean_tag = str(tag_no).strip()
    old_cat, _ = get_current_category(clean_tag)
    if old_cat is None:
        return False, f"Tag #{clean_tag} not found in public.herd."

    ok_upd, err_upd = _write_sql(
        "UPDATE public.herd SET category = %s WHERE TRIM(tag_no) = %s",
        (target_category, clean_tag),
    )
    if not ok_upd:
        return False, err_upd

    ok_hist, err_hist = _write_sql(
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
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            clean_tag,
            old_cat,
            target_category,
            trigger_event_type,
            trigger_event_id,
            confirmation_mode,
            confirmed_by,
            notes,
        ),
    )
    if not ok_hist:
        return False, err_hist

    if trigger_event_id is not None:
        _write_sql(
            """
            UPDATE public.animal_lifecycle_events
            SET category_before = %s,
                category_after = %s,
                confirmed_by = %s
            WHERE event_id = %s
            """,
            (old_cat, target_category, confirmed_by, int(trigger_event_id)),
        )

    return True, ""


def record_pregnancy_confirmation(
    tag_no: str,
    pregnancy_date: date | str,
    gestation_start_date: date | str | None = None,
    confirmation_mode: str = "ONE_CLICK_CONFIRM",
    confirmed_by: str = "admin",
    notes: str | None = None,
) -> dict[str, Any]:
    """Logs a confirmed pregnancy event and either transitions category to 'Pregnant'
    immediately or stages a one-click confirmation pending user approval.
    """
    mode = (
        confirmation_mode
        if confirmation_mode in ALLOWED_CONFIRMATION_MODES
        else "ONE_CLICK_CONFIRM"
    )
    preg_d = _to_iso_date(pregnancy_date)
    gest_d = _to_iso_date(gestation_start_date, fallback=preg_d)
    window = compute_gestation_window(gest_d)
    cur_cat, _ = get_current_category(tag_no)

    apply_now = mode == "IMMEDIATE"
    cat_after = "Pregnant" if apply_now else cur_cat

    ok_ev, ev_id, err_ev = _insert_lifecycle_event(
        tag_no=tag_no,
        event_type="PREG_TEST_POSITIVE",
        event_date=preg_d,
        gestation_start_date=gest_d,
        expected_lambing_min_date=window["expected_lambing_min_date"],  # type: ignore[arg-type]
        expected_lambing_max_date=window["expected_lambing_max_date"],  # type: ignore[arg-type]
        category_before=cur_cat,
        category_after=cat_after,
        confirmation_mode=mode,
        confirmed_by=confirmed_by if apply_now else None,
        notes=notes,
    )
    if not ok_ev:
        return {"ok": False, "error": err_ev, "staged_confirmation": False}

    if apply_now:
        ok_tr, err_tr = apply_category_transition(
            tag_no=tag_no,
            target_category="Pregnant",
            trigger_event_type="PREG_TEST_POSITIVE",
            trigger_event_id=ev_id,
            confirmation_mode=mode,
            confirmed_by=confirmed_by,
            notes=notes,
        )
        if not ok_tr:
            return {"ok": False, "error": err_tr, "staged_confirmation": False}
        return {
            "ok": True,
            "staged_confirmation": False,
            "event_id": ev_id,
            "new_category": "Pregnant",
            "expected_lambing_min_date": window["expected_lambing_min_date"],
            "expected_lambing_max_date": window["expected_lambing_max_date"],
        }

    return {
        "ok": True,
        "staged_confirmation": True,
        "event_id": ev_id,
        "current_category": cur_cat,
        "proposed_category": "Pregnant",
        "expected_lambing_min_date": window["expected_lambing_min_date"],
        "expected_lambing_max_date": window["expected_lambing_max_date"],
    }


def record_delivery_event(
    tag_no: str,
    delivery_date: date | str,
    newborn_tag_no: str | None = None,
    confirmation_mode: str = "ONE_CLICK_CONFIRM",
    confirmed_by: str = "admin",
    notes: str | None = None,
) -> dict[str, Any]:
    """Logs a lambing/delivery event and either transitions category to 'Ewes'
    immediately or stages a one-click confirmation pending user approval.
    """
    mode = (
        confirmation_mode
        if confirmation_mode in ALLOWED_CONFIRMATION_MODES
        else "ONE_CLICK_CONFIRM"
    )
    deliv_d = _to_iso_date(delivery_date)
    cur_cat, _ = get_current_category(tag_no)

    apply_now = mode == "IMMEDIATE"
    cat_after = "Ewes" if apply_now else cur_cat

    ok_ev, ev_id, err_ev = _insert_lifecycle_event(
        tag_no=tag_no,
        event_type="DELIVERED",
        event_date=deliv_d,
        newborn_tag_no=newborn_tag_no,
        category_before=cur_cat,
        category_after=cat_after,
        confirmation_mode=mode,
        confirmed_by=confirmed_by if apply_now else None,
        notes=notes,
    )
    if not ok_ev:
        return {"ok": False, "error": err_ev, "staged_confirmation": False}

    if apply_now:
        ok_tr, err_tr = apply_category_transition(
            tag_no=tag_no,
            target_category="Ewes",
            trigger_event_type="DELIVERED",
            trigger_event_id=ev_id,
            confirmation_mode=mode,
            confirmed_by=confirmed_by,
            notes=notes,
        )
        if not ok_tr:
            return {"ok": False, "error": err_tr, "staged_confirmation": False}
        return {
            "ok": True,
            "staged_confirmation": False,
            "event_id": ev_id,
            "new_category": "Ewes",
            "delivery_date": deliv_d,
        }

    return {
        "ok": True,
        "staged_confirmation": True,
        "event_id": ev_id,
        "current_category": cur_cat,
        "proposed_category": "Ewes",
        "delivery_date": deliv_d,
    }


def get_pending_one_click_confirmations() -> pd.DataFrame:
    """Returns logged pregnancy or delivery events whose category transition has not
    yet been confirmed under ONE_CLICK_CONFIRM.
    """
    return _read_df("""
        SELECT
            e.event_id,
            TRIM(e.tag_no) AS tag_no,
            TRIM(h.category) AS current_category,
            e.event_type,
            CASE
                WHEN e.event_type = 'PREG_TEST_POSITIVE' THEN 'Pregnant'
                WHEN e.event_type = 'DELIVERED' THEN 'Ewes'
                ELSE NULL
            END AS proposed_category,
            e.event_date,
            e.gestation_start_date,
            e.expected_lambing_min_date,
            e.expected_lambing_max_date,
            e.newborn_tag_no,
            e.confirmation_mode,
            e.notes
        FROM public.animal_lifecycle_events e
        LEFT JOIN public.herd h
            ON TRIM(h.tag_no) = TRIM(e.tag_no)
        WHERE e.confirmation_mode = 'ONE_CLICK_CONFIRM'
          AND e.confirmed_by IS NULL
          AND e.event_type IN ('PREG_TEST_POSITIVE', 'DELIVERED')
        ORDER BY e.event_date DESC, e.event_id DESC
        """)


def confirm_staged_event(
    event_id: int, confirmed_by: str = "admin"
) -> tuple[bool, str]:
    """One-click handler that applies the staged category change ('Pregnant' or 'Ewes')
    and writes the record to category_transition_history.
    """
    df_ev = _read_df(
        "SELECT * FROM public.animal_lifecycle_events WHERE event_id = %s LIMIT 1",
        (int(event_id),),
    )
    if df_ev.empty:
        return False, f"Lifecycle event #{event_id} not found."

    row = df_ev.iloc[0]
    tag_no = str(row["tag_no"]).strip()
    ev_type = str(row["event_type"]).strip()
    notes = row.get("notes")

    target_cat_map = {
        "PREG_TEST_POSITIVE": "Pregnant",
        "DELIVERED": "Ewes",
    }
    target_cat = target_cat_map.get(ev_type)
    if not target_cat:
        return False, f"Event type '{ev_type}' does not map to a category transition."

    return apply_category_transition(
        tag_no=tag_no,
        target_category=target_cat,
        trigger_event_type=ev_type,
        trigger_event_id=int(event_id),
        confirmation_mode="ONE_CLICK_CONFIRM",
        confirmed_by=confirmed_by,
        notes=str(notes) if pd.notna(notes) else None,
    )


def evaluate_mating_weight_status(weight_kg: float) -> str:
    w = float(weight_kg)
    if 35.0 <= w <= 38.0:
        return "READY_35_38KG"
    if w < 35.0:
        return "WEIGH_CHECK_UNDER_35KG"
    return "WEIGH_CHECK_OVER_38KG"


def record_mating_readiness_weight(
    tag_no: str,
    weight_kg: float,
    weigh_date: date | str | None = None,
    recorded_by: str = "admin",
    log_mating_exposed_if_ready: bool = False,
    notes: str | None = None,
) -> dict[str, Any]:
    """Records a 271-330d mating-readiness weight into public.mating_readiness_weights ONLY
    (does NOT write to growth_logs or weight_logs, which remain reserved for Fattening).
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
    readiness = evaluate_mating_weight_status(w_val)

    df_h = _read_df(
        "SELECT birth_date FROM public.herd WHERE TRIM(tag_no) = %s LIMIT 1",
        (clean_tag,),
    )
    age_days_val: int | None = None
    if not df_h.empty and pd.notna(df_h.iloc[0]["birth_date"]):
        b_date = _to_iso_date(str(df_h.iloc[0]["birth_date"]))
        age_days_val = int((w_date - b_date).days)

    ok_ins, err_ins = _write_sql(
        """
        INSERT INTO public.mating_readiness_weights (
            tag_no,
            weigh_date,
            weight_kg,
            age_days_at_weigh,
            readiness_status,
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
            readiness,
            recorded_by,
            notes,
        ),
    )
    if not ok_ins:
        return {"ok": False, "error": err_ins}

    if log_mating_exposed_if_ready and readiness == "READY_35_38KG":
        _insert_lifecycle_event(
            tag_no=clean_tag,
            event_type="MATING_EXPOSED",
            event_date=w_date,
            confirmation_mode="ONE_CLICK_CONFIRM",
            confirmed_by=recorded_by,
            notes=notes
            or f"Mating readiness confirmed at {w_val} kg (target 35-38 kg).",
        )

    return {
        "ok": True,
        "tag_no": clean_tag,
        "weigh_date": w_date,
        "weight_kg": w_val,
        "age_days_at_weigh": age_days_val,
        "readiness_status": readiness,
    }


def get_recent_mating_weights(limit: int = 50) -> pd.DataFrame:
    return _read_df(
        """
        SELECT
            weight_id,
            TRIM(tag_no) AS tag_no,
            weigh_date,
            weight_kg,
            age_days_at_weigh,
            readiness_status,
            recorded_by,
            notes,
            created_at
        FROM public.mating_readiness_weights
        ORDER BY weigh_date DESC, weight_id DESC
        LIMIT %s
        """,
        (int(limit),),
    )


def build_manager_followup_messages(lifecycle_df: pd.DataFrame) -> dict[str, str]:
    """Builds concise follow-up messages for the Farm Manager and Farm Operations Manager
    covering:
      1) Days 271-330 weighing check (35-38 kg mating readiness target; no pre-271 weighing)
      2) > 330 days past mating window re-check for unconfirmed (Small) (Female) tags
    """
    if lifecycle_df is None or lifecycle_df.empty:
        return {
            "weigh_271_330_msg": "No Active/Healthy (Small) (Female) tags currently in days 271-330.",
            "past_330_msg": "No Active/Healthy (Small) (Female) tags past 330 days without confirmed pregnancy.",
        }

    df_w = lifecycle_df[
        lifecycle_df.get("weigh_alert_271_330_required", False) == True
    ]  # noqa: E712
    w_tags = (
        [str(x) for x in df_w["tag_no"].dropna().tolist()]
        if "tag_no" in df_w.columns
        else []
    )

    df_p = lifecycle_df[
        lifecycle_df.get("past_mating_followup_330p", False) == True
    ]  # noqa: E712
    p_tags = (
        [str(x) for x in df_p["tag_no"].dropna().tolist()]
        if "tag_no" in df_p.columns
        else []
    )

    if w_tags:
        weigh_msg = (
            "To: Farm Manager & Farm Operations Manager | "
            "Action: Weigh Active/Healthy (Small) (Female) tags in Mating Period (Days 271-330) "
            "and check against the 35-38 kg target (no weighing required prior to Day 271). "
            f"Tags ({len(w_tags)}): {', '.join(w_tags)}."
        )
    else:
        weigh_msg = (
            "To: Farm Manager & Farm Operations Manager | "
            "No Active/Healthy (Small) (Female) tags are currently in the Days 271-330 weighing window."
        )

    if p_tags:
        past_msg = (
            "To: Farm Manager & Farm Operations Manager | "
            "Follow-Up Alert: Active/Healthy (Small) (Female) tags > 330 days with no confirmed pregnancy "
            "(Past Mating Window / Re-check). "
            f"Tags ({len(p_tags)}): {', '.join(p_tags)}."
        )
    else:
        past_msg = (
            "To: Farm Manager & Farm Operations Manager | "
            "No Active/Healthy (Small) (Female) tags are currently past 330 days without confirmed pregnancy."
        )

    return {
        "weigh_271_330_msg": weigh_msg,
        "past_330_msg": past_msg,
    }
