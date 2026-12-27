import os
import sys
import pandas as pd  # type: ignore[reportMissingModuleSource]
import streamlit as st
from streamlit.errors import StreamlitAPIException

try:
    st.set_page_config(page_title="Dashboard", layout="wide")
except StreamlitAPIException:
    pass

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
            title = card["title_ar"] if rtl else card["title_en"]
            desc = card["desc_ar"] if rtl else card["desc_en"]
            cta = card["cta_ar"] if rtl else card["cta_en"]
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
                            {card["icon"]} {title}
                        </div>
                        <div style="font-size: 0.88rem; color: #4a5568; min-height: 42px;">
                            {desc}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.page_link(card["page"], label=cta, icon=card["icon"])


CORE_OPERATIONAL_CARDS = [
    # Row 1
    {
        "icon": "📊",
        "title_en": t("nav_1"),
        "title_ar": t("nav_1"),
        "desc_en": "Live herd overview, newborn tracking, structural breakdown, and allocation charts.",
        "desc_ar": "نظرة مباشرة على القطيع النشط، المواليد، التوزيع الهيكلي، ونسب الفئات.",
        "page": "pages/1_📊_Strategic_Performance_Metrics.py",
        "cta_en": "Open Strategic Metrics",
        "cta_ar": "فتح مؤشرات الأداء",
    },
    {
        "icon": "🐏",
        "title_en": t("nav_2"),
        "title_ar": t("nav_2"),
        "desc_en": "Register new animals, process off-take status changes, and browse the herd matrix.",
        "desc_ar": "إضافة حيوانات جديدة، تنفيذ إجراءات الاستبعاد، واستعراض سجل القطيع.",
        "page": "pages/2_🐏_Active_Herd_Registry.py",
        "cta_en": "Open Herd Registry",
        "cta_ar": "فتح سجل القطيع",
    },
    {
        "icon": "🍼",
        "title_en": t("nav_3"),
        "title_ar": t("nav_3"),
        "desc_en": "Record single or multiple lambings, update dam status, and log newborn tags.",
        "desc_ar": "تسجيل الولادات الفردية أو المتعددة، تحديث حالة الأم، وإضافة المواليد.",
        "page": "pages/3_🍼_Birth_Event_Records.py",
        "cta_en": "Open Birth Records",
        "cta_ar": "فتح سجلات الولادة",
    },
    # Row 2
    {
        "icon": "⚖️",
        "title_en": t("nav_4"),
        "title_ar": t("nav_4"),
        "desc_en": "Track animal weights, feed consumed since last weighing, and feed costs.",
        "desc_ar": "متابعة أوزان الحيوانات، كميات العلف المستهلكة، وتكلفة التغذية.",
        "page": "pages/4_⚖️_Growth_Performance_Logs.py",
        "cta_en": "Open Growth Logs",
        "cta_ar": "فتح سجلات النمو",
    },
    {
        "icon": "🌾",
        "title_en": t("nav_5"),
        "title_ar": t("nav_5"),
        "desc_en": "Manage inbound receipts, category withdrawals, 21-day forecasts, and vouchers.",
        "desc_ar": "إدارة الواردات والسحب اليومي، توقعات 21 يوماً، وطباعة السندات.",
        "page": "pages/5_🌾_Feed_Inventory_Controller.py",
        "cta_en": "Open Feed Inventory",
        "cta_ar": "فتح مخزون العلف",
    },
    {
        "icon": "🛠️",
        "title_en": t("nav_6"),
        "title_ar": t("nav_6"),
        "desc_en": "Targeted administrative record corrections and database maintenance tools.",
        "desc_ar": "أدوات التصحيح الإداري المستهدف للسجلات ومراجعة سلامة البيانات.",
        "page": "pages/6_🛠️_Data_Entry_Corrections.py",
        "cta_en": "Open Data Corrections",
        "cta_ar": "فتح تصحيح البيانات",
    },
]

