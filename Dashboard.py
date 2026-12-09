import os
import sys
import pandas as pd  # type: ignore[reportMissingModuleSource]
import streamlit as st

st.set_page_config(page_title="Dashboard", layout="wide")

# Force authentication check before loading dashboard content
if not st.session_state.get("authenticated", False):
    st.warning("🔒 Access Denied. Please log in.")
    st.switch_page("app.py")

# ===================================================
# 📂 Path management
# ===================================================
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

import database as db
from translations import init_language_state, t, apply_rtl_styling

init_language_state()
apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"

if "show_alerts_table" not in st.session_state:
    st.session_state["show_alerts_table"] = False


def _load_dashboard_kpis():
    """Fetch live counts for active herd, feed inventory, cutting orders, and actionable alerts."""
    active_count = 0
    feed_stock_kg = 0.0
    pending_orders = 0
    alert_records = []

    # 1. Herd table: Active headcount + health/vet alerts (excluding off-take and LostTag#)
    try:
        df_herd = db.get_table_data("herd")
        if not df_herd.empty and "status" in df_herd.columns:
            excluded = set(db.get_excluded_statuses())
            active_df = df_herd[~df_herd["status"].isin(excluded)].copy()
            active_count = int(len(active_df))

            # Flag living animals needing health/veterinary attention
            health_alerts = active_df[
                active_df["status"].astype(str).isin(["Sick", "Vet"])
            ]
            for _, row in health_alerts.iterrows():
                alert_records.append(
                    {
                        "Source / المصدر": "Herd / القطيع",
                        "ID / Tag": str(row.get("tag_no", "")),
                        "Category / الفئة": str(row.get("category", "")),
                        "Current Value / الحالة": str(row.get("status", "")),
                        "Alert Reason / سبب التنبيه": (
                            "Animal requires medical/vet attention"
                            if not is_arabic
                            else "الحيوان يحتاج متابعة صحية / بيطرية"
                        ),
                    }
                )
    except Exception:
        pass

    # 2. Inventory table: Total active stock + low-stock reorder alerts
    try:
        df_inv = db.get_table_data("inventory")
        if not df_inv.empty and "quantity_kg" in df_inv.columns:
            active_inv = (
                df_inv[df_inv["is_active"] == 1].copy()
                if "is_active" in df_inv.columns
                else df_inv.copy()
            )
            qty_series = pd.Series(
                pd.to_numeric(active_inv["quantity_kg"].to_numpy(), errors="coerce"),
                index=active_inv.index,
                dtype="float64",
            ).fillna(0.0)
            feed_stock_kg = float(qty_series.sum())

            if "reorder_level_kg" in active_inv.columns:
                reorder_series = pd.Series(
                    pd.to_numeric(
                        active_inv["reorder_level_kg"].to_numpy(), errors="coerce"
                    ),
                    index=active_inv.index,
                    dtype="float64",
                ).fillna(0.0)
                low_stock_df = active_inv[qty_series <= reorder_series]
                for _, row in low_stock_df.iterrows():
                    q_val = float(
                        pd.to_numeric(row.get("quantity_kg", 0), errors="coerce") or 0
                    )
                    r_val = float(
                        pd.to_numeric(row.get("reorder_level_kg", 0), errors="coerce")
                        or 0
                    )
                    alert_records.append(
                        {
                            "Source / المصدر": "Feed Inventory / مخزون الأعلاف",
                            "ID / Tag": str(row.get("item_name", "")),
                            "Category / الفئة": "Feed Ingredient / مكون علف",
                            "Current Value / الحالة": f"{q_val:,.1f} kg (Min: {r_val:,.1f} kg)",
                            "Alert Reason / سبب التنبيه": (
                                "Stock at or below reorder threshold"
                                if not is_arabic
                                else "المخزون عند أو أقل من حد إعادة الطلب"
                            ),
                        }
                    )
    except Exception:
        pass

    # 3. Cutting orders table: Pending orders count
    try:
        orders_data = db.get_all_cutting_orders(db.supabase)
        if orders_data:
            pending_orders = sum(
                1 for o in orders_data if str(o.get("status", "")).lower() == "pending"
            )
    except Exception:
        pass

    alerts_df = pd.DataFrame(alert_records)
    return active_count, feed_stock_kg, pending_orders, alerts_df


def _render_alerts_drawer(alerts_df, rtl=False):
    """Render expandable/toggled alert details table when the user clicks the alerts button."""
    if not st.session_state.get("show_alerts_table", False):
        return

    st.markdown("---")
    if rtl:
        st.subheader("🚨 تفاصيل التنبيهات التشغيلية النشطة")
    else:
        st.subheader("🚨 Active Operational Alerts Details")

    if alerts_df.empty:
        st.success(
            "لا توجد تنبيهات تشغيلية حالياً — جميع مستويات الأعلاف وحالة القطيع طبيعية."
            if rtl
            else "No active operational alerts — all feed stock levels and herd statuses are normal."
        )
    else:
        st.dataframe(alerts_df, width="stretch", hide_index=True)


