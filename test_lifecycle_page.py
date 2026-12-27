import streamlit as st
import pandas as pd
from datetime import date

import lifecycle_service as svc
import lifecycle_ui as ui

try:
    from translations import init_language_state, apply_rtl_styling

    init_language_state()
    apply_rtl_styling()
except Exception:
    pass

st.set_page_config(
    page_title="Female Lifecycle Test Lab",
    page_icon="🧪",
    layout="wide",
)


def _is_ar() -> bool:
    return st.session_state.get("language", "English") == "العربية (Arabic)"


def _tr(en: str, ar: str) -> str:
    return ar if _is_ar() else en


def _render_tab1_mating_weight_fallback(
    df: pd.DataFrame,
    recorded_by: str = "admin",
    key_prefix: str = "tab1_mating_wt",
) -> None:
    st.markdown(
        _tr(
            "#### Record Mating Readiness Weight (Days 271-330 Only — Separate from Fattening `growth_logs`)",
            "#### تسجيل وزن الجاهزية للتزاوج (فترة 271-330 يوماً فقط — منفصل عن سجل التسمين `growth_logs`)",
        )
    )
    weigh_s = ui._safe_col_series(df, "weigh_alert_271_330_required", False)
    due_weigh_df = df[weigh_s == True].copy()  # noqa: E712

    if due_weigh_df.empty:
        st.info(
            _tr(
                "No Active/Healthy (Small) (Female) tags are currently awaiting a Days 271-330 mating weight.",
                "لا توجد حيوانات (إناث صغيرة - نشط/سليم) بانتظار تسجيل وزن التزاوج (271-330 يوماً) حالياً.",
            )
        )
        return

    tag_options = due_weigh_df["tag_no"].astype(str).tolist()
    with st.form(f"{key_prefix}_form"):
        c1, c2, c3 = st.columns([2, 1, 1])
        sel_tag = c1.selectbox(
            _tr("Tag # (Days 271-330 Queue)", "رقم الحيوان (قائمة 271-330 يوماً)"),
            options=tag_options,
            key=f"{key_prefix}_tag",
        )
        w_date = c2.date_input(
            _tr("Weigh Date", "تاريخ الوزن"),
            value=date.today(),
            key=f"{key_prefix}_date",
        )
        w_kg = c3.number_input(
            _tr("Weight (kg) — Target 35–38 kg", "الوزن (كجم) — المستهدف 35–38 كجم"),
            min_value=1.0,
            max_value=150.0,
            value=36.5,
            step=0.5,
            key=f"{key_prefix}_kg",
        )
        c4, c5 = st.columns([2, 1])
        w_notes = c4.text_input(
            _tr("Notes (Optional)", "ملاحظات (اختياري)"),
            key=f"{key_prefix}_notes",
        )
        auto_expose = c5.checkbox(
            _tr(
                "Also log MATING_EXPOSED if 35–38 kg",
                "تسجيل جاهزية التزاوج تلقائياً إذا كان الوزن 35–38 كجم",
            ),
            value=True,
            key=f"{key_prefix}_auto_expose",
        )
        if st.form_submit_button(
            _tr("Save Mating Weight (Mating Table Only)", "حفظ وزن التزاوج"),
            type="primary",
        ):
            record_fn = getattr(svc, "record_mating_readiness_weight", None)
            if callable(record_fn):
                res = record_fn(
                    tag_no=sel_tag,
                    weight_kg=w_kg,
                    weigh_date=w_date,
                    recorded_by=recorded_by,
                    log_mating_exposed_if_ready=auto_expose,
                    notes=w_notes.strip() or None,
                )
                if isinstance(res, dict) and res.get("ok"):
                    st.success(
                        _tr(
                            f"Saved mating weight {res['weight_kg']} kg for Tag #{res['tag_no']} -> {res['readiness_status']}.",
                            f"تم حفظ وزن التزاوج {res['weight_kg']} كجم للحيوان #{res['tag_no']} -> {res['readiness_status']}.",
                        )
                    )
                    ui._clear_lifecycle_caches()
                    st.rerun()
                else:
                    error_message = (
                        res.get("error", "Failed to save mating weight.")
                        if isinstance(res, dict)
                        else "Failed to save mating weight."
                    )
                    st.error(error_message)
            else:
                st.warning(
                    _tr(
                        "Add record_mating_readiness_weight to lifecycle_service.py to enable database saving.",
                        "أضف دالة record_mating_readiness_weight إلى lifecycle_service.py لتفعيل الحفظ في قاعدة البيانات.",
                    )
                )


