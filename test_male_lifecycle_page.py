from datetime import date
import pandas as pd
import streamlit as st

import male_lifecycle_service as msvc
import male_lifecycle_ui as mui

try:
    from translations import init_language_state, apply_rtl_styling

    init_language_state()
    apply_rtl_styling()
except Exception:
    pass

st.set_page_config(
    page_title="(Small) (Male) Lifecycle Lab",
    page_icon="🐏",
    layout="wide",
)

tr = mui.tr

st.title(
    tr(
        "🐏 (Small) (Male) Lifecycle & Age-Stage Lab",
        "🐏 مختبر دورة حياة الذكور الصغيرة ومراحل الأعمار",
    )
)
st.caption(
    tr(
        "Checkpoint weights write to public.male_checkpoint_weights (weight_logs stays dedicated to Fattening/initial seed). "
        "Transitions stage via ONE_CLICK_CONFIRM into Fattening, Permanant Sire, Sold, or Slaughtered.",
        "تسجيل أوزان المراحل في public.male_checkpoint_weights (سجل weight_logs مخصص للتسمين والتغذية الأولية). "
        "الترحيل يتم بتأكيد بنقرة واحدة إلى Fattening أو Permanant Sire أو Sold أو Slaughtered.",
    )
)

confirmed_by = (
    st.text_input(
        tr("Confirmed By (User / Role)", "المعتمد بواسطة (المستخدم / الدور)"),
        value="admin",
        key="male_lab_confirmed_by",
    ).strip()
    or "admin"
)

df_male = mui.load_male_lifecycle_df()
if df_male.empty:
    st.info(
        tr(
            "No (Small) (Male) records found in public.view_male_lifecycle_tracker.",
            "لا توجد سجلات (Small) (Male) في public.view_male_lifecycle_tracker.",
        )
    )
    st.stop()

stat_s = mui.safe_col(df_male, "status", "").astype(str).str.strip()
active_male = df_male[stat_s == "Active/Healthy"].copy()
age_num = pd.to_numeric(mui.safe_col(active_male, "age_days", pd.NA), errors="coerce")
w_num = pd.to_numeric(
    mui.safe_col(active_male, "latest_weight_kg", pd.NA), errors="coerce"
)

# Age-Group Cohorts (Active/Healthy Small Males)
age_0_60 = active_male[age_num.between(0, 60, inclusive="both")]
age_61_150 = active_male[age_num.between(61, 150, inclusive="both")]
age_151_240 = active_male[age_num.between(151, 240, inclusive="both")]
age_241_300 = active_male[age_num.between(241, 300, inclusive="both")]
age_gt_300 = active_male[age_num > 300]

# Weight-Tier Cohorts (Active/Healthy Small Males)
lt_35 = active_male[w_num < 35.0]
t_35_40 = active_male[(w_num >= 35.0) & (w_num <= 40.0)]
t_40_45 = active_male[(w_num > 40.0) & (w_num <= 45.0)]
gt_45 = active_male[w_num > 45.0]
gt_47 = active_male[w_num > 47.0]

culling_df = active_male[
    mui.safe_col(active_male, "low_adg_culling_alert", False) == True
]  # noqa: E712
overdue_df = active_male[
    mui.safe_col(active_male, "overdue_decision_alert_300p", False) == True
]  # noqa: E712

# Top KPI Strip: Tag # Counts by Age Group
ak1, ak2, ak3, ak4, ak5 = st.columns(5)
ak1.metric(
    tr("0–60d (Nursing)", "0–60 يوم (رضاعة)"),
    str(len(age_0_60)),
)
ak2.metric(
    tr("61–150d (Early Feeding)", "61–150 يوم (تغذية مبكرة)"),
    str(len(age_61_150)),
)
ak3.metric(
    tr("151–240d (Growing / Eval)", "151–240 يوم (نمو / تقييم)"),
    str(len(age_151_240)),
)
ak4.metric(
    tr("241–300d (Decision / Finish)", "241–300 يوم (قرار / إنهاء)"),
    str(len(age_241_300)),
)
ak5.metric(
    tr("> 300d (Overdue Decision)", "> 300 يوم (متأخر عن القرار)"),
    str(len(age_gt_300)),
)

