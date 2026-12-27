from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
import streamlit as st

try:
    import database as db
except Exception:
    db = None

from services import lifecycle_service as svc

try:
    from translations import t as _translate
except Exception:

    def _translate(text_key: str) -> str:
        return text_key


def t(key: str) -> str:
    translated = _translate(key)
    return translated if isinstance(translated, str) else str(translated)


def _is_ar() -> bool:
    return st.session_state.get("language", "English") == "العربية (Arabic)"


def _tr(en: str, ar: str) -> str:
    return ar if _is_ar() else en


@st.cache_data(ttl=15)
def load_female_lifecycle_df() -> pd.DataFrame:
    if db is None:
        return pd.DataFrame()
    sql = (
        "SELECT * FROM public.view_female_lifecycle_tracker "
        "ORDER BY category, age_days NULLS LAST, tag_no"
    )
    for fn_name in ("execute_custom_query", "run_query", "read_sql", "fetch_df"):
        fn = getattr(db, fn_name, None)
        if callable(fn):
            try:
                res = (
                    fn(sql, (), is_select=True)
                    if fn_name == "execute_custom_query"
                    else fn(sql)
                )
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


def _clear_lifecycle_caches() -> None:
    try:
        load_female_lifecycle_df.clear()
    except Exception:
        pass
    try:
        st.cache_data.clear()
    except Exception:
        pass


def _format_manager_messages_bilingual(df: pd.DataFrame) -> dict[str, str]:
    if df is None or df.empty:
        return {
            "weigh_271_330": _tr(
                "To: Farm Manager & Farm Operations Manager | No Active/Healthy (Small) (Female) tags are currently in Days 271-330.",
                "إلى: مدير المزرعة ومدير العمليات المزرعية | لا توجد حيوانات (إناث صغيرة - نشط/سليم) حالياً في فترة التزاوج (271-330 يوم).",
            ),
            "past_330": _tr(
                "To: Farm Manager & Farm Operations Manager | No Active/Healthy (Small) (Female) tags are past 330 days without confirmed pregnancy.",
                "إلى: مدير المزرعة ومدير العمليات المزرعية | لا توجد حيوانات (إناث صغيرة - نشط/سليم) تجاوزت 330 يوماً بدون تأكيد حمل.",
            ),
        }

    w_series = (
        df["weigh_alert_271_330_required"]
        if "weigh_alert_271_330_required" in df.columns
        else pd.Series(False, index=df.index)
    )
    p_series = (
        df["past_mating_followup_330p"]
        if "past_mating_followup_330p" in df.columns
        else pd.Series(False, index=df.index)
    )

    w_df = df[w_series == True]  # noqa: E712
    p_df = df[p_series == True]  # noqa: E712

    w_tags = (
        [str(x) for x in w_df["tag_no"].dropna().tolist()]
        if "tag_no" in w_df.columns
        else []
    )
    p_tags = (
        [str(x) for x in p_df["tag_no"].dropna().tolist()]
        if "tag_no" in p_df.columns
        else []
    )

    if w_tags:
        weigh_msg = _tr(
            f"To: Farm Manager & Farm Operations Manager | Weigh ONLY Active/Healthy (Small) (Female) tags in Days 271-330 and check against 35-38 kg target (no pre-271 weighing required). Tags ({len(w_tags)}): {', '.join(w_tags)}.",
            f"إلى: مدير المزرعة ومدير العمليات المزرعية | مطلوب وزن الحيوانات (إناث صغيرة - نشط/سليم) في فترة 271-330 يوماً فقط ومطابقتها مع وزن 35-38 كجم (لا يلزم وزن قبل يوم 271). الأرقام ({len(w_tags)}): {', '.join(w_tags)}.",
        )
    else:
        weigh_msg = _tr(
            "To: Farm Manager & Farm Operations Manager | No Active/Healthy (Small) (Female) tags are currently in Days 271-330.",
            "إلى: مدير المزرعة ومدير العمليات المزرعية | لا توجد حيوانات (إناث صغيرة - نشط/سليم) حالياً في فترة 271-330 يوماً.",
        )

    if p_tags:
        past_msg = _tr(
            f"To: Farm Manager & Farm Operations Manager | Follow-Up Alert: Active/Healthy (Small) (Female) tags > 330 days with no confirmed pregnancy (Past Mating Window / Re-check). Tags ({len(p_tags)}): {', '.join(p_tags)}.",
            f"إلى: مدير المزرعة ومدير العمليات المزرعية | تنبيه متابعة: حيوانات (إناث صغيرة - نشط/سليم) تجاوزت 330 يوماً بدون تأكيد حمل (تجاوز فترة التزاوج / إعادة فحص). الأرقام ({len(p_tags)}): {', '.join(p_tags)}.",
        )
    else:
        past_msg = _tr(
            "To: Farm Manager & Farm Operations Manager | No Active/Healthy (Small) (Female) tags are past 330 days without confirmed pregnancy.",
            "إلى: مدير المزرعة ومدير العمليات المزرعية | لا توجد حيوانات (إناث صغيرة - نشط/سليم) تجاوزت 330 يوماً بدون تأكيد حمل.",
        )

    return {"weigh_271_330": weigh_msg, "past_330": past_msg}