st.title(
    _tr(
        "🧪 Female Lifecycle & Breeding Test Lab",
        "🧪 مختبر اختبار دورة حياة الإناث والتناسل",
    )
)
st.caption(
    _tr(
        "Tabbed workspace for view_female_lifecycle_tracker, 271-330d weighing alerts (35-38 kg), "
        ">330d alerts, 155-160d gestation, one-click category confirmations, and Ewes production tracking.",
        "واجهة مبوبة لاختبار عرض تتبع الإناث، تنبيهات الوزن (271-330 يوم، 35-38 كجم)، "
        "تنبيهات ما بعد 330 يوماً، الحمل (155-160 يوماً)، التأكيد بنقرة واحدة، وتتبع إنتاج الأمهات.",
    )
)

top_c1, top_c2 = st.columns([1, 3])
operator_name = top_c1.text_input(
    _tr("Confirmed By (User / Role)", "المعتمد بواسطة (المستخدم / الدور)"),
    value="admin",
    key="test_lab_confirmed_by",
)
confirmed_by = operator_name.strip() or "admin"

df_all = ui.load_female_lifecycle_df()
if df_all.empty:
    st.info(
        _tr(
            "No records found in public.view_female_lifecycle_tracker.",
            "لا توجد سجلات في public.view_female_lifecycle_tracker.",
        )
    )
    st.stop()

# Pinned Summary KPI Strip across all tabs
cat_s = ui._safe_col_series(df_all, "category", "").astype(str).str.strip()
stat_s = ui._safe_col_series(df_all, "status", "").astype(str).str.strip()
weigh_s = ui._safe_col_series(df_all, "weigh_alert_271_330_required", False)
past_s = ui._safe_col_series(df_all, "past_mating_followup_330p", False)

active_small = df_all[(cat_s == "(Small) (Female)") & (stat_s == "Active/Healthy")]
weigh_271_330_df = df_all[weigh_s == True]  # noqa: E712
past_330_df = df_all[past_s == True]  # noqa: E712
pregnant_all_df = df_all[cat_s == "Pregnant"].copy()
pregnant_active_df = pregnant_all_df[
    ui._safe_col_series(pregnant_all_df, "status", "").astype(str).str.strip()
    == "Active/Healthy"
]
active_ewes_df = df_all[(cat_s == "Ewes") & (stat_s == "Active/Healthy")]

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric(
    _tr("Active (Small) (Female)", "إناث صغيرة (نشط/سليم)"), str(len(active_small))
)
k2.metric(
    _tr("Weigh Alert (271-330d)", "تنبيه وزن (271-330 يوم)"), str(len(weigh_271_330_df))
)
k3.metric(
    _tr("Past Mating (>330d)", "تجاوز فترة التزاوج (>330 يوم)"), str(len(past_330_df))
)
k4.metric(
    _tr("Pregnant (Active / Total)", "حوامل (نشط / إجمالي)"),
    f"{len(pregnant_active_df)} / {len(pregnant_all_df)}",
)
k5.metric(_tr("Active/Healthy Ewes", "أمهات نشطة/سليمة"), str(len(active_ewes_df)))

tab_alerts, tab_staging, tab_prod, tab_audit = st.tabs(
    [
        _tr(
            "1. Alerts & Weighing (271-330d / >330d)",
            "1. التنبيهات والوزن (271-330 / >330)",
        ),
        _tr("2. Pregnancy & Delivery (1-Click)", "2. الحمل والولادة (تأكيد بنقرة)"),
        _tr("3. Pregnant & Ewes Tracker", "3. تتبع الحوامل والأمهات"),
        _tr("4. Full Herd & Audit Trail", "4. سجل القطيع الكامل والتدقيق"),
    ]
)

