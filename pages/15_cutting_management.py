import os
import sys
from datetime import datetime, date

import pandas as pd
import streamlit as st

# ===================================================
# 📂 PATH MANAGEMENT (BEFORE LOCAL IMPORTS)
# ===================================================
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

import database as db
from translations import TRANSLATIONS, apply_rtl_styling, init_language_state, t

# ===================================================
# 🖥️ PAGE CONFIGURATION
# ===================================================
init_language_state()
is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"
ar_dict = TRANSLATIONS.get("العربية (Arabic)", {})
current_user = st.session_state.get("username", "operator")


def tr(en_text: str, ar_text: str) -> str:
    return ar_text if is_arabic else en_text


def fmt_egp(val: float) -> str:
    return f"{val:,.2f} ج.م" if is_arabic else f"{val:,.2f} EGP"


st.set_page_config(
    page_title=tr("Cutting & Butcher Management", "إدارة التقطيع والجزارين"),
    page_icon="🥩",
    layout="wide",
)

apply_rtl_styling()

st.title(
    tr(
        "🥩 Customer Cutting Orders & Butcher Performance",
        "🥩 طلبات تقطيع اللحوم وأداء الجزارين",
    )
)
st.caption(
    tr(
        "Linked to Fattening herd tags, carcass yield & EGP pricing, fulfillment queues, and butcher analytics.",
        "مرتبط ببطاقات التسمين، الوزن ونسبة التصافي والتسعير بالجنيه المصري، قوائم التنفيذ، وتحليلات الجزارين.",
    )
)

supabase = st.session_state.get("supabase") or getattr(db, "supabase", None)
if not supabase:
    st.error(
        tr(
            "Database connection not found. Please ensure Supabase is initialized.",
            "تعذر الاتصال بقاعدة البيانات. يرجى التأكد من إعدادات الاتصال.",
        )
    )
    st.stop()


def _norm_text(val) -> str:
    return " ".join(str(val or "").strip().lower().split())


def is_fattening_category(val) -> bool:
    norm = _norm_text(val)
    return "fattening" in norm or "تسمين" in norm


def is_active_healthy_status(val) -> bool:
    norm = _norm_text(val)
    return norm in {"active/healthy", "active healthy", "نشط/سليم", "سليم"}


def format_category_label(cat_val) -> str:
    raw = str(cat_val or "").strip()
    if not raw:
        return ""
    if is_fattening_category(raw):
        return tr("Fattening", "تسمين")
    return ar_dict.get(raw, raw) if is_arabic else raw


def format_status_label(status_val) -> str:
    raw = str(status_val or "").strip()
    if not raw:
        return ""
    if is_active_healthy_status(raw):
        return tr("Active/Healthy", "نشط/سليم")
    status_ar = {
        "sold": "مباع",
        "slaughtered": "مذبوح",
        "exited": "مستبعد",
        "deceased": "نافق",
    }
    return status_ar.get(_norm_text(raw), raw) if is_arabic else raw


@st.cache_data(ttl=60)
def load_eligible_herd_tags(_client):
    """Fetch herd rows for linkage; gracefully falls back if helper is absent."""
    helper = getattr(db, "get_herd_for_cutting", None)
    if callable(helper):
        rows = helper(_client)
        rows = rows if isinstance(rows, list) else []
        return pd.DataFrame(rows)

    res = _client.table("herd").select("tag_no, category, status, sale_date").execute()
    rows = res.data if isinstance(res.data, list) else []
    return pd.DataFrame(rows)


def build_tag_options(herd_df: pd.DataFrame, include_exited: bool) -> dict:
    empty_label = tr("Unlinked / Manual Order", "بدون ربط / طلب يدوي")
    if herd_df.empty or "tag_no" not in herd_df.columns:
        return {empty_label: None}

    df = herd_df.copy()
    has_category = "category" in df.columns
    has_status = "status" in df.columns

    if not include_exited:
        if has_status:
            df = df[df["status"].apply(is_active_healthy_status)]
        if has_category:
            df = df[df["category"].apply(is_fattening_category)]
    else:
        if has_status and has_category:
            df = df[
                (~df["status"].apply(is_active_healthy_status))
                | df["category"].apply(is_fattening_category)
            ]

    options = {empty_label: None}
    for _, r in df.sort_values("tag_no").iterrows():
        tag = r["tag_no"]
        cat_disp = format_category_label(r.get("category", ""))
        status_disp = format_status_label(r.get("status", ""))
        label = f"#{tag} — {cat_disp} ({status_disp})"
        options[label] = tag
    return options