REPORTS_ANALYTICS_CARDS = [
    # Row 1: Performance & Lifecycle Modules (7, 8a, 8b)
    {
        "icon": "📈",
        "title_en": t("nav_7"),
        "title_ar": t("nav_7"),
        "desc_en": "Detailed herd and growth performance analytics across recorded cohorts.",
        "desc_ar": "تقارير تفصيلية لأداء القطيع ومعدلات النمو عبر الفئات.",
        "page": "pages/7_📈_Performance_Report.py",
        "cta_en": "Open Performance Report",
        "cta_ar": "فتح تقرير الأداء",
    },
    {
        "icon": "🐑",
        "title_en": t("nav_8a"),
        "title_ar": t("nav_8a"),
        "desc_en": "Track female lifecycle stages, breeding readiness, and reproductive milestones.",
        "desc_ar": "متابعة مراحل حياة الإناث، جاهزية التلقيح، والمؤشرات التناسلية.",
        "page": "pages/8a_Female_Lifecycle.py",
        "cta_en": "Open Female Lifecycle",
        "cta_ar": "فتح دورة حياة الإناث",
    },
    {
        "icon": "🐏",
        "title_en": t("nav_8b"),
        "title_ar": t("nav_8b"),
        "desc_en": "Track ram and male lifecycle stages, breeding readiness, and sire performance.",
        "desc_ar": "متابعة مراحل حياة الذكور والكباش، جاهزية التلقيح، وأداء الفحول.",
        "page": "pages/8b_Male_Lifecycle.py",
        "cta_en": "Open Male Lifecycle",
        "cta_ar": "فتح دورة حياة الذكور",
    },
    # Row 2: Executive Hub, Feed Audit & Cutting Management
    {
        "icon": "📑",
        "title_en": "Executive Reports Hub",
        "title_ar": "مركز التقارير التنفيذية",
        "desc_en": "6-report strategic suite covering valuation, unit economics, FCR, breeding, and off-take.",
        "desc_ar": "حزمة التقارير الاستراتيجية الستة للتقييم، اقتصاديات الوحدة، التحويل الغذائي، والاستبعاد.",
        "page": "pages/14_Executive_Reports.py",
        "cta_en": "Open Executive Hub",
        "cta_ar": "فتح مركز التقارير",
    },
    {
        "icon": "📊",
        "title_en": "Feed Audit Report",
        "title_ar": "تقرير مراجعة الأعلاف",
        "desc_en": "Cross-check nutritional mix recipes and intake rates against ledger feed expenses.",
        "desc_ar": "مطابقة نسب الخلطات الغذائية ومعدلات الاستهلاك مع مصروفات دفتر الأستاذ.",
        "page": "pages/13_📊_Feed_Audit_Report.py",
        "cta_en": "Open Feed Audit",
        "cta_ar": "فتح تقرير الأعلاف",
    },
    {
        "icon": "🥩",
        "title_en": "Cutting & Butcher Management",
        "title_ar": "إدارة التقطيع والجزارين",
        "desc_en": "Manage customer cutting orders, 12-part checklists, and butcher shift logs.",
        "desc_ar": "إدارة طلبات العملاء، قائمة الأجزاء الـ 12، وسجلات أداء الجزارين.",
        "page": "pages/15_cutting_management.py",
        "cta_en": "Open Cutting Desk",
        "cta_ar": "فتح إدارة التقطيع",
    },
    # Row 3: Audit & Breeding Reports (9, 10, 11)
    {
        "icon": "🔍",
        "title_en": t("nav_9"),
        "title_ar": t("nav_9"),
        "desc_en": "Audit data completeness, consistency, and record hygiene across tables.",
        "desc_ar": "فحص اكتمال البيانات وتدقيق السجلات عبر جداول النظام.",
        "page": "pages/9_🔍_Data_Audit_Report.py",
        "cta_en": "Open Data Audit",
        "cta_ar": "فتح تدقيق البيانات",
    },
    {
        "icon": "🍼",
        "title_en": t("nav_10"),
        "title_ar": t("nav_10"),
        "desc_en": "Projected lambing and reproductive schedule forecasts.",
        "desc_ar": "تقديرات مواسم الولادة والتوقعات التناسلية للقطيع.",
        "page": "pages/10_🍼_Breeding_Prediction_Report.py",
        "cta_en": "Open Breeding Prediction",
        "cta_ar": "فتح تنبؤ التكاثر",
    },
    {
        "icon": "📅",
        "title_en": t("nav_11"),
        "title_ar": t("nav_11"),
        "desc_en": "Identify ewes and sires ready for upcoming breeding cycles.",
        "desc_ar": "متابعة جاهزية الإناث والذكور لدورات التكاثر القادمة.",
        "page": "pages/11_📅_Breeding_Readiness_Report.py",
        "cta_en": "Open Breeding Readiness",
        "cta_ar": "فتح جاهزية التكاثر",
    },
    # Row 4: Off-Take History (12)
    {
        "icon": "📉",
        "title_en": t("nav_12"),
        "title_ar": t("nav_12"),
        "desc_en": "Historical review of sales, slaughter, mortality, and off-take movements.",
        "desc_ar": "سجل تاريخي لحالات البيع والذبح والنافق والاستبعاد.",
        "page": "pages/12_📉_Off_Take_History_Report.py",
        "cta_en": "Open Off-Take History",
        "cta_ar": "فتح تاريخ الاستبعاد",
    },
]