# ---------------------------------------------------------------------------
# Tab 1: Manager Follow-Up Alerts (271-330d Weighing & >330d Past Mating) + Form
# ---------------------------------------------------------------------------
with tab_alerts:
    msgs = ui._format_manager_messages_bilingual(df_all)
    st.subheader(
        _tr(
            "Farm Manager & Farm Operations Manager Follow-Up Alerts",
            "تنبيهات المتابعة لمدير المزرعة ومدير العمليات المزرعية",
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
            key="tab1_weigh_msg",
        )
        st.text_area(
            _tr(
                "Past Mating Window (>330 Days) Follow-Up Message",
                "رسالة متابعة ما بعد 330 يوماً",
            ),
            value=msgs["past_330"],
            height=75,
            key="tab1_past_msg",
        )

    st.divider()
    render_ui_weight_fn = getattr(ui, "render_mating_weight_entry_section", None)
    if callable(render_ui_weight_fn):
        render_ui_weight_fn(
            df=df_all,
            recorded_by=confirmed_by,
            key_prefix="tab1_mating_wt",
        )
    else:
        _render_tab1_mating_weight_fallback(
            df=df_all,
            recorded_by=confirmed_by,
            key_prefix="tab1_mating_wt",
        )

# ---------------------------------------------------------------------------
# Tab 2: Stage Pregnancy (155-160d) & Delivery + One-Click Confirmation
# ---------------------------------------------------------------------------
with tab_staging:
    st.subheader(
        _tr(
            "Log Pregnancy or Delivery Event (One-Click Confirmation)",
            "تسجيل تأكيد الحمل أو الولادة (تأكيد بنقرة واحدة)",
        )
    )
    candidate_tags = (
        df_all[stat_s == "Active/Healthy"]["tag_no"].astype(str).tolist()
        if "tag_no" in df_all.columns
        else []
    )

    if candidate_tags:
        col_ev1, col_ev2 = st.columns(2)

        with col_ev1:
            with st.form("tab2_stage_pregnancy_form"):
                st.caption(
                    _tr(
                        "Stage '(Small) (Female)' -> 'Pregnant' (calculates 155-160 day lambing window).",
                        "ترحيل '(Small) (Female)' إلى 'Pregnant' (يحسب نافذة الولادة 155-160 يوماً).",
                    )
                )
                p_tag = st.selectbox(
                    _tr("Tag #", "رقم الحيوان"),
                    options=candidate_tags,
                    key="tab2_preg_tag",
                )
                p_date = st.date_input(
                    _tr("Pregnancy Confirmed Date", "تاريخ تأكيد الحمل"),
                    key="tab2_preg_date",
                )
                g_start = st.date_input(
                    _tr("Gestation / Mating Start Date", "تاريخ بداية الحمل / التزاوج"),
                    key="tab2_gest_start",
                )
                p_notes = st.text_input(_tr("Notes", "ملاحظات"), key="tab2_preg_notes")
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
                        ui._clear_lifecycle_caches()
                        st.rerun()
                    else:
                        st.error(res.get("error", "Failed to stage pregnancy."))

        with col_ev2:
            with st.form("tab2_stage_delivery_form"):
                st.caption(
                    _tr(
                        "Stage 'Pregnant' -> 'Ewes' upon delivery/lambing.",
                        "ترحيل 'Pregnant' إلى 'Ewes' عند تسجيل الولادة.",
                    )
                )
                d_tag = st.selectbox(
                    _tr("Tag #", "رقم الحيوان"),
                    options=candidate_tags,
                    key="tab2_deliv_tag",
                )
                d_date = st.date_input(
                    _tr("Delivery Date", "تاريخ الولادة"), key="tab2_deliv_date"
                )
                nb_tag = st.text_input(
                    _tr("Newborn Lamb Tag # (Optional)", "رقم المولود (اختياري)"),
                    key="tab2_nb_tag",
                )
                d_notes = st.text_input(_tr("Notes", "ملاحظات"), key="tab2_deliv_notes")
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
                        ui._clear_lifecycle_caches()
                        st.rerun()
                    else:
                        st.error(res.get("error", "Failed to stage delivery."))

    pending_df = svc.get_pending_one_click_confirmations()
    st.markdown(
        _tr(
            "#### Pending One-Click Category Confirmations",
            "#### بانتظار التأكيد النهائي بنقرة واحدة لتغيير الفئة",
        )
    )
    if pending_df is not None and not pending_df.empty:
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
                _tr("Confirm Change", "تأكيد التغيير"), key=f"tab2_confirm_ev_{ev_id}"
            ):
                ok_c, err_c = svc.confirm_staged_event(ev_id, confirmed_by=confirmed_by)
                if ok_c:
                    ui._clear_lifecycle_caches()
                    st.rerun()
                else:
                    st.error(err_c)
    else:
        st.info(
            _tr(
                "No staged events waiting for one-click confirmation.",
                "لا توجد أحداث مرحلة بانتظار التأكيد بنقرة واحدة.",
            )
        )