tab1, tab2, tab3, tab4 = st.tabs(
    [
        tr("1. Alerts & Checkpoint Weight", "1. التنبيهات وتسجيل الوزن"),
        tr("2. Transitions (1-Click)", "2. الترحيل (تأكيد بنقرة)"),
        tr(
            "3. Age Stages, Weight Tiers & ADG",
            "3. مراحل العمر وشرائح الوزن ومعدل النمو",
        ),
        tr("4. Full Male Herd & Audit Trail", "4. سجل الذكور الكامل والتدقيق"),
    ]
)

with tab1:
    msgs = msvc.build_male_manager_alerts(df_male)
    st.subheader(
        tr(
            "Farm Manager & Farm Operations Manager Alerts",
            "تنبيهات مدير المزرعة ومدير العمليات المزرعية",
        )
    )

    if not culling_df.empty:
        st.error(msgs["culling_alert"])
        st.dataframe(
            culling_df[
                [
                    "tag_no",
                    "age_days",
                    "male_lifecycle_stage",
                    "latest_weight_kg",
                    "adg_g_per_day",
                ]
            ],
            width="stretch",
            hide_index=True,
        )
    else:
        st.info(msgs["culling_alert"])

    if not overdue_df.empty:
        st.warning(msgs["overdue_alert"])
    else:
        st.info(msgs["overdue_alert"])

    st.success(msgs["weigh_alert"])

    st.divider()
    st.markdown(
        tr(
            "#### Record Checkpoint Weight (public.male_checkpoint_weights Only)",
            "#### تسجيل وزن المرحلة (في male_checkpoint_weights فقط)",
        )
    )
    male_tags = (
        active_male["tag_no"].astype(str).tolist() if not active_male.empty else []
    )
    if male_tags:
        with st.form("male_tab1_weight_form"):
            fc1, fc2, fc3 = st.columns([2, 1, 1])
            m_tag = fc1.selectbox(
                tr("Tag #", "رقم الحيوان"), options=male_tags, key="m_wt_tag"
            )
            m_date = fc2.date_input(
                tr("Weigh Date", "تاريخ الوزن"),
                value=date.today(),
                key="m_wt_date",
            )
            m_kg = fc3.number_input(
                tr("Weight (kg)", "الوزن (كجم)"),
                min_value=1.0,
                max_value=150.0,
                value=36.0,
                step=0.5,
                key="m_wt_kg",
            )
            m_notes = st.text_input(
                tr("Notes (Optional)", "ملاحظات (اختياري)"),
                key="m_wt_notes",
            )
            if st.form_submit_button(
                tr("Save Checkpoint Weight", "حفظ وزن المرحلة"),
                type="primary",
            ):
                res = msvc.record_male_checkpoint_weight(
                    tag_no=m_tag,
                    weight_kg=m_kg,
                    weigh_date=m_date,
                    recorded_by=confirmed_by,
                    notes=m_notes.strip() or None,
                )
                if res.get("ok"):
                    st.success(
                        tr(
                            f"Saved {res['weight_kg']} kg for Tag #{res['tag_no']} ({res['stage_name']}).",
                            f"تم حفظ {res['weight_kg']} كجم للحيوان #{res['tag_no']} ({res['stage_name']}).",
                        )
                    )
                    mui.clear_male_caches()
                    st.rerun()
                else:
                    st.error(res.get("error", "Failed to save checkpoint weight."))