def _render_card_grid(cards, cols_per_row=3, rtl=False):
    """Render styled navigation cards with title, description, and page link."""
    dir_attr = "rtl" if rtl else "ltr"
    align_css = "right" if rtl else "left"

    for start_idx in range(0, len(cards), cols_per_row):
        row_cards = cards[start_idx : start_idx + cols_per_row]
        cols = st.columns(cols_per_row)
        for col_idx, card in enumerate(row_cards):
            with cols[col_idx]:
                st.markdown(
                    f"""
                    <div dir="{dir_attr}" style="
                        border: 1px solid #d6d0c4;
                        border-radius: 10px;
                        padding: 14px 16px;
                        margin-bottom: 8px;
                        background-color: #fbfaf7;
                        text-align: {align_css};
                    ">
                        <div style="font-size: 1.05rem; font-weight: 700; color: #1f3a2e; margin-bottom: 4px;">
                            {card["icon"]} {card["title"]}
                        </div>
                        <div style="font-size: 0.88rem; color: #4a5568; min-height: 42px;">
                            {card["desc"]}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.page_link(card["page"], label=card["cta"], icon=card["icon"])


active_headcount, total_feed_kg, pending_cutting_orders, alerts_df = (
    _load_dashboard_kpis()
)
active_alerts_count = len(alerts_df)


def render_english_view():
    """Dedicated English Control Room View (LTR)."""
    st.markdown(
        """
        <div dir="ltr" style="
            background-color: #eef3ee;
            border: 1px solid #c7d6c7;
            border-radius: 10px;
            padding: 16px 20px;
            text-align: center;
            margin-bottom: 14px;
        ">
            <h1 style="margin: 0; color: #1b4332;">Jalila's Farm Control Center</h1>
            <p style="margin: 4px 0 0 0; color: #2d6a4f; font-weight: 600;">
                Executive Control Room — Welcome!
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Active Headcount", f"{active_headcount} head")
    k2.metric("Feed Inventory Stock", f"{total_feed_kg:,.0f} kg")
    k3.metric("Pending Cutting Orders", f"{pending_cutting_orders} orders")
    with k4:
        st.metric("Active Operational Alerts", f"{active_alerts_count} alerts")
        btn_label = (
            "Hide Alerts Table"
            if st.session_state["show_alerts_table"]
            else f"View Alerts ({active_alerts_count})"
        )
        if st.button(btn_label, key="toggle_alerts_en", width="stretch"):
            st.session_state["show_alerts_table"] = not st.session_state[
                "show_alerts_table"
            ]
            st.rerun()

    _render_alerts_drawer(alerts_df, rtl=False)

    st.markdown("---")
    st.subheader("Core Operational Modules")
    operational_cards = [
        {
            "icon": "📊",
            "title": t("nav_1"),
            "desc": "Live herd overview, newborn tracking, structural breakdown, and allocation charts.",
            "page": "pages/1_📊_Strategic_Performance_Metrics.py",
            "cta": "Open Strategic Metrics",
        },
        {
            "icon": "🐏",
            "title": t("nav_2"),
            "desc": "Register new animals, process off-take status changes, and browse the herd matrix.",
            "page": "pages/2_🐏_Active_Herd_Registry.py",
            "cta": "Open Herd Registry",
        },
        {
            "icon": "🍼",
            "title": t("nav_3"),
            "desc": "Record single or multiple lambings, update dam status, and log newborn tags.",
            "page": "pages/3_🍼_Birth_Event_Records.py",
            "cta": "Open Birth Records",
        },
        {
            "icon": "⚖️",
            "title": t("nav_4"),
            "desc": "Track animal weights, feed consumed since last weighing, and feed costs.",
            "page": "pages/4_⚖️_Growth_Performance_Logs.py",
            "cta": "Open Growth Logs",
        },
        {
            "icon": "🌾",
            "title": t("nav_5"),
            "desc": "Manage inbound receipts, category withdrawals, 21-day forecasts, and vouchers.",
            "page": "pages/5_🌾_Feed_Inventory_Controller.py",
            "cta": "Open Feed Inventory",
        },
        {
            "icon": "🛠️",
            "title": t("nav_6"),
            "desc": "Targeted administrative record corrections and database maintenance tools.",
            "page": "pages/6_🛠️_Data_Entry_Corrections.py",
            "cta": "Open Data Corrections",
        },
    ]
    _render_card_grid(operational_cards, cols_per_row=3, rtl=False)

    st.markdown("---")
    st.subheader("Reports, Analytics & Commercial Processing")
    report_cards = [
        {
            "icon": "📑",
            "title": "Executive Reports Hub",
            "desc": "6-report strategic suite covering valuation, unit economics, FCR, breeding, and off-take.",
            "page": "pages/14_Executive_Reports.py",
            "cta": "Open Executive Hub",
        },
        {
            "icon": "📊",
            "title": "Feed Audit Report",
            "desc": "Cross-check nutritional mix recipes and intake rates against ledger feed expenses.",
            "page": "pages/13_📊_Feed_Audit_Report.py",
            "cta": "Open Feed Audit",
        },
        {
            "icon": "🥩",
            "title": "Cutting & Butcher Management",
            "desc": "Manage customer cutting orders, 12-part checklists, and butcher shift logs.",
            "page": "pages/15_cutting_management.py",
            "cta": "Open Cutting Desk",
        },
        {
            "icon": "📈",
            "title": t("nav_7"),
            "desc": "Detailed herd and growth performance analytics across recorded cohorts.",
            "page": "pages/7_📈_Performance_Report.py",
            "cta": "Open Performance Report",
        },
        {
            "icon": "🏆",
            "title": t("nav_8"),
            "desc": "Summarized achievement benchmarks and key herd milestones.",
            "page": "pages/8_🏆_Summarized_Achievement_Performance_Report.py",
            "cta": "Open Achievements",
        },
        {
            "icon": "🔍",
            "title": t("nav_9"),
            "desc": "Audit data completeness, consistency, and record hygiene across tables.",
            "page": "pages/9_🔍_Data_Audit_Report.py",
            "cta": "Open Data Audit",
        },
        {
            "icon": "🍼",
            "title": t("nav_10"),
            "desc": "Projected lambing and reproductive schedule forecasts.",
            "page": "pages/10_🍼_Breeding_Prediction_Report.py",
            "cta": "Open Breeding Prediction",
        },
        {
            "icon": "📅",
            "title": t("nav_11"),
            "desc": "Identify ewes and sires ready for upcoming breeding cycles.",
            "page": "pages/11_📅_Breeding_Readiness_Report.py",
            "cta": "Open Breeding Readiness",
        },
        {
            "icon": "📉",
            "title": t("nav_12"),
            "desc": "Historical review of sales, slaughter, mortality, and off-take movements.",
            "page": "pages/12_📉_Off_Take_History_Report.py",
            "cta": "Open Off-Take History",
        },
    ]
    _render_card_grid(report_cards, cols_per_row=3, rtl=False)


def render_arabic_view():
    """Dedicated Arabic Control Room View (RTL)."""
    st.markdown(
        """
        <div dir="rtl" style="
            background-color: #eef3ee;
            border: 1px solid #c7d6c7;
            border-radius: 10px;
            padding: 16px 20px;
            text-align: center;
            margin-bottom: 14px;
        ">
            <h1 style="margin: 0; color: #1b4332;">نظام الإدارة الشامل لمزرعة جليلة</h1>
            <p style="margin: 4px 0 0 0; color: #2d6a4f; font-weight: 600;">
                غرفة التحكم التنفيذية — أهلاً وسهلاً بك!
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("إجمالي القطيع النشط", f"{active_headcount} رأس")
    k2.metric("مخزون العلف", f"{total_feed_kg:,.0f} كجم")
    k3.metric("طلبات التقطيع المعلقة", f"{pending_cutting_orders} طلبات")
    with k4:
        st.metric("تنبيهات تشغيلية نشطة", f"{active_alerts_count} تنبيهات")
        btn_label_ar = (
            "إخفاء جدول التنبيهات"
            if st.session_state["show_alerts_table"]
            else f"عرض التنبيهات ({active_alerts_count})"
        )
        if st.button(btn_label_ar, key="toggle_alerts_ar", width="stretch"):
            st.session_state["show_alerts_table"] = not st.session_state[
                "show_alerts_table"
            ]
            st.rerun()

    _render_alerts_drawer(alerts_df, rtl=True)

    st.markdown("---")
    st.subheader("التطبيقات التشغيلية الأساسية")
    operational_cards_ar = [
        {
            "icon": "📊",
            "title": t("nav_1"),
            "desc": "نظرة مباشرة على القطيع النشط، المواليد، التوزيع الهيكلي، ونسب الفئات.",
            "page": "pages/1_📊_Strategic_Performance_Metrics.py",
            "cta": "فتح مؤشرات الأداء",
        },
        {
            "icon": "🐏",
            "title": t("nav_2"),
            "desc": "إضافة حيوانات جديدة، تنفيذ إجراءات الاستبعاد، واستعراض سجل القطيع.",
            "page": "pages/2_🐏_Active_Herd_Registry.py",
            "cta": "فتح سجل القطيع",
        },
        {
            "icon": "🍼",
            "title": t("nav_3"),
            "desc": "تسجيل الولادات الفردية أو المتعددة، تحديث حالة الأم، وإضافة المواليد.",
            "page": "pages/3_🍼_Birth_Event_Records.py",
            "cta": "فتح سجلات الولادة",
        },
        {
            "icon": "⚖️",
            "title": t("nav_4"),
            "desc": "متابعة أوزان الحيوانات، كميات العلف المستهلكة، وتكلفة التغذية.",
            "page": "pages/4_⚖️_Growth_Performance_Logs.py",
            "cta": "فتح سجلات النمو",
        },
        {
            "icon": "🌾",
            "title": t("nav_5"),
            "desc": "إدارة الواردات والسحب اليومي، توقعات 21 يوماً، وطباعة السندات.",
            "page": "pages/5_🌾_Feed_Inventory_Controller.py",
            "cta": "فتح مخزون العلف",
        },
        {
            "icon": "🛠️",
            "title": t("nav_6"),
            "desc": "أدوات التصحيح الإداري المستهدف للسجلات ومراجعة سلامة البيانات.",
            "page": "pages/6_🛠️_Data_Entry_Corrections.py",
            "cta": "فتح تصحيح البيانات",
        },
    ]
    _render_card_grid(operational_cards_ar, cols_per_row=3, rtl=True)

    st.markdown("---")
    st.subheader("التقارير والتحليلات وإدارة التقطيع")
    report_cards_ar = [
        {
            "icon": "📑",
            "title": "مركز التقارير التنفيذية",
            "desc": "حزمة التقارير الاستراتيجية الستة للتقييم، اقتصاديات الوحدة، التحويل الغذائي، والاستبعاد.",
            "page": "pages/14_Executive_Reports.py",
            "cta": "فتح مركز التقارير",
        },
        {
            "icon": "📊",
            "title": "تقرير مراجعة الأعلاف",
            "desc": "مطابقة نسب الخلطات الغذائية ومعدلات الاستهلاك مع مصروفات دفتر الأستاذ.",
            "page": "pages/13_📊_Feed_Audit_Report.py",
            "cta": "فتح تقرير الأعلاف",
        },
        {
            "icon": "🥩",
            "title": "إدارة التقطيع والجزارين",
            "desc": "إدارة طلبات العملاء، قائمة الأجزاء الـ 12، وسجلات أداء الجزارين.",
            "page": "pages/15_cutting_management.py",
            "cta": "فتح إدارة التقطيع",
        },
        {
            "icon": "📈",
            "title": t("nav_7"),
            "desc": "تقارير تفصيلية لأداء القطيع ومعدلات النمو عبر الفئات.",
            "page": "pages/7_📈_Performance_Report.py.py",
            "cta": "فتح تقرير الأداء",
        },
        {
            "icon": "🏆",
            "title": t("nav_8"),
            "desc": "ملخص الإنجازات والمؤشرات التشغيلية الرئيسية للقطيع.",
            "page": "pages/8_🏆_Summarized_Achievement_Performance_Report.py",
            "cta": "فتح الإنجازات",
        },
        {
            "icon": "🔍",
            "title": t("nav_9"),
            "desc": "فحص اكتمال البيانات وتدقيق السجلات عبر جداول النظام.",
            "page": "pages/9_🔍_Data_Audit_Report.py",
            "cta": "فتح تدقيق البيانات",
        },
        {
            "icon": "🍼",
            "title": t("nav_10"),
            "desc": "تقديرات مواسم الولادة والتوقعات التناسلية للقطيع.",
            "page": "pages/10_🍼_Breeding_Prediction_Report.py",
            "cta": "فتح تنبؤ التكاثر",
        },
        {
            "icon": "📅",
            "title": t("nav_11"),
            "desc": "متابعة جاهزية الإناث والذكور لدورات التكاثر القادمة.",
            "page": "pages/11_📅_Breeding_Readiness_Report.py",
            "cta": "فتح جاهزية التكاثر",
        },
        {
            "icon": "📉",
            "title": t("nav_12"),
            "desc": "سجل تاريخي لحالات البيع والذبح والنافق والاستبعاد.",
            "page": "pages/12_📉_Off_Take_History_Report.py",
            "cta": "فتح تاريخ الاستبعاد",
        },
    ]
    _render_card_grid(report_cards_ar, cols_per_row=3, rtl=True)


if is_arabic:
    render_arabic_view()
else:
    render_english_view()