# ---------------------------------------------------------------------------
# Tab 3: Pregnant (155-160d) & Active/Healthy Ewes Tracker + Update Form
# ---------------------------------------------------------------------------
with tab_prod:
    st.subheader(
        _tr(
            "Pregnant (155-160d Gestation) & Active/Healthy Ewes Production Tracker",
            "تتبع الحوامل (فترة 155-160 يوماً) ودورة إنتاج الأمهات (نشط/سليم)",
        )
    )

    # Compute Pregnant > 140d and Ewes <= 60d (Nursing) counts
    preg_gt_140_df = pd.DataFrame()
    if not pregnant_all_df.empty:
        g_days_kpi = pd.to_numeric(
            ui._safe_col_series(pregnant_all_df, "gestation_day", pd.NA),
            errors="coerce",
        )
        preg_gt_140_df = pregnant_all_df[g_days_kpi > 140]

    ewes_le_60_df = pd.DataFrame()
    if not active_ewes_df.empty:
        d_since_kpi = pd.to_numeric(
            ui._safe_col_series(active_ewes_df, "days_since_last_delivery", pd.NA),
            errors="coerce",
        )
        ewes_le_60_df = active_ewes_df[d_since_kpi.between(0, 60, inclusive="both")]

    t3_k1, t3_k2, t3_k3, t3_k4 = st.columns(4)
    t3_k1.metric(
        _tr("Pregnant (Active / Total)", "حوامل (نشط / إجمالي)"),
        f"{len(pregnant_active_df)} / {len(pregnant_all_df)}",
    )
    t3_k2.metric(
        _tr("Pregnant > 140d (Late Gestation)", "حوامل > 140 يوم"),
        str(len(preg_gt_140_df)),
    )
    t3_k3.metric(
        _tr("Active/Healthy Ewes", "أمهات نشطة/سليمة"),
        str(len(active_ewes_df)),
    )
    t3_k4.metric(
        _tr("Ewes <= 60d (Nursing)", "أمهات <= 60 يوم (رضاعة)"),
        str(len(ewes_le_60_df)),
    )

    due_155_160_df = pd.DataFrame()
    overdue_160p_df = pd.DataFrame()
    if not pregnant_all_df.empty:
        g_days = pd.to_numeric(
            ui._safe_col_series(pregnant_all_df, "gestation_day", pd.NA),
            errors="coerce",
        )
        g_stat = (
            ui._safe_col_series(pregnant_all_df, "gestation_window_status", "")
            .astype(str)
            .str.strip()
        )
        due_mask = g_days.between(155, 160, inclusive="both") | (
            g_stat == "Due Window (155-160d)"
        )
        over_mask = (g_days > 160) | (g_stat == "Overdue (>160d)")
        due_155_160_df = pregnant_all_df[due_mask]
        overdue_160p_df = pregnant_all_df[over_mask]

    if not due_155_160_df.empty:
        due_tags = due_155_160_df["tag_no"].astype(str).tolist()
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
        over_tags = overdue_160p_df["tag_no"].astype(str).tolist()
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
        key="tab3_report_scope",
    )

    gest_filter_options = (
        "ALL_PREGNANT",
        "GT_140",
        "DUE_155_160",
        "OVERDUE_160P",
        "IN_GESTATION_LT155",
    )
    gest_filter_labels = {
        "ALL_PREGNANT": _tr("All Pregnant Tags", "جميع الحوامل"),
        "GT_140": _tr("Exceeded 140 Days (>140d)", "تجاوزت 140 يوماً (>140 يوم)"),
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
        key="tab3_gest_filter",
    )

    filtered_preg_df = pregnant_all_df.copy()
    if not filtered_preg_df.empty and gest_filter != "ALL_PREGNANT":
        g_days_f = pd.to_numeric(
            ui._safe_col_series(filtered_preg_df, "gestation_day", pd.NA),
            errors="coerce",
        )
        g_stat_f = (
            ui._safe_col_series(filtered_preg_df, "gestation_window_status", "")
            .astype(str)
            .str.strip()
        )
        if gest_filter == "GT_140":
            filtered_preg_df = filtered_preg_df[g_days_f > 140]
        elif gest_filter == "DUE_155_160":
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
        if c in df_all.columns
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

    st.divider()
    st.markdown(
        _tr(
            "#### Update Pregnant Gestation Start or Ewe Delivery Date",
            "#### تحديث تاريخ بداية الحمل للحوامل أو تاريخ الولادة للأمهات",
        )
    )

    upd_c1, upd_c2 = st.columns(2)
    preg_tags_list = (
        pregnant_all_df["tag_no"].astype(str).tolist()
        if not pregnant_all_df.empty and "tag_no" in pregnant_all_df.columns
        else []
    )
    ewes_tags_list = (
        active_ewes_df["tag_no"].astype(str).tolist()
        if not active_ewes_df.empty and "tag_no" in active_ewes_df.columns
        else []
    )

    with upd_c1:
        with st.form("tab3_update_gestation_form"):
            st.caption(
                _tr(
                    "Log/update gestation start date for a Pregnant tag (updates gestation_day, >140d count, and 155-160d lambing dates).",
                    "تسجيل/تحديث تاريخ بداية الحمل لحيوان حامل (يحدث أيام الحمل، >140 يوماً، وموعد الولادة 155-160 يوماً).",
                )
            )
            if preg_tags_list:
                u_preg_tag = st.selectbox(
                    _tr("Pregnant Tag #", "رقم الحيوان الحامل"),
                    options=preg_tags_list,
                    key="tab3_u_preg_tag",
                )
                u_gest_start = st.date_input(
                    _tr("Gestation / Mating Start Date", "تاريخ بداية الحمل / التزاوج"),
                    key="tab3_u_gest_start",
                )
                u_preg_conf = st.date_input(
                    _tr("Confirmation Date", "تاريخ التأكيد"),
                    key="tab3_u_preg_conf",
                )
                u_preg_notes = st.text_input(
                    _tr("Notes", "ملاحظات"),
                    key="tab3_u_preg_notes",
                )
                if st.form_submit_button(
                    _tr("Save Gestation Start Date", "حفظ تاريخ بداية الحمل"),
                    type="primary",
                ):
                    ok_ins, _, err_ins = svc._insert_lifecycle_event(
                        tag_no=u_preg_tag,
                        event_type="PREG_TEST_POSITIVE",
                        event_date=u_preg_conf,
                        gestation_start_date=u_gest_start,
                        expected_lambing_min_date=svc.compute_gestation_window(u_gest_start)["expected_lambing_min_date"],  # type: ignore[arg-type]
                        expected_lambing_max_date=svc.compute_gestation_window(u_gest_start)["expected_lambing_max_date"],  # type: ignore[arg-type]
                        category_before="Pregnant",
                        category_after="Pregnant",
                        confirmation_mode="IMMEDIATE",
                        confirmed_by=confirmed_by,
                        notes=u_preg_notes.strip()
                        or "Updated gestation start date from Tab 3.",
                    )
                    if ok_ins:
                        st.success(
                            _tr(
                                f"Updated gestation start date for Pregnant Tag #{u_preg_tag}.",
                                f"تم تحديث تاريخ بداية الحمل للحيوان الحامل #{u_preg_tag}.",
                            )
                        )
                        ui._clear_lifecycle_caches()
                        st.rerun()
                    else:
                        st.error(err_ins or "Failed to save gestation start date.")
            else:
                st.info(
                    _tr(
                        "No Pregnant tags available to update.",
                        "لا توجد حيوانات حاملة متاحة للتحديث.",
                    )
                )

    with upd_c2:
        with st.form("tab3_update_delivery_form"):
            st.caption(
                _tr(
                    "Log/update delivery date for an Active/Healthy Ewe (updates last_delivery_date and <=60d nursing count).",
                    "تسجيل/تحديث تاريخ الولادة لأم نشطة/سليمة (يحدث آخر ولادة وعدد الرضاعة <= 60 يوماً).",
                )
            )
            if ewes_tags_list:
                u_ewe_tag = st.selectbox(
                    _tr("Active/Healthy Ewe Tag #", "رقم الأم (نشط/سليم)"),
                    options=ewes_tags_list,
                    key="tab3_u_ewe_tag",
                )
                u_deliv_date = st.date_input(
                    _tr("Delivery / Lambing Date", "تاريخ الولادة"),
                    key="tab3_u_deliv_date",
                )
                u_nb_tag = st.text_input(
                    _tr("Newborn Lamb Tag # (Optional)", "رقم المولود (اختياري)"),
                    key="tab3_u_nb_tag",
                )
                u_ewe_notes = st.text_input(
                    _tr("Notes", "ملاحظات"),
                    key="tab3_u_ewe_notes",
                )
                if st.form_submit_button(
                    _tr("Save Ewe Delivery Date", "حفظ تاريخ الولادة"),
                    type="primary",
                ):
                    ok_d, _, err_d = svc._insert_lifecycle_event(
                        tag_no=u_ewe_tag,
                        event_type="DELIVERED",
                        event_date=u_deliv_date,
                        newborn_tag_no=u_nb_tag.strip() or None,
                        category_before="Ewes",
                        category_after="Ewes",
                        confirmation_mode="IMMEDIATE",
                        confirmed_by=confirmed_by,
                        notes=u_ewe_notes.strip()
                        or "Updated delivery date from Tab 3.",
                    )
                    if ok_d:
                        st.success(
                            _tr(
                                f"Saved delivery date {u_deliv_date} for Ewe Tag #{u_ewe_tag}.",
                                f"تم حفظ تاريخ الولادة {u_deliv_date} للأم #{u_ewe_tag}.",
                            )
                        )
                        ui._clear_lifecycle_caches()
                        st.rerun()
                    else:
                        st.error(err_d or "Failed to save delivery date.")
            else:
                st.info(
                    _tr(
                        "No Active/Healthy Ewes available to update.",
                        "لا توجد أمهات نشطة/سليمة متاحة للتحديث.",
                    )
                )