with tab2:
    st.subheader(
        tr(
            "Stage Male Category / Status Transition (ONE_CLICK_CONFIRM)",
            "تجهيز ترحيل الفئة أو الحالة للذكور (تأكيد بنقرة واحدة)",
        )
    )
    male_tags_t2 = (
        active_male["tag_no"].astype(str).tolist() if not active_male.empty else []
    )
    target_choices = [
        ("Fattening", "Active/Healthy"),
        ("Permanant Sire", "Active/Healthy"),
        ("(Small) (Male)", "Sold"),
        ("(Small) (Male)", "Slaughtered"),
    ]
    if male_tags_t2:
        with st.form("male_tab2_stage_form"):
            sc1, sc2, sc3 = st.columns(3)
            s_tag = sc1.selectbox(
                tr("Tag #", "رقم الحيوان"), options=male_tags_t2, key="m_tr_tag"
            )
            s_target = sc2.selectbox(
                tr("Target Category & Status", "الفئة والحالة المستهدفة"),
                options=target_choices,
                format_func=lambda x: f"{x[0]} -> {x[1]}",
                key="m_tr_target",
            )
            s_date = sc3.date_input(
                tr("Event Date", "تاريخ الحدث"),
                value=date.today(),
                key="m_tr_date",
            )
            s_notes = st.text_input(
                tr("Notes / Trigger Reason", "ملاحظات / سبب الترحيل"),
                key="m_tr_notes",
            )
            if st.form_submit_button(
                tr(
                    "Stage Transition (Requires 1-Click Confirm)",
                    "تجهيز الترحيل (يتطلب تأكيداً)",
                ),
                type="primary",
            ):
                res = msvc.stage_male_transition(
                    tag_no=s_tag,
                    target_category=s_target[0],
                    target_status=s_target[1],
                    event_date=s_date,
                    confirmed_by=confirmed_by,
                    notes=s_notes.strip() or None,
                )
                if res.get("ok"):
                    st.success(
                        tr(
                            f"Staged Tag #{s_tag} -> {s_target[0]} ({s_target[1]}). Confirm below.",
                            f"تم تجهيز الحيوان #{s_tag} -> {s_target[0]} ({s_target[1]}). أكد بالأسفل.",
                        )
                    )
                    mui.clear_male_caches()
                    st.rerun()
                else:
                    st.error(res.get("error", "Failed to stage transition."))

    pend_df = msvc.get_pending_male_confirmations()
    st.markdown(
        tr(
            "#### Pending One-Click Male Confirmations",
            "#### بانتظار التأكيد النهائي بنقرة واحدة",
        )
    )
    if pend_df is not None and not pend_df.empty:
        st.dataframe(pend_df, width="stretch", hide_index=True)
        for _, prow in pend_df.iterrows():
            ev_id = int(prow["event_id"])
            ptag = str(prow["tag_no"])
            pnotes = str(prow.get("notes") or "")
            c_lbl, c_act = st.columns([3, 1])
            c_lbl.write(f"Event #{ev_id} | Tag #{ptag} | {pnotes}")
            if c_act.button(
                tr("Confirm Change", "تأكيد التغيير"), key=f"m_conf_{ev_id}"
            ):
                ok_c, err_c = msvc.confirm_male_staged_event(
                    ev_id, confirmed_by=confirmed_by
                )
                if ok_c:
                    mui.clear_male_caches()
                    st.rerun()
                else:
                    st.error(err_c)
    else:
        st.info(
            tr(
                "No staged male transitions waiting for confirmation.",
                "لا توجد ترحيلات ذكور بانتظار التأكيد.",
            )
        )