active_headcount, total_feed_kg, pending_cutting_orders, alerts_df = (
    _load_dashboard_kpis()
)
active_alerts_count = len(alerts_df)


def render_dashboard(rtl=False):
    """Unified Control Room View for English (LTR) and Arabic (RTL)."""
    dir_attr = "rtl" if rtl else "ltr"
    hero_title = (
        "نظام الإدارة الشامل لمزرعة جليلة" if rtl else "Jalila's Farm Control Center"
    )
    hero_subtitle = (
        "غرفة التحكم التنفيذية — أهلاً وسهلاً بك!"
        if rtl
        else "Executive Control Room — Welcome!"
    )

    st.markdown(
        f"""
        <div dir="{dir_attr}" style="
            background-color: #eef3ee;
            border: 1px solid #c7d6c7;
            border-radius: 10px;
            padding: 16px 20px;
            text-align: center;
            margin-bottom: 14px;
        ">
            <h1 style="margin: 0; color: #1b4332; text-align: center !important;">{hero_title}</h1>
            <p style="margin: 4px 0 0 0; color: #2d6a4f; font-weight: 600; text-align: center !important;">
                {hero_subtitle}
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    if rtl:
        k1.metric("إجمالي القطيع النشط", f"{active_headcount} رأس")
        k2.metric("مخزون العلف", f"{total_feed_kg:,.0f} كجم")
        k3.metric("طلبات التقطيع المعلقة", f"{pending_cutting_orders} طلبات")
        with k4:
            st.metric("تنبيهات تشغيلية نشطة", f"{active_alerts_count} تنبيهات")
            btn_label = (
                "إخفاء جدول التنبيهات"
                if st.session_state["show_alerts_table"]
                else f"عرض التنبيهات ({active_alerts_count})"
            )
            if st.button(btn_label, key="toggle_alerts_ar", width="stretch"):
                st.session_state["show_alerts_table"] = not st.session_state[
                    "show_alerts_table"
                ]
                st.rerun()
    else:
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

    _render_alerts_drawer(alerts_df, rtl=rtl)

    st.markdown("---")
    st.subheader("التطبيقات التشغيلية الأساسية" if rtl else "Core Operational Modules")
    _render_card_grid(CORE_OPERATIONAL_CARDS, cols_per_row=3, rtl=rtl)

    st.markdown("---")
    st.subheader(
        "التقارير والتحليلات وإدارة التقطيع"
        if rtl
        else "Reports, Analytics & Commercial Processing"
    )
    _render_card_grid(REPORTS_ANALYTICS_CARDS, cols_per_row=3, rtl=rtl)


render_dashboard(rtl=is_arabic)