# ---------------------------------------------------------------------------
# Tab 4: Full Lifecycle Tracker Table & Audit Logs
# ---------------------------------------------------------------------------
with tab_audit:
    st.subheader(
        _tr(
            "Full Lifecycle Tracker Table (view_female_lifecycle_tracker)",
            "جدول تتبع دورة الحياة الكامل (view_female_lifecycle_tracker)",
        )
    )

    c1, c2, c3 = st.columns(3)
    cats = ["ALL"] + sorted(df_all["category"].dropna().astype(str).unique().tolist())
    statuses = ["ALL"] + sorted(df_all["status"].dropna().astype(str).unique().tolist())
    stages = ["ALL"] + sorted(
        df_all["lifecycle_stage"].dropna().astype(str).unique().tolist()
    )

    sel_cat = c1.selectbox(
        _tr("Filter by Category", "تصفية حسب الفئة"), cats, key="tab4_cat"
    )
    sel_stat = c2.selectbox(
        _tr("Filter by Status", "تصفية حسب الحالة"), statuses, key="tab4_stat"
    )
    sel_stage = c3.selectbox(
        _tr("Filter by Lifecycle Stage", "تصفية حسب مرحلة الدورة"),
        stages,
        key="tab4_stage",
    )

    df_filt = df_all.copy()
    if sel_cat != "ALL":
        df_filt = df_filt[df_filt["category"].astype(str) == sel_cat]
    if sel_stat != "ALL":
        df_filt = df_filt[df_filt["status"].astype(str) == sel_stat]
    if sel_stage != "ALL":
        df_filt = df_filt[df_filt["lifecycle_stage"].astype(str) == sel_stage]

    st.write(
        _tr(
            f"Showing **{len(df_filt)}** of **{len(df_all)}** records.",
            f"عرض **{len(df_filt)}** من أصل **{len(df_all)}** سجل.",
        )
    )
    st.dataframe(df_filt, width="stretch", hide_index=True)

    st.divider()
    st.subheader(
        _tr(
            "Audit Trail: Category Transition History & Lifecycle Events",
            "سجل التدقيق: تاريخ انتقال الفئات وأحداث دورة الحياة",
        )
    )
    col_h1, col_h2 = st.columns(2)

    with col_h1:
        st.caption("public.category_transition_history")
        df_hist = svc._read_df(
            "SELECT * FROM public.category_transition_history ORDER BY transitioned_at DESC, transition_id DESC LIMIT 30"
        )
        if not df_hist.empty:
            st.dataframe(df_hist, width="stretch", hide_index=True)
        else:
            st.info(
                _tr(
                    "No confirmed category transitions logged yet.",
                    "لم يتم تسجيل أي انتقالات فئة مؤكدة بعد.",
                )
            )

    with col_h2:
        st.caption("public.animal_lifecycle_events")
        df_ev = svc._read_df(
            "SELECT * FROM public.animal_lifecycle_events ORDER BY created_at DESC, event_id DESC LIMIT 30"
        )
        if not df_ev.empty:
            st.dataframe(df_ev, width="stretch", hide_index=True)
        else:
            st.info(
                _tr(
                    "No lifecycle events logged yet.",
                    "لم يتم تسجيل أي أحداث دورة حياة بعد.",
                )
            )