with tab3:
    st.subheader(
        tr(
            "Age Stages, Weight Tiers & Average Daily Gain (ADG < 150 g/day Culling Alert)",
            "مراحل العمر وشرائح الوزن ومعدل النمو اليومي (تنبيه الاستبعاد < 150 جم/يوم)",
        )
    )

    wk1, wk2, wk3, wk4, wk5 = st.columns(5)
    wk1.metric(tr("< 35.0 kg", "< 35.0 كجم"), str(len(lt_35)))
    wk2.metric(tr("35.0–40.0 kg", "35.0–40.0 كجم"), str(len(t_35_40)))
    wk3.metric(tr("40.0–45.0 kg", "40.0–45.0 كجم"), str(len(t_40_45)))
    wk4.metric(tr("> 45.0 kg", "> 45.0 كجم"), str(len(gt_45)))
    wk5.metric(tr("> 47.0 kg", "> 47.0 كجم"), str(len(gt_47)))

    fc_col1, fc_col2 = st.columns(2)
    age_choice = fc_col1.selectbox(
        tr("Filter Active Males by Age Group", "تصفية الذكور النشطة حسب الفئة العمرية"),
        options=[
            "ALL",
            "0-60d (Nursing)",
            "61-150d (Early Feeding)",
            "151-240d (Growing / Fattening Eval)",
            "241-300d (Decision / Finishing)",
            ">300d (Overdue Decision)",
        ],
        key="m_tab3_age_group",
    )
    tier_choice = fc_col2.selectbox(
        tr(
            "Filter Active Males by Weight Tier / ADG",
            "تصفية الذكور النشطة حسب الوزن أو معدل النمو",
        ),
        options=[
            "ALL",
            "< 35.0 kg",
            "35.0-40.0 kg",
            "40.0-45.0 kg",
            "> 45.0 kg",
            "> 47.0 kg",
            "ADG < 150 g/day",
        ],
        key="m_tab3_tier",
    )

    t3_df = active_male.copy()
    if age_choice == "0-60d (Nursing)":
        t3_df = age_0_60
    elif age_choice == "61-150d (Early Feeding)":
        t3_df = age_61_150
    elif age_choice == "151-240d (Growing / Fattening Eval)":
        t3_df = age_151_240
    elif age_choice == "241-300d (Decision / Finishing)":
        t3_df = age_241_300
    elif age_choice == ">300d (Overdue Decision)":
        t3_df = age_gt_300

    t3_idx = t3_df.index
    if tier_choice == "< 35.0 kg":
        t3_df = t3_df.loc[t3_idx.intersection(lt_35.index)]
    elif tier_choice == "35.0-40.0 kg":
        t3_df = t3_df.loc[t3_idx.intersection(t_35_40.index)]
    elif tier_choice == "40.0-45.0 kg":
        t3_df = t3_df.loc[t3_idx.intersection(t_40_45.index)]
    elif tier_choice == "> 45.0 kg":
        t3_df = t3_df.loc[t3_idx.intersection(gt_45.index)]
    elif tier_choice == "> 47.0 kg":
        t3_df = t3_df.loc[t3_idx.intersection(gt_47.index)]
    elif tier_choice == "ADG < 150 g/day":
        t3_df = t3_df.loc[t3_idx.intersection(culling_df.index)]

    st.info(
        tr(
            f"Filtered Count: **{len(t3_df)}** of **{len(active_male)}** Active/Healthy (Small) (Male) tag(s) — Age Group: **{age_choice}** | Weight/ADG Filter: **{tier_choice}**.",
            f"عدد النتائج المصفاة: **{len(t3_df)}** من أصل **{len(active_male)}** حيوان (ذكور صغيرة - نشط/سليم) — الفئة العمرية: **{age_choice}** | مرشح الوزن/معدل النمو: **{tier_choice}**.",
        )
    )

    show_cols = [
        c
        for c in [
            "tag_no",
            "status",
            "age_days",
            "male_lifecycle_stage",
            "latest_weight_kg",
            "last_weigh_date",
            "adg_g_per_day",
            "low_adg_culling_alert",
            "eligible_fattening_transition",
            "eligible_sire_transition",
            "eligible_slaughter_sale_45p",
        ]
        if c in t3_df.columns
    ]
    st.dataframe(
        t3_df[show_cols] if not t3_df.empty else t3_df,
        width="stretch",
        hide_index=True,
    )

with tab4:
    st.subheader(
        tr(
            "Full Male Lifecycle View & Audit Trail",
            "عرض دورة حياة الذكور الكامل وسجل التدقيق",
        )
    )
    st.dataframe(df_male, width="stretch", hide_index=True)

    st.divider()
    ac1, ac2 = st.columns(2)
    with ac1:
        st.caption("public.male_checkpoint_weights")
        df_mw = msvc._read_df(
            "SELECT * FROM public.male_checkpoint_weights ORDER BY weigh_date DESC, weight_id DESC LIMIT 30"
        )
        st.dataframe(df_mw, width="stretch", hide_index=True)
    with ac2:
        st.caption("public.category_transition_history (Male)")
        df_mh = msvc._read_df(
            "SELECT * FROM public.category_transition_history WHERE old_category = '(Small) (Male)' ORDER BY transitioned_at DESC, transition_id DESC LIMIT 30"
        )
        st.dataframe(df_mh, width="stretch", hide_index=True)