def _safe_col_series(df: pd.DataFrame, col: str, default: Any = "") -> pd.Series:
    if col in df.columns:
        return df[col]
    return pd.Series(default, index=df.index)


def render_female_lifecycle_section(confirmed_by: str = "admin") -> None:
    st.subheader(
        _tr(
            "Female Lifecycle, Mating Alerts (271-330d / >330d) & Ewes Production Tracker",
            "تتبع دورة حياة الإناث وتنبيهات التزاوج (271-330 يوم / >330 يوم) وإنتاج الأمهات",
        )
    )

    df = load_female_lifecycle_df()
    if df.empty:
        st.info(
            _tr(
                "No records found in view_female_lifecycle_tracker.",
                "لا توجد بيانات في عرض تتبع دورة حياة الإناث (view_female_lifecycle_tracker).",
            )
        )
        return

    cat_s = _safe_col_series(df, "category", "").astype(str).str.strip()
    stat_s = _safe_col_series(df, "status", "").astype(str).str.strip()
    weigh_s = _safe_col_series(df, "weigh_alert_271_330_required", False)
    past_s = _safe_col_series(df, "past_mating_followup_330p", False)

    active_small = df[(cat_s == "(Small) (Female)") & (stat_s == "Active/Healthy")]
    weigh_271_330_df = df[weigh_s == True]  # noqa: E712
    past_330_df = df[past_s == True]  # noqa: E712
    pregnant_all_df = df[cat_s == "Pregnant"].copy()
    pregnant_active_df = pregnant_all_df[
        _safe_col_series(pregnant_all_df, "status", "").astype(str).str.strip()
        == "Active/Healthy"
    ]
    active_ewes_df = df[(cat_s == "Ewes") & (stat_s == "Active/Healthy")]

    # 1. Summary KPIs (Including Pregnant Count)
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric(
        _tr("Active (Small) (Female)", "إناث صغيرة (نشط/سليم)"),
        str(len(active_small)),
    )
    k2.metric(
        _tr("Weigh Alert (271-330d)", "تنبيه وزن (271-330 يوم)"),
        str(len(weigh_271_330_df)),
    )
    k3.metric(
        _tr("Past Mating (>330d)", "تجاوز فترة التزاوج (>330 يوم)"),
        str(len(past_330_df)),
    )
    k4.metric(
        _tr("Pregnant (Active / Total)", "حوامل (نشط / إجمالي)"),
        f"{len(pregnant_active_df)} / {len(pregnant_all_df)}",
    )
    k5.metric(
        _tr("Active/Healthy Ewes", "أمهات نشطة/سليمة"),
        str(len(active_ewes_df)),
    )

    # 2. Manager Follow-Up Alerts (271-330d Weighing & >330d Past Mating)
    msgs = _format_manager_messages_bilingual(df)
    st.markdown(
        _tr(
            "### 1. Farm Manager & Farm Operations Manager Follow-Up Alerts",
            "### 1. تنبيهات المتابعة لمدير المزرعة ومدير العمليات المزرعية",
        )
    )

    if len(weigh_271_330_df) > 0:
        st.warning(msgs["weigh_271_330"])
        w_cols = [
            c
            for c in [
                "tag_no",
                "birth_date",
                "age_days",
                "lifecycle_stage",
                "latest_weight_kg",
                "last_weigh_date",
                "mating_readiness_status",
            ]
            if c in weigh_271_330_df.columns
        ]
        st.dataframe(weigh_271_330_df[w_cols], width="stretch", hide_index=True)
    else:
        st.success(msgs["weigh_271_330"])

    if len(past_330_df) > 0:
        st.error(msgs["past_330"])
        p_cols = [
            c
            for c in [
                "tag_no",
                "birth_date",
                "age_days",
                "lifecycle_stage",
                "latest_weight_kg",
                "mating_readiness_status",
            ]
            if c in past_330_df.columns
        ]
        st.dataframe(past_330_df[p_cols], width="stretch", hide_index=True)
    else:
        st.info(msgs["past_330"])

    with st.expander(
        _tr("Copyable Follow-Up Messages for Management", "رسائل جاهزة للنسخ للإدارة")
    ):
        st.text_area(
            _tr(
                "Days 271-330 Weighing Message (35-38 kg Target)",
                "رسالة وزن فترة 271-330 يوم (الهدف 35-38 كجم)",
            ),
            value=msgs["weigh_271_330"],
            height=75,
        )
        st.text_area(
            _tr(
                "Past Mating Window (>330 Days) Follow-Up Message",
                "رسالة متابعة ما بعد 330 يوماً",
            ),
            value=msgs["past_330"],
            height=75,
        )

    st.divider()

    # 3. Log Pregnancy (155-160d Window) or Delivery Event (Staged via ONE_CLICK_CONFIRM)
    st.markdown(
        _tr(
            "### 2. Log Pregnancy or Delivery Event (One-Click Confirmation)",
            "### 2. تسجيل تأكيد الحمل أو الولادة (تأكيد بنقرة واحدة)",
        )
    )
    candidate_tags = (
        df[stat_s == "Active/Healthy"]["tag_no"].astype(str).tolist()
        if "tag_no" in df.columns
        else []
    )
    if candidate_tags:
        col_ev1, col_ev2 = st.columns(2)

        with col_ev1:
            with st.form("stage_pregnancy_form"):
                st.caption(
                    _tr(
                        "Stage '(Small) (Female)' -> 'Pregnant' (calculates 155-160 day lambing window).",
                        "ترحيل '(Small) (Female)' إلى 'Pregnant' (يحسب نافذة الولادة 155-160 يوماً).",
                    )
                )
                p_tag = st.selectbox(
                    _tr("Tag #", "رقم الحيوان"),
                    options=candidate_tags,
                )
                p_date = st.date_input(
                    _tr("Pregnancy Confirmed Date", "تاريخ تأكيد الحمل"),
                    value=date.today(),
                    key="preg_conf_date",
                )
                g_start = st.date_input(
                    _tr("Gestation / Mating Start Date", "تاريخ بداية الحمل / التزاوج"),
                    value=date.today(),
                    key="preg_gest_start",
                )
                p_notes = st.text_input(_tr("Notes", "ملاحظات"), key="preg_notes_in")
                if st.form_submit_button(
                    _tr(
                        "Stage Pregnancy (Requires 1-Click Confirm)",
                        "تجهيز ترحيل الحمل (يتطلب تأكيداً)",
                    ),
                    type="primary",
                ):
                    res = svc.record_pregnancy_confirmation(
                        tag_no=p_tag,
                        pregnancy_date=p_date,
                        gestation_start_date=g_start,
                        confirmation_mode="ONE_CLICK_CONFIRM",
                        confirmed_by=confirmed_by,
                        notes=p_notes.strip() or None,
                    )
                    if res.get("ok"):
                        st.success(
                            _tr(
                                f"Staged Tag #{p_tag} -> Pregnant (Expected lambing: {res.get('expected_lambing_min_date')} to {res.get('expected_lambing_max_date')}). Confirm below.",
                                f"تم تجهيز الحيوان #{p_tag} للتحويل إلى Pregnant (الولادة المتوقعة: {res.get('expected_lambing_min_date')} إلى {res.get('expected_lambing_max_date')}). أكد بالأسفل.",
                            )
                        )
                        _clear_lifecycle_caches()
                        st.rerun()
                    else:
                        st.error(res.get("error", "Failed to stage pregnancy."))

        with col_ev2:
            with st.form("stage_delivery_form"):
                st.caption(
                    _tr(
                        "Stage 'Pregnant' -> 'Ewes' upon delivery/lambing.",
                        "ترحيل 'Pregnant' إلى 'Ewes' عند تسجيل الولادة.",
                    )
                )
                d_tag = st.selectbox(
                    _tr("Tag #", "رقم الحيوان"),
                    options=candidate_tags,
                    key="deliv_tag_sel",
                )
                d_date = st.date_input(
                    _tr("Delivery Date", "تاريخ الولادة"),
                    value=date.today(),
                    key="deliv_date_in",
                )
                nb_tag = st.text_input(
                    _tr("Newborn Lamb Tag # (Optional)", "رقم المولود (اختياري)"),
                    key="deliv_nb_tag",
                )
                d_notes = st.text_input(_tr("Notes", "ملاحظات"), key="deliv_notes_in")
                if st.form_submit_button(
                    _tr(
                        "Stage Delivery (Requires 1-Click Confirm)",
                        "تجهيز ترحيل الولادة (يتطلب تأكيداً)",
                    ),
                    type="primary",
                ):
                    res = svc.record_delivery_event(
                        tag_no=d_tag,
                        delivery_date=d_date,
                        newborn_tag_no=nb_tag.strip() or None,
                        confirmation_mode="ONE_CLICK_CONFIRM",
                        confirmed_by=confirmed_by,
                        notes=d_notes.strip() or None,
                    )
                    if res.get("ok"):
                        st.success(
                            _tr(
                                f"Staged Tag #{d_tag} -> Ewes (Delivery: {d_date}). Confirm below.",
                                f"تم تجهيز الحيوان #{d_tag} للتحويل إلى Ewes (تاريخ الولادة: {d_date}). أكد بالأسفل.",
                            )
                        )
                        _clear_lifecycle_caches()
                        st.rerun()
                    else:
                        st.error(res.get("error", "Failed to stage delivery."))

    # Pending One-Click Confirmations Queue
    pending_df = svc.get_pending_one_click_confirmations()
    if pending_df is not None and not pending_df.empty:
        st.markdown(
            _tr(
                "#### Pending One-Click Category Confirmations",
                "#### بانتظار التأكيد النهائي بنقرة واحدة لتغيير الفئة",
            )
        )
        st.dataframe(pending_df, width="stretch", hide_index=True)
        for _, prow in pending_df.iterrows():
            ev_id = int(prow["event_id"])
            ptag = str(prow["tag_no"])
            prop_cat = str(prow["proposed_category"])
            ev_dt = str(prow["event_date"])
            c_txt, c_btn = st.columns([3, 1])
            c_txt.write(
                _tr(
                    f"Event #{ev_id}: Tag #{ptag} -> **{prop_cat}** (Date: {ev_dt})",
                    f"الحدث #{ev_id}: الحيوان #{ptag} -> **{prop_cat}** (التاريخ: {ev_dt})",
                )
            )
            if c_btn.button(
                _tr("Confirm Change", "تأكيد التغيير"), key=f"confirm_lc_ev_{ev_id}"
            ):
                ok_c, err_c = svc.confirm_staged_event(ev_id, confirmed_by=confirmed_by)
                if ok_c:
                    _clear_lifecycle_caches()
                    st.rerun()
                else:
                    st.error(err_c)

    st.divider()

    # 4. Pregnant (155-160d Gestation) & Active/Healthy Ewes Production Tracker
    st.markdown(
        _tr(
            "### 3. Pregnant (155-160d Gestation) & Active/Healthy Ewes Production Tracker",
            "### 3. تتبع الحوامل (فترة 155-160 يوماً) ودورة إنتاج الأمهات (نشط/سليم)",
        )
    )

    due_155_160_df = pd.DataFrame()
    overdue_160p_df = pd.DataFrame()
    if not pregnant_all_df.empty:
        g_days = pd.to_numeric(
            _safe_col_series(pregnant_all_df, "gestation_day", pd.NA),
            errors="coerce",
        )
        g_stat = (
            _safe_col_series(pregnant_all_df, "gestation_window_status", "")
            .astype(str)
            .str.strip()
        )
        due_mask = g_days.between(155, 160, inclusive="both") | (
            g_stat == "Due Window (155-160d)"
        )
        over_mask = (g_days > 160) | (g_stat == "Overdue (>160d)")
        due_155_160_df = pregnant_all_df[due_mask]
        overdue_160p_df = pregnant_all_df[over_mask]

    # 155-160 Day Due-Soon Alert Banner
    if not due_155_160_df.empty:
        due_tags = (
            due_155_160_df["tag_no"].astype(str).tolist()
            if "tag_no" in due_155_160_df.columns
            else []
        )
        st.warning(
            _tr(
                f"Due-Soon Alert (Days 155-160 Lambing Window): {len(due_tags)} Pregnant tag(s) in expected delivery window: {', '.join(due_tags)}.",
                f"تنبيه قرب الولادة (نافذة 155-160 يوماً): يوجد {len(due_tags)} من الحوامل ضمن فترة الولادة المتوقعة: {', '.join(due_tags)}.",
            )
        )
    else:
        st.info(
            _tr(
                "Due-Soon Alert (Days 155-160): No Pregnant tags are currently inside the 155-160 day lambing window.",
                "تنبيه قرب الولادة (155-160 يوماً): لا توجد حيوانات حاملة ضمن نافذة 155-160 يوماً حالياً.",
            )
        )

    if not overdue_160p_df.empty:
        over_tags = (
            overdue_160p_df["tag_no"].astype(str).tolist()
            if "tag_no" in overdue_160p_df.columns
            else []
        )
        st.error(
            _tr(
                f"Overdue Gestation Alert (>160 Days): {len(over_tags)} Pregnant tag(s) past day 160: {', '.join(over_tags)}.",
                f"تنبيه تجاوز مدة الحمل (>160 يوماً): يوجد {len(over_tags)} من الحوامل تجاوزت 160 يوماً: {', '.join(over_tags)}.",
            )
        )

    col_f1, col_f2 = st.columns(2)
    report_scope = col_f1.radio(
        _tr("Report Cohort", "نطاق التقرير"),
        options=[
            _tr(
                "All (Pregnant + Active/Healthy Ewes)",
                "الكل (الحوامل + الأمهات النشطة/السليمة)",
            ),
            _tr("Pregnant (155-160d Gestation)", "الحوامل (فترة 155-160 يوماً)"),
            _tr("Active/Healthy Ewes", "الأمهات النشطة/السليمة"),
        ],
        horizontal=True,
        key="lc_prod_report_scope",
    )

    gest_filter_options = (
        "ALL_PREGNANT",
        "DUE_155_160",
        "OVERDUE_160P",
        "IN_GESTATION_LT155",
    )
    gest_filter_labels: dict[str, str] = {
        "ALL_PREGNANT": _tr("All Pregnant Tags", "جميع الحوامل"),
        "DUE_155_160": _tr("Due Soon (155-160 Days)", "قرب الولادة (155-160 يوماً)"),
        "OVERDUE_160P": _tr("Overdue (>160 Days)", "متأخرة (>160 يوماً)"),
        "IN_GESTATION_LT155": _tr(
            "In Gestation (<155 Days)", "في فترة الحمل (<155 يوماً)"
        ),
    }

    gest_filter = col_f2.selectbox(
        _tr("Pregnant Gestation Window Filter", "تصفية فترة الحمل للحيوانات الحاملة"),
        options=gest_filter_options,
        format_func=lambda code: gest_filter_labels.get(str(code), str(code)),
        key="lc_gest_window_filter",
    )

    filtered_preg_df = pregnant_all_df.copy()
    if not filtered_preg_df.empty and gest_filter != "ALL_PREGNANT":
        g_days_f = pd.to_numeric(
            _safe_col_series(filtered_preg_df, "gestation_day", pd.NA),
            errors="coerce",
        )
        g_stat_f = (
            _safe_col_series(filtered_preg_df, "gestation_window_status", "")
            .astype(str)
            .str.strip()
        )
        if gest_filter == "DUE_155_160":
            filtered_preg_df = filtered_preg_df[
                g_days_f.between(155, 160, inclusive="both")
                | (g_stat_f == "Due Window (155-160d)")
            ]
        elif gest_filter == "OVERDUE_160P":
            filtered_preg_df = filtered_preg_df[
                (g_days_f > 160) | (g_stat_f == "Overdue (>160d)")
            ]
        elif gest_filter == "IN_GESTATION_LT155":
            filtered_preg_df = filtered_preg_df[
                (g_days_f < 155) | (g_stat_f == "In Gestation (<155d)")
            ]

    prod_cols = [
        c
        for c in [
            "tag_no",
            "category",
            "status",
            "birth_date",
            "age_days",
            "lifecycle_stage",
            "gestation_day",
            "expected_lambing_min_date",
            "expected_lambing_max_date",
            "gestation_window_status",
            "total_confirmed_pregnancies",
            "total_deliveries",
            "last_delivery_date",
            "days_since_last_delivery",
            "ewe_production_cycle_status",
        ]
        if c in df.columns
    ]

    if report_scope.startswith("Pregnant") or report_scope.startswith("الحوامل"):
        report_df = filtered_preg_df
    elif report_scope.startswith("Active/Healthy") or report_scope.startswith(
        "الأمهات"
    ):
        report_df = active_ewes_df
    else:
        report_df = pd.concat([filtered_preg_df, active_ewes_df], ignore_index=True)

    if not report_df.empty:
        st.dataframe(report_df[prod_cols], width="stretch", hide_index=True)
    else:
        st.info(
            _tr(
                "No records match the selected cohort and gestation window filter.",
                "لا توجد سجلات مطابقة للنطاق ومرشح فترة الحمل المحددين.",
            )
        )

    all_tags = df["tag_no"].astype(str).tolist() if "tag_no" in df.columns else []
    if all_tags:
        lookup_tag = st.selectbox(
            _tr(
                "Inspect Single Tag # (Table View)", "فحص حيوان محدد برقم التاج (جدول)"
            ),
            options=all_tags,
            key="lc_lookup_tag",
        )
        tag_row = df[df["tag_no"].astype(str) == str(lookup_tag)].iloc[0].to_dict()
        detail_df = pd.DataFrame(
            [
                {"Field": str(k), "Value": "" if pd.isna(v) else str(v)}
                for k, v in tag_row.items()
            ]
        )
        st.dataframe(detail_df, width="stretch", hide_index=True)