tab1, tab2, tab3 = st.tabs(
    [
        tr("📝 New Cutting Order", "📝 طلب تقطيع جديد"),
        tr("📦 Order Status & Tracking", "📦 متابعة حالة الطلبات"),
        tr("⚡ Butcher Performance Logs", "⚡ سجلات أداء الجزارين"),
    ]
)

# ==============================================================================
# TAB 1: NEW CUTTING ORDER (HERD LINKAGE + YIELD & EGP PRICING)
# ==============================================================================
with tab1:
    st.subheader(tr("New Processing & Cutting Order", "تسجيل طلب تجهيز وتقطيع جديد"))

    herd_df = load_eligible_herd_tags(supabase)
    include_exited = st.checkbox(
        tr(
            "Include Sold / Slaughtered / Exited tags (for audit/recovery)",
            "تضمين البطاقات المباعة أو المذبوحة أو المستبعدة (للمراجعة)",
        ),
        value=False,
        key="p15_include_exited_tags",
    )
    tag_options = build_tag_options(herd_df, include_exited)

    with st.form("cutting_order_form"):
        st.markdown(
            tr("### 1. Customer & Herd Linkage", "### 1. بيانات العميل وربط القطيع")
        )
        col1, col2, col3 = st.columns(3)
        with col1:
            customer_name = st.text_input(tr("Customer Name *", "اسم العميل *"))
            mobile_number = st.text_input(
                tr("Mobile Number * (Unique ID)", "رقم الجوال * (معرف فريد)")
            )
        with col2:
            contact_name = st.text_input(
                tr("Contact / Rep Name (Optional)", "اسم المسؤول / المندوب (اختياري)")
            )
            selected_tag_label = st.selectbox(
                tr("Linked Fattening Tag", "بطاقة التسمين المرتبطة"),
                list(tag_options.keys()),
            )
        with col3:
            address = st.text_area(tr("Delivery Address", "عنوان التوصيل"), height=108)

        st.markdown(
            tr(
                "### 2. Logistics, Yield & EGP Pricing",
                "### 2. اللوجستيات، التصافي والتسعير (ج.م)",
            )
        )
        c_log1, c_log2, c_log3 = st.columns(3)
        with c_log1:
            delivery_date = st.date_input(
                tr("Delivery Date", "تاريخ التوصيل"), value=date.today()
            )
            delivery_time = st.time_input(tr("Delivery Time", "وقت التوصيل"))
        with c_log2:
            gross_weight_kg = st.number_input(
                tr("Gross Carcass Weight (kg)", "الوزن القائم / وزن الذبيحة (كجم)"),
                min_value=0.0,
                max_value=300.0,
                value=25.0,
                step=0.5,
            )
            net_packed_kg = st.number_input(
                tr("Net Packed Weight (kg)", "الوزن الصافي المعبأ (كجم)"),
                min_value=0.0,
                max_value=300.0,
                value=18.5,
                step=0.5,
            )
        with c_log3:
            target_box_weight = st.number_input(
                tr("Target Box Weight (kg)", "وزن الصندوق المستهدف (كجم)"),
                min_value=0.5,
                max_value=50.0,
                value=5.0,
                step=0.5,
            )
            pricing_mode = st.selectbox(
                tr("Pricing Basis", "أساس التسعير"),
                ["Per Kg", "Per Box"],
            )
            rate_egp = st.number_input(
                tr("Rate (EGP)", "السعر (ج.م)"),
                min_value=0.0,
                value=320.0,
                step=5.0,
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
        m1.metric(tr("Trim / Waste", "الفاقد / التشذيب"), f"{trim_kg:.2f} kg")
        m2.metric(tr("Net Yield %", "نسبة التصافي"), f"{yield_pct:.1f}%")
        m3.metric(tr("Est. Boxes", "الصناديق التقديرية"), f"{est_boxes:.1f}")
        m4.metric(tr("Est. Order Value", "القيمة التقديرية"), fmt_egp(est_total_egp))

        st.markdown(tr("### 3. Cut Pieces Definition", "### 3. تحديد أجزاء الذبيحة"))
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
                parts_data[key] = st.checkbox(tr(en_lbl, ar_lbl), value=default_val)

        special_instructions = st.text_area(
            tr(
                "Special Cutting & Packaging Instructions",
                "تعليمات التقطيع والتعبئة الخاصة",
            )
        )
        stage_offtake_handoff = st.checkbox(
            tr(
                "Stage off-take / ledger handoff note on save (no auto-posting)",
                "تسجيل ملاحظة ترحيل استبعاد/مالية عند الحفظ (بدون ترحيل تلقائي)",
            ),
            value=True,
        )

        submit_order = st.form_submit_button(
            tr("💾 Save & Register Cutting Order", "💾 حفظ وتسجيل طلب التقطيع"),
            type="primary",
        )

        if submit_order:
            if not customer_name.strip() or not mobile_number.strip():
                st.error(
                    tr(
                        "Please fill in Customer Name and Mobile Number.",
                        "يرجى إدخال اسم العميل ورقم الجوال.",
                    )
                )
            else:
                delivery_dt = datetime.combine(delivery_date, delivery_time)
                linked_tag = tag_options[selected_tag_label]
                cust_id = db.get_or_create_customer(
                    supabase,
                    customer_name.strip(),
                    mobile_number.strip(),
                    address.strip(),
                    contact_name.strip(),
                )
                if not cust_id:
                    st.error(
                        tr(
                            "Could not register or retrieve customer profile.",
                            "تعذر تسجيل أو استرجاع بيانات العميل.",
                        )
                    )
                else:
                    payload = {
                        **parts_data,
                        "tag_no": linked_tag,
                        "gross_weight_kg": float(gross_weight_kg),
                        "net_packed_weight_kg": float(net_packed_kg),
                        "trim_waste_kg": float(trim_kg),
                        "pricing_mode": pricing_mode,
                        "rate_egp": float(rate_egp),
                        "estimated_total_egp": float(est_total_egp),
                        "stage_offtake_handoff": bool(stage_offtake_handoff),
                    }
                    try:
                        success = db.save_cutting_order(
                            supabase,
                            cust_id,
                            delivery_dt,
                            target_box_weight,
                            special_instructions,
                            payload,
                        )
                    except TypeError:
                        success = db.save_cutting_order(
                            supabase,
                            cust_id,
                            delivery_dt,
                            target_box_weight,
                            special_instructions,
                            parts_data,
                        )
                    if success:
                        load_eligible_herd_tags.clear()
                        st.success(
                            tr(
                                f"Order saved for {customer_name} ({fmt_egp(est_total_egp)}).",
                                f"تم حفظ الطلب للعميل {customer_name} ({fmt_egp(est_total_egp)}).",
                            )
                        )
                    else:
                        st.error(tr("Failed to save order.", "فشل حفظ الطلب."))

# ==============================================================================
# TAB 2: ORDER STATUS & TRACKING QUEUE
# ==============================================================================
with tab2:
    st.subheader(tr("Active Cutting Orders Queue", "قائمة متابعة طلبات التقطيع"))
    try:
        orders = db.get_all_cutting_orders(supabase) or []
        customers_map = db.get_customers_lookup(supabase) or {}

        if not orders:
            st.info(
                tr(
                    "No cutting orders found yet.",
                    "لا توجد طلبات تقطيع مسجلة حتى الآن.",
                )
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
                tr("Filter by Status", "تصفية حسب الحالة"),
                status_options,
                default=["Pending", "Processing", "Ready"],
                format_func=lambda s: (
                    str(status_ar.get(str(s), str(s))) if is_arabic else str(s)
                ),
            )
            tag_filter = f2.text_input(tr("Search Tag #", "بحث برقم البطاقة")).strip()
            cust_filter = (
                f3.text_input(tr("Search Customer / Phone", "بحث بالعميل أو الجوال"))
                .strip()
                .lower()
            )

            k1, k2, k3, k4 = st.columns(4)
            counts = (
                df_ord["status"].value_counts().to_dict()
                if "status" in df_ord.columns
                else {}
            )
            k1.metric(tr("Pending", "قيد الانتظار"), int(counts.get("Pending", 0)))
            k2.metric(tr("Processing", "قيد التجهيز"), int(counts.get("Processing", 0)))
            k3.metric(tr("Ready", "جاهز"), int(counts.get("Ready", 0)))
            k4.metric(tr("Delivered", "تم التوصيل"), int(counts.get("Delivered", 0)))

            filtered = []
            for order in orders:
                st_val = order.get("status", "Pending")
                if status_filter and st_val not in status_filter:
                    continue
                tag_val = str(order.get("tag_no") or "")
                if tag_filter and tag_filter not in tag_val:
                    continue
                cust_info = customers_map.get(order.get("customer_id"), {})
                c_name = str(cust_info.get("customer_name", ""))
                c_mobile = str(cust_info.get("mobile_number", ""))
                if cust_filter and cust_filter not in f"{c_name} {c_mobile}".lower():
                    continue
                filtered.append((order, cust_info))

            if not filtered:
                st.info(
                    tr(
                        "No orders match the current filters.",
                        "لا توجد طلبات مطابقة للتصفية الحالية.",
                    )
                )

            for order, cust_info in filtered:
                oid = order["order_id"]
                c_name = cust_info.get("customer_name", tr("Unknown", "غير معروف"))
                c_mobile = cust_info.get("mobile_number", "")
                st_val = order.get("status", "Pending")
                st_disp = status_ar.get(st_val, st_val) if is_arabic else st_val
                tag_disp = (
                    f"Tag #{order['tag_no']}"
                    if order.get("tag_no")
                    else tr("Unlinked", "غير مربوط")
                )

                with st.expander(
                    f"Order #{oid} — {c_name} ({c_mobile}) | {tag_disp} | {st_disp}"
                ):
                    col_a, col_b = st.columns(2)
                    with col_a:
                        st.write(
                            f"**{tr('Delivery:', 'التوصيل:')}** {order.get('delivery_datetime', '-')}"
                        )
                        st.write(
                            f"**{tr('Box Weight:', 'وزن الصندوق:')}** {order.get('target_box_weight_kg', '-')} kg"
                        )
                        if order.get("estimated_total_egp") is not None:
                            st.write(
                                f"**{tr('Est. Value:', 'القيمة التقديرية:')}** {fmt_egp(float(order['estimated_total_egp']))}"
                            )
                        st.write(
                            f"**{tr('Instructions:', 'تعليمات:')}** {order.get('special_instructions') or tr('None', 'لا توجد')}"
                        )
                    with col_b:
                        raw_parts = [
                            k.replace("part_", "").replace("_", " ").title()
                            for k, v in order.items()
                            if k.startswith("part_") and v is True
                        ]
                        st.write(
                            f"**{tr('Parts:', 'الأجزاء:')}** "
                            + (", ".join(raw_parts) if raw_parts else "-")
                        )

                    cur_idx = (
                        status_options.index(st_val) if st_val in status_options else 0
                    )

                    def format_status(status: str) -> str:
                        if is_arabic:
                            return str(status_ar.get(status, status))
                        return str(status)

                    new_st = st.selectbox(
                        tr("Update Status", "تحديث الحالة"),
                        status_options,
                        index=cur_idx,
                        format_func=format_status,
                        key=f"status_{oid}",
                    )
                    if st.button(
                        tr("Save Status", "حفظ الحالة"), key=f"btn_status_{oid}"
                    ):
                        db.update_order_status_db(supabase, oid, new_st)
                        st.success(
                            tr(
                                f"Order #{oid} updated to {new_st}.",
                                f"تم تحديث الطلب #{oid}.",
                            )
                        )
                        st.rerun()
    except Exception as e:
        st.error(tr(f"Error loading orders: {e}", f"خطأ أثناء تحميل الطلبات: {e}"))

# ==============================================================================
# TAB 3: BUTCHER PERFORMANCE LOGS & PRODUCTIVITY ANALYTICS
# ==============================================================================
with tab3:
    st.subheader(tr("Butcher Performance & Analytics", "أداء وتحليلات الجزارين"))

    with st.expander(tr("➕ Add New Butcher", "➕ إضافة جزار جديد")):
        with st.form("add_butcher_form"):
            b_name = st.text_input(tr("Butcher Name", "اسم الجزار"))
            b_phone = st.text_input(tr("Phone Number", "رقم الجوال"))
            if (
                st.form_submit_button(tr("Save Butcher", "حفظ الجزار"))
                and b_name.strip()
            ):
                supabase.table("butchers").insert(
                    {
                        "butcher_name": b_name.strip(),
                        "phone_number": b_phone.strip(),
                        "is_active": True,
                    }
                ).execute()
                st.success(tr("Butcher added.", "تمت إضافة الجزار."))
                st.rerun()

    butchers = db.get_all_butchers(supabase) or []
    if butchers:
        butcher_map = {b["butcher_name"]: b["butcher_id"] for b in butchers}
        with st.form("performance_log_form"):
            c1, c2, c3, c4 = st.columns(4)
            selected_b = c1.selectbox(tr("Butcher", "الجزار"), list(butcher_map.keys()))
            work_date = c2.date_input(
                tr("Work Date", "تاريخ العمل"), value=date.today()
            )
            shift_hours = c3.number_input(
                tr("Shift Hours", "الساعات"),
                min_value=0.5,
                max_value=24.0,
                value=8.0,
                step=0.5,
            )
            task_role = c4.selectbox(
                tr("Role", "المهمة"),
                ["Slaughtering", "Cutting"],
                format_func=lambda r: (
                    ("ذبح" if r == "Slaughtering" else "تقطيع") if is_arabic else r
                ),
            )
            units_completed = st.number_input(
                tr("Units Completed", "الوحدات المنجزة"), min_value=1, value=1, step=1
            )
            notes = st.text_input(tr("Notes", "ملاحظات"))
            if st.form_submit_button(
                tr("📊 Log Performance", "📊 تسجيل الأداء"), type="primary"
            ):
                ok = db.log_butcher_performance(
                    supabase,
                    butcher_map[selected_b],
                    None,
                    work_date,
                    shift_hours,
                    task_role,
                    units_completed,
                    notes,
                )
                if ok:
                    st.success(tr("Performance logged.", "تم تسجيل الأداء."))
                    st.rerun()
                else:
                    st.error(tr("Failed to log performance.", "فشل تسجيل الأداء."))
    else:
        st.warning(tr("Add an active butcher first.", "يرجى إضافة جزار نشط أولاً."))

    try:
        logs = db.get_all_performance_logs(supabase) or []
        butchers_lookup = db.get_butchers_lookup(supabase) or {}
        if logs:
            df_logs = pd.DataFrame(logs)
            df_logs["Butcher"] = df_logs["butcher_id"].map(
                lambda bid: butchers_lookup.get(bid, tr("Unknown", "غير معروف"))
            )
            if "shift_hours" not in df_logs:
                df_logs["shift_hours"] = 0.0
            if "units_completed" not in df_logs:
                df_logs["units_completed"] = 0.0

            df_logs["shift_hours"] = pd.to_numeric(
                df_logs["shift_hours"], errors="coerce"
            ).fillna(0.0)
            df_logs["units_completed"] = pd.to_numeric(
                df_logs["units_completed"], errors="coerce"
            ).fillna(0.0)

            tot_units = df_logs["units_completed"].sum()
            tot_hours = df_logs["shift_hours"].sum()
            uph = (tot_units / tot_hours) if tot_hours > 0 else 0.0

            m1, m2, m3 = st.columns(3)
            m1.metric(tr("Total Units", "إجمالي الوحدات"), f"{tot_units:,.0f}")
            m2.metric(tr("Total Hours", "إجمالي الساعات"), f"{tot_hours:,.1f}")
            m3.metric(tr("Units / Hour", "الوحدات / ساعة"), f"{uph:.2f}")

            by_butcher = df_logs.groupby(["Butcher", "task_role"], as_index=False).agg(
                units=("units_completed", "sum"), hours=("shift_hours", "sum")
            )
            by_butcher["units_per_hr"] = (
                (by_butcher["units"] / by_butcher["hours"].replace(0, pd.NA))
                .fillna(0)
                .round(2)
            )
            st.markdown(
                tr(
                    "#### Productivity Summary by Butcher & Role",
                    "#### ملخص الإنتاجية حسب الجزار والمهمة",
                )
            )
            st.dataframe(by_butcher, use_container_width=True, hide_index=True)

            st.markdown(tr("#### Recent Logs", "#### السجلات الحديثة"))
            st.dataframe(df_logs, use_container_width=True, hide_index=True)

            csv_bytes = df_logs.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                tr("⬇️ Export Performance CSV", "⬇️ تصدير سجل الأداء CSV"),
                data=csv_bytes,
                file_name=f"butcher_performance_{date.today()}.csv",
                mime="text/csv",
            )
        else:
            st.info(tr("No performance logs yet.", "لا توجد سجلات أداء بعد."))
    except Exception as e:
        st.error(tr(f"Error loading logs: {e}", f"خطأ أثناء تحميل السجلات: {e}"))
