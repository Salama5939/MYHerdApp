from datetime import datetime, date
from typing import Any, cast

import pandas as pd
import streamlit as st
import database as db


def is_arabic_ui() -> bool:
    lang_val = str(st.session_state.get("language", "") or "").strip().lower()
    code_val = str(st.session_state.get("lang", "") or "").strip().lower()
    if lang_val == "english" or code_val == "en":
        return False
    return bool(
        st.session_state.get("is_arabic", False)
        or lang_val in {"arabic", "العربية (arabic)"}
        or code_val == "ar"
        or "عربي" in lang_val
    )


def t(en_text: str, ar_text: str) -> str:
    return ar_text if is_arabic_ui() else en_text


def fmt_egp(val: float) -> str:
    return f"{val:,.2f} ج.م" if is_arabic_ui() else f"{val:,.2f} EGP"


def apply_page_direction(ar_active: bool) -> None:
    direction = "rtl" if ar_active else "ltr"
    align = "right" if ar_active else "left"
    st.markdown(
        f"""
        <style>
        [data-testid="stAppViewContainer"] {{
            direction: {direction};
        }}
        [data-testid="stAppViewContainer"] .main .block-container,
        [data-testid="stAppViewContainer"] .main label,
        [data-testid="stAppViewContainer"] .main p,
        [data-testid="stAppViewContainer"] .main h1,
        [data-testid="stAppViewContainer"] .main h2,
        [data-testid="stAppViewContainer"] .main h3,
        [data-testid="stAppViewContainer"] .main h4 {{
            text-align: {align};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


st.set_page_config(
    page_title=t("Cutting & Butcher Management", "إدارة التقطيع والجزارين"),
    layout="wide",
)

ar_active = is_arabic_ui()
apply_page_direction(ar_active)
lang_tag = "ar" if ar_active else "en"

st.title(
    t(
        "🥩 Customer Cutting Orders & Butcher Performance",
        "🥩 طلبات تقطيع اللحوم وأداء الجزارين",
    )
)
st.caption(
    t(
        "Linked to Fattening herd tags, carcass yield & EGP pricing, fulfillment queues, and butcher analytics.",
        "مرتبط ببطاقات التسمين، الوزن ونسبة التصافي والتسعير بالجنيه المصري، قوائم التنفيذ، وتحليلات الجزارين.",
    )
)


@st.cache_data(ttl=60)
def load_eligible_herd_tags() -> pd.DataFrame:
    get_herd_for_cutting = getattr(db, "get_herd_for_cutting", None)
    rows = get_herd_for_cutting() if callable(get_herd_for_cutting) else []
    if not isinstance(rows, (list, tuple)):
        rows = []
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def build_tag_options(
    herd_df: pd.DataFrame, include_exited: bool, fattening_only: bool
) -> dict:
    empty_label = t("Unlinked / Manual Order", "بدون ربط / طلب يدوي")
    if herd_df.empty or "tag_no" not in herd_df.columns:
        return {empty_label: None}

    df = herd_df.copy()
    if not include_exited and "status" in df.columns:
        df = df[df["status"].fillna("").astype(str).str.strip() == "Active/Healthy"]

    if fattening_only and "category" in df.columns:
        cat_s = df["category"].fillna("").astype(str).str.strip().str.lower()
        df = df[
            cat_s.str.contains("fattening", na=False)
            | cat_s.str.contains("تسمين", na=False)
        ]

    options = {empty_label: None}
    for _, r in df.sort_values("tag_no").iterrows():
        tag = r["tag_no"]
        cat = r.get("category", "")
        status = r.get("status", "")
        options[f"#{tag} — {cat} ({status})"] = tag
    return options


tabs = st.tabs(
    [
        t("📝 New Cutting Order", "📝 طلب تقطيع جديد"),
        t("📦 Order Status & Tracking", "📦 متابعة حالة الطلبات"),
        t("⚡ Butcher Performance Logs", "⚡ سجلات أداء الجزارين"),
    ]
)

tab1, tab2, tab3 = tabs

with tab1:
    st.subheader(t("New Processing & Cutting Order", "تسجيل طلب تجهيز وتقطيع جديد"))

    herd_df = load_eligible_herd_tags()
    f_col1, f_col2 = st.columns(2)
    fattening_only = f_col1.checkbox(
        t(
            "Show Fattening tags only (recommended)",
            "إظهار بطاقات التسمين فقط (موصى به)",
        ),
        value=True,
        key=f"fattening_only_{lang_tag}",
    )
    include_exited = f_col2.checkbox(
        t(
            "Include Sold / Slaughtered / Exited tags (for audit/recovery)",
            "تضمين البطاقات المباعة أو المذبوحة أو المستبعدة (للمراجعة)",
        ),
        value=False,
        key=f"include_exited_{lang_tag}",
    )
    tag_options = build_tag_options(herd_df, include_exited, fattening_only)

    with st.form(f"cutting_order_form_{lang_tag}"):
        st.markdown(
            t("### 1. Customer & Herd Linkage", "### 1. بيانات العميل وربط القطيع")
        )
        col1, col2, col3 = st.columns(3)
        with col1:
            customer_name = st.text_input(t("Customer Name *", "اسم العميل *"))
            mobile_number = st.text_input(
                t("Mobile Number * (Unique ID)", "رقم الجوال * (معرف فريد)")
            )
        with col2:
            contact_name = st.text_input(
                t("Contact / Rep Name (Optional)", "اسم المسؤول / المندوب (اختياري)")
            )
            selected_tag_label = st.selectbox(
                t("Linked Fattening Tag #", "رقم بطاقة التسمين المرتبطة"),
                list(tag_options.keys()),
            )
        with col3:
            address = st.text_area(t("Delivery Address", "عنوان التوصيل"), height=108)

        st.markdown(
            t(
                "### 2. Logistics, Yield & EGP Pricing",
                "### 2. اللوجستيات، التصافي والتسعير (ج.م)",
            )
        )
        c_log1, c_log2, c_log3 = st.columns(3)
        with c_log1:
            delivery_date = st.date_input(
                t("Delivery Date", "تاريخ التوصيل"), value=date.today()
            )
            delivery_time = st.time_input(t("Delivery Time", "وقت التوصيل"))
        with c_log2:
            gross_weight_kg = st.number_input(
                t("Gross Carcass Weight (kg)", "الوزن القائم / وزن الذبيحة (كجم)"),
                min_value=0.0,
                max_value=300.0,
                value=25.0,
                step=0.5,
            )
            net_packed_kg = st.number_input(
                t("Net Packed Weight (kg)", "الوزن الصافي المعبأ (كجم)"),
                min_value=0.0,
                max_value=300.0,
                value=18.5,
                step=0.5,
            )
        with c_log3:
            target_box_weight = st.number_input(
                t("Target Box Weight (kg)", "وزن الصندوق المستهدف (كجم)"),
                min_value=0.5,
                max_value=50.0,
                value=5.0,
                step=0.5,
            )
            pricing_mode = st.selectbox(
                t("Pricing Basis", "أساس التسعير"), ["Per Kg", "Per Box"]
            )
            rate_egp = st.number_input(
                t("Rate (EGP)", "السعر (ج.م)"), min_value=0.0, value=320.0, step=5.0
            )

        trim_kg = max(gross_weight_kg - net_packed_kg, 0.0)
        yield_pct = (
            (net_packed_kg / gross_weight_kg * 100.0) if gross_weight_kg > 0 else 0.0
        )
        est_boxes = (
            max(net_packed_kg / target_box_weight, 0.0)
            if target_box_weight > 0
            else 0.0
        )
        est_total_egp = (
            net_packed_kg * rate_egp
            if pricing_mode == "Per Kg"
            else est_boxes * rate_egp
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric(t("Trim / Waste", "الفاقد / التشذيب"), f"{trim_kg:.2f} kg")
        m2.metric(t("Net Yield %", "نسبة التصافي"), f"{yield_pct:.1f}%")
        m3.metric(t("Est. Boxes", "الصناديق التقديرية"), f"{est_boxes:.1f}")
        m4.metric(t("Est. Order Value", "القيمة التقديرية"), fmt_egp(est_total_egp))

        st.markdown(t("### 3. Cut Pieces Definition", "### 3. تحديد أجزاء الذبيحة"))
        p_cols = st.columns(4)
        part_defs = [
            ("part_head", "Head", "الرأس", True),
            ("part_neck", "Neck", "الرقبة", True),
            ("part_right_shoulder", "Right Shoulder", "الكتف الأيمن", True),
            ("part_left_shoulder", "Left Shoulder", "الكتف الأيسر", True),
            ("part_ribs", "Ribs", "الضلوع", True),
            ("part_right_thigh", "Right Thigh", "الفخذ الأيمن", True),
            ("part_left_thigh", "Left Thigh", "الفخذ الأيسر", True),
            ("part_lungs", "Lungs", "الرئتان", False),
            ("part_heart", "Heart", "القلب", True),
            ("part_liver", "Liver", "الكبد", True),
            ("part_small_intestine", "Small Intestine", "الأمعاء الدقيقة", False),
            ("part_liyya", "Liyya (Fat Tail)", "الليّة (الألية)", True),
        ]
        parts_data = {}
        for idx, (key, en_lbl, ar_lbl, default_val) in enumerate(part_defs):
            with p_cols[idx % 4]:
                parts_data[key] = st.checkbox(t(en_lbl, ar_lbl), value=default_val)

        special_instructions = st.text_area(
            t(
                "Special Cutting & Packaging Instructions",
                "تعليمات التقطيع والتعبئة الخاصة",
            )
        )
        stage_offtake_handoff = st.checkbox(
            t(
                "Stage off-take / ledger handoff note on save (no auto-posting)",
                "تسجيل ملاحظة ترحيل استبعاد/مالية عند الحفظ (بدون ترحيل تلقائي)",
            ),
            value=True,
        )

        submit_order = st.form_submit_button(
            t("💾 Save & Register Cutting Order", "💾 حفظ وتسجيل طلب التقطيع"),
            type="primary",
        )
        if submit_order:
            if not customer_name.strip() or not mobile_number.strip():
                st.error(
                    t(
                        "Please fill in Customer Name and Mobile Number.",
                        "يرجى إدخال اسم العميل ورقم الجوال.",
                    )
                )
            else:
                delivery_dt = datetime.combine(delivery_date, delivery_time)
                get_or_create_customer = getattr(db, "get_or_create_customer", None)
                cust_id = (
                    get_or_create_customer(
                        customer_name, mobile_number, address, contact_name
                    )
                    if callable(get_or_create_customer)
                    else None
                )
                if not cust_id:
                    st.error(
                        t(
                            "Could not register or retrieve customer profile.",
                            "تعذر تسجيل أو استرجاع بيانات العميل.",
                        )
                    )
                else:
                    payload = {
                        **parts_data,
                        "tag_no": tag_options[selected_tag_label],
                        "gross_weight_kg": float(gross_weight_kg),
                        "net_packed_weight_kg": float(net_packed_kg),
                        "trim_waste_kg": float(trim_kg),
                        "pricing_mode": pricing_mode,
                        "rate_egp": float(rate_egp),
                        "estimated_total_egp": float(est_total_egp),
                        "stage_offtake_handoff": bool(stage_offtake_handoff),
                    }
                    save_cutting_order = getattr(db, "save_cutting_order", None)
                    if callable(save_cutting_order) and save_cutting_order(
                        cust_id,
                        delivery_dt,
                        target_box_weight,
                        special_instructions,
                        payload,
                    ):
                        load_eligible_herd_tags.clear()
                        st.success(
                            t(
                                f"Order saved for {customer_name} ({fmt_egp(est_total_egp)}).",
                                f"تم حفظ الطلب للعميل {customer_name} ({fmt_egp(est_total_egp)}).",
                            )
                        )
                    else:
                        st.error(t("Failed to save order.", "فشل حفظ الطلب."))

with tab2:
    st.subheader(t("Active Cutting Orders Queue", "قائمة متابعة طلبات التقطيع"))
    try:
        get_all_cutting_orders = getattr(db, "get_all_cutting_orders", None)
        orders_raw = (
            get_all_cutting_orders() if callable(get_all_cutting_orders) else []
        )
        orders: list[Any] = orders_raw if isinstance(orders_raw, list) else []
        get_customers_lookup = getattr(db, "get_customers_lookup", None)
        customers_lookup = (
            get_customers_lookup() if callable(get_customers_lookup) else {}
        )
        customers_map: dict[Any, dict[str, Any]] = (
            cast(dict[Any, dict[str, Any]], customers_lookup)
            if isinstance(customers_lookup, dict)
            else {}
        )

        if not orders:
            st.info(
                t("No cutting orders found yet.", "لا توجد طلبات تقطيع مسجلة حتى الآن.")
            )
        else:
            df_ord = pd.DataFrame(orders)
            status_options = ["Pending", "Processing", "Ready", "Delivered"]
            status_ar = {
                "Pending": "قيد الانتظار",
                "Processing": "قيد التجهيز",
                "Ready": "جاهز",
                "Delivered": "تم التوصيل",
            }

            f1, f2, f3 = st.columns([1.5, 1.5, 2])
            status_filter = f1.multiselect(
                t("Filter by Status", "تصفية حسب الحالة"),
                status_options,
                default=["Pending", "Processing", "Ready"],
                format_func=lambda s: str(status_ar.get(s, s)) if ar_active else str(s),
                key=f"status_filter_{lang_tag}",
            )
            tag_filter = f2.text_input(
                t("Search Tag #", "بحث برقم البطاقة"), key=f"tag_filter_{lang_tag}"
            ).strip()
            cust_filter = (
                f3.text_input(
                    t("Search Customer / Phone", "بحث بالعميل أو الجوال"),
                    key=f"cust_filter_{lang_tag}",
                )
                .strip()
                .lower()
            )

            k1, k2, k3, k4 = st.columns(4)
            counts = (
                df_ord["status"].value_counts().to_dict()
                if "status" in df_ord.columns
                else {}
            )
            k1.metric(t("Pending", "قيد الانتظار"), int(counts.get("Pending", 0)))
            k2.metric(t("Processing", "قيد التجهيز"), int(counts.get("Processing", 0)))
            k3.metric(t("Ready", "جاهز"), int(counts.get("Ready", 0)))
            k4.metric(t("Delivered", "تم التوصيل"), int(counts.get("Delivered", 0)))

            filtered = []
            for order in orders:
                st_val = order.get("status", "Pending")
                if status_filter and st_val not in status_filter:
                    continue
                if tag_filter and tag_filter not in str(order.get("tag_no") or ""):
                    continue
                cust_info = customers_map.get(order.get("customer_id"), {})
                if (
                    cust_filter
                    and cust_filter
                    not in f"{cust_info.get('customer_name', '')} {cust_info.get('mobile_number', '')}".lower()
                ):
                    continue
                filtered.append((order, cust_info))

            if not filtered:
                st.info(
                    t(
                        "No orders match the current filters.",
                        "لا توجد طلبات مطابقة للتصفية الحالية.",
                    )
                )

            for order, cust_info in filtered:
                oid = order["order_id"]
                c_name = cust_info.get("customer_name", t("Unknown", "غير معروف"))
                c_mobile = cust_info.get("mobile_number", "")
                st_val = order.get("status", "Pending")
                st_disp = status_ar.get(st_val, st_val) if ar_active else st_val
                tag_disp = (
                    f"Tag #{order['tag_no']}"
                    if order.get("tag_no")
                    else t("Unlinked", "غير مربوط")
                )

                with st.expander(
                    f"Order #{oid} — {c_name} ({c_mobile}) | {tag_disp} | {st_disp}"
                ):
                    col_a, col_b = st.columns(2)
                    with col_a:
                        st.write(
                            f"**{t('Delivery:', 'التوصيل:')}** {order.get('delivery_datetime', '-')}"
                        )
                        st.write(
                            f"**{t('Box Weight:', 'وزن الصندوق:')}** {order.get('target_box_weight_kg', '-')} kg"
                        )
                        if order.get("estimated_total_egp") is not None:
                            st.write(
                                f"**{t('Est. Value:', 'القيمة التقديرية:')}** {fmt_egp(float(order['estimated_total_egp']))}"
                            )
                        st.write(
                            f"**{t('Instructions:', 'تعليمات:')}** {order.get('special_instructions') or t('None', 'لا توجد')}"
                        )
                    with col_b:
                        raw_parts = [
                            k.replace("part_", "").replace("_", " ").title()
                            for k, v in order.items()
                            if k.startswith("part_") and v is True
                        ]
                        st.write(
                            f"**{t('Parts:', 'الأجزاء:')}** "
                            + (", ".join(raw_parts) if raw_parts else "-")
                        )

                    cur_idx = (
                        status_options.index(st_val) if st_val in status_options else 0
                    )
                    new_st = st.selectbox(
                        t("Update Status", "تحديث الحالة"),
                        status_options,
                        index=cur_idx,
                        format_func=lambda s: (
                            str(status_ar.get(s, s)) if ar_active else str(s)
                        ),
                        key=f"status_{oid}_{lang_tag}",
                    )
                    if st.button(
                        t("Save Status", "حفظ الحالة"),
                        key=f"btn_status_{oid}_{lang_tag}",
                    ):
                        update_order_status_db = getattr(
                            db, "update_order_status_db", None
                        )
                        if callable(update_order_status_db):
                            update_order_status_db(oid, new_st)
                            st.success(
                                t(
                                    f"Order #{oid} updated to {new_st}.",
                                    f"تم تحديث الطلب #{oid}.",
                                )
                            )
                            st.rerun()
                        else:
                            st.error(
                                t(
                                    "Status update is unavailable.",
                                    "تحديث الحالة غير متاح.",
                                )
                            )
    except Exception as e:
        st.error(t(f"Error loading orders: {e}", f"خطأ أثناء تحميل الطلبات: {e}"))

with tab3:
    st.subheader(t("Butcher Performance & Analytics", "أداء وتحليلات الجزارين"))

    with st.expander(t("➕ Add New Butcher", "➕ إضافة جزار جديد")):
        with st.form(f"add_butcher_form_{lang_tag}"):
            b_name = st.text_input(t("Butcher Name", "اسم الجزار"))
            b_phone = st.text_input(t("Phone Number", "رقم الجوال"))
            if (
                st.form_submit_button(t("Save Butcher", "حفظ الجزار"))
                and b_name.strip()
            ):
                add_butcher_db = getattr(db, "add_butcher", None)
                if callable(add_butcher_db) and add_butcher_db(b_name, b_phone):
                    st.success(t("Butcher added.", "تمت إضافة الجزار."))
                    st.rerun()
                else:
                    st.error(t("Failed to add butcher.", "فشل إضافة الجزار."))

    get_all_butchers = getattr(db, "get_all_butchers", None)
    butchers = get_all_butchers() if callable(get_all_butchers) else []
    butchers = butchers if isinstance(butchers, (list, tuple)) else []
    if butchers:
        butcher_map = {b["butcher_name"]: b["butcher_id"] for b in butchers}
        with st.form(f"performance_log_form_{lang_tag}"):
            c1, c2, c3, c4 = st.columns(4)
            selected_b = c1.selectbox(t("Butcher", "الجزار"), list(butcher_map.keys()))
            work_date = c2.date_input(t("Work Date", "تاريخ العمل"), value=date.today())
            shift_hours = c3.number_input(
                t("Shift Hours", "الساعات"),
                min_value=0.5,
                max_value=24.0,
                value=8.0,
                step=0.5,
            )
            task_role = c4.selectbox(
                t("Role", "المهمة"),
                ["Slaughtering", "Cutting"],
                format_func=lambda r: (
                    ("ذبح" if r == "Slaughtering" else "تقطيع") if ar_active else r
                ),
            )
            units_completed = st.number_input(
                t("Units Completed", "الوحدات المنجزة"), min_value=1, value=1, step=1
            )
            notes = st.text_input(t("Notes", "ملاحظات"))
            if st.form_submit_button(
                t("📊 Log Performance", "📊 تسجيل الأداء"), type="primary"
            ):
                log_butcher_performance = getattr(db, "log_butcher_performance", None)
                if callable(log_butcher_performance) and log_butcher_performance(
                    butcher_map[selected_b],
                    None,
                    work_date,
                    shift_hours,
                    task_role,
                    units_completed,
                    notes,
                ):
                    st.success(t("Performance logged.", "تم تسجيل الأداء."))
                    st.rerun()
                else:
                    st.error(t("Failed to log performance.", "فشل تسجيل الأداء."))
    else:
        st.warning(t("Add an active butcher first.", "يرجى إضافة جزار نشط أولاً."))

    try:
        get_all_performance_logs = getattr(db, "get_all_performance_logs", None)
        get_butchers_lookup = getattr(db, "get_butchers_lookup", None)
        logs = (
            cast(list[dict[str, Any]], get_all_performance_logs())
            if callable(get_all_performance_logs)
            else []
        )
        butchers_lookup = (
            cast(dict[Any, str], get_butchers_lookup())
            if callable(get_butchers_lookup)
            else {}
        )
        if logs:
            df_logs = pd.DataFrame(logs)
            df_logs["Butcher"] = df_logs["butcher_id"].map(
                lambda bid: butchers_lookup.get(bid, t("Unknown", "غير معروف"))
            )
            shift_hours = (
                pd.to_numeric(df_logs["shift_hours"], errors="coerce")
                if "shift_hours" in df_logs.columns
                else pd.Series(0.0, index=df_logs.index)
            )
            df_logs["shift_hours"] = shift_hours.fillna(0.0)

            units_completed = (
                pd.to_numeric(df_logs["units_completed"], errors="coerce")
                if "units_completed" in df_logs.columns
                else pd.Series(0.0, index=df_logs.index)
            )
            df_logs["units_completed"] = units_completed.fillna(0.0)

            tot_units = df_logs["units_completed"].sum()
            tot_hours = df_logs["shift_hours"].sum()
            uph = (tot_units / tot_hours) if tot_hours > 0 else 0.0

            m1, m2, m3 = st.columns(3)
            m1.metric(t("Total Units", "إجمالي الوحدات"), f"{tot_units:,.0f}")
            m2.metric(t("Total Hours", "إجمالي الساعات"), f"{tot_hours:,.1f}")
            m3.metric(t("Units / Hour", "الوحدات / ساعة"), f"{uph:.2f}")

            by_butcher = df_logs.groupby(["Butcher", "task_role"], as_index=False).agg(
                units=("units_completed", "sum"),
                hours=("shift_hours", "sum"),
            )
            by_butcher["units_per_hr"] = (
                (by_butcher["units"] / by_butcher["hours"].replace(0, pd.NA))
                .fillna(0)
                .round(2)
            )
            st.markdown(
                t(
                    "#### Productivity Summary by Butcher & Role",
                    "#### ملخص الإنتاجية حسب الجزار والمهمة",
                )
            )
            st.dataframe(by_butcher, use_container_width=True, hide_index=True)

            st.markdown(t("#### Recent Logs", "#### السجلات الحديثة"))
            st.dataframe(df_logs, use_container_width=True, hide_index=True)

            st.download_button(
                t("⬇️ Export Performance CSV", "⬇️ تصدير سجل الأداء CSV"),
                data=df_logs.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"butcher_performance_{date.today()}.csv",
                mime="text/csv",
                key=f"export_perf_{lang_tag}",
            )
        else:
            st.info(t("No performance logs yet.", "لا توجد سجلات أداء بعد."))
    except Exception as e:
        st.error(t(f"Error loading logs: {e}", f"خطأ أثناء تحميل السجلات: {e}"))
