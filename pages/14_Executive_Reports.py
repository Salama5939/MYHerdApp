import os
import sys
import database as db
import pandas as pd
import plotly.express as px
import streamlit as st
from translations import apply_rtl_styling, init_language_state, t

# ===================================================
# 📂 Path management (must precede local report imports)
# ===================================================
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

from Herd_reports_Center_2 import render_live_reports_center

# ===================================================
# 🖥️ Page Configuration & Security Gate
# ===================================================
st.set_page_config(
    page_title="Executive Reports & Board Analytics",
    page_icon="📑",
    layout="wide",
)

if "authenticated" not in st.session_state or not st.session_state.get(
    "authenticated", False
):
    st.warning("🔒 Access Denied. Please log in on the main Home Page first.")
    st.stop()

init_language_state()
apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"


def tr(en_text: str, ar_text: str) -> str:
    return ar_text if is_arabic else en_text


def refresh_report_caches() -> None:
    for fn_name in (
        "get_table_data",
        "fetch_feed_ingredients",
        "fetch_daily_ration_summary",
    ):
        fn = getattr(db, fn_name, None)
        clear_fn = getattr(fn, "clear", None)
        if callable(fn) and callable(clear_fn):
            try:
                clear_fn()
            except Exception:
                pass
    try:
        st.cache_data.clear()
    except Exception:
        pass


@st.cache_data(ttl=15)
def load_exec_guardrail_summary() -> pd.DataFrame:
    exec_custom = getattr(db, "execute_custom_query", None)
    if callable(exec_custom):
        try:
            res = exec_custom(
                "SELECT * FROM public.view_executive_summary_verified LIMIT 1;",
                (),
                is_select=True,
            )
            if isinstance(res, pd.DataFrame) and not res.empty:
                return res
            if isinstance(res, list) and res:
                return pd.DataFrame(res)
        except Exception:
            pass
    get_tbl = getattr(db, "get_table_data", None)
    if callable(get_tbl):
        try:
            df_t = get_tbl("view_executive_summary_verified")
            if isinstance(df_t, pd.DataFrame):
                return df_t
        except Exception:
            pass
    return pd.DataFrame()


def format_csv_bom(df: pd.DataFrame) -> bytes:
    # UTF-8 with BOM ensures Arabic labels render cleanly in Excel on Windows
    return df.to_csv(index=False).encode("utf-8-sig")


# ===================================================
# 🧭 Header, Home Navigation & Refresh Bar
# ===================================================
st.title(
    tr(
        "📑 Executive Reports & Board Analytics",
        "📑 مركز التقارير التنفيذية وتحليلات مجلس الإدارة",
    )
)
st.caption(
    tr(
        "Board-level biological asset valuation, per-tag unit economics, feed inventory audit, and live herd exports.",
        "تقييم الأصول البيولوجية، واقتصاديات وحدات الأذن، ومراجعة مخزون الأعلاف، وتصدير تقارير القطيع الحية لمجلس الإدارة.",
    )
)

col_h1, col_h2, col_h3 = st.columns([2, 4, 2])
with col_h1:
    db.draw_home_button()
with col_h3:
    if st.button(
        tr("🔄 Refresh Report Data", "🔄 تحديث بيانات التقارير"),
        width="stretch",
        key="p14_refresh_btn",
    ):
        refresh_report_caches()
        st.rerun()

st.markdown("---")

# ===================================================
# 🛡️ Executive Summary Guardrail Banner & Top KPIs
# ===================================================
df_guard = load_exec_guardrail_summary()
if df_guard is not None and not df_guard.empty:
    g0 = df_guard.iloc[0]
    held_items = int(
        pd.to_numeric(g0.get("held_audit_items_count", 0), errors="coerce") or 0
    )
    raw_banner = str(g0.get("executive_recheck_banner", "") or "").strip()

    if held_items > 0:
        st.warning(
            raw_banner
            or tr(
                f"{held_items} audit item(s) are currently held or pending review.",
                f"يوجد ({held_items}) من بنود التدقيق قيد المراجعة أو الإيقاف.",
            )
        )
    else:
        st.success(
            tr(
                "All audited items are cleared and reflected in Executive Summaries.",
                "جميع بنود التدقيق معتمدة ومُنعكسة في الملخصات التنفيذية.",
            )
        )

    gk1, gk2, gk3, gk4 = st.columns(4)
    gk1.metric(
        tr("Verified Herd Sales (EGP)", "مبيعات القطيع المعتمدة (ج.م.)"),
        f"{float(pd.to_numeric(g0.get('verified_herd_sales', 0), errors='coerce') or 0):,.2f}",
    )
    gk2.metric(
        tr("Verified Feed Cost (EGP)", "تكلفة الأعلاف المعتمدة (ج.م.)"),
        f"{float(pd.to_numeric(g0.get('verified_feed_cost', 0), errors='coerce') or 0):,.2f}",
    )
    gk3.metric(
        tr("Verified Herd Purchases (EGP)", "مشتريات القطيع المعتمدة (ج.م.)"),
        f"{float(pd.to_numeric(g0.get('verified_herd_purchase_price', 0), errors='coerce') or 0):,.2f}",
    )
    gk4.metric(
        tr("Held Audit Items", "البنود المعلقة / الموقوفة"),
        str(held_items),
    )

st.markdown("---")

# ===================================================
# 🗂️ Navigation Tabs for Executive Suites
# ===================================================
tab1, tab2, tab3, tab4 = st.tabs(
    [
        tr("⚖️ Biological Asset Valuation", "⚖️ تقييم الأصول البيولوجية"),
        tr("📊 Tag-Level Unit Economics", "📊 اقتصاديات وحدات الأذن"),
        tr("🌾 Feed Inventory Audit", "🌾 مراجعة مخزون الأعلاف"),
        tr(
            "📥 Live Herd Reports (Excel & PDF)", "📥 تقارير القطيع الحية (Excel & PDF)"
        ),
    ]
)

# ===================================================
# TAB 1: Biological Asset Valuation
# ===================================================
with tab1:
    st.subheader(
        tr(
            "Biological Asset Capitalization & Headcount Valuation",
            "رسملة الأصول البيولوجية وتقييم الرؤوس",
        )
    )
    st.markdown(
        tr(
            "Active/Healthy headcounts valued against fixed breeding/replacement tier rates. Fattening animals (0 fixed tier rate) are tracked by weight and unit economics.",
            "تقييم أعداد القطيع السليم النشط مقابل معدلات الفئات الثابتة؛ بينما تُتابع فئة التسمين (ذات السعر الثابت 0) حسب الوزن واقتصاديات الوحدة.",
        )
    )

    try:
        bio_data = db.get_biological_asset_valuation()
        if bio_data:
            df_bio = pd.DataFrame(bio_data)

            total_valuation = (
                float(
                    pd.to_numeric(df_bio["total_asset_value"], errors="coerce")
                    .fillna(0)
                    .sum()
                )
                if "total_asset_value" in df_bio.columns
                else 0.0
            )
            total_head = (
                int(
                    pd.to_numeric(df_bio["total_headcount"], errors="coerce")
                    .fillna(0)
                    .sum()
                )
                if "total_headcount" in df_bio.columns
                else 0
            )

            col1, col2 = st.columns(2)
            col1.metric(
                tr("Total Active Headcount", "إجمالي القطيع النشط"),
                f"{total_head:,}",
            )
            col2.metric(
                tr(
                    "Total Biological Asset Capital", "إجمالي رأس مال الأصول البيولوجية"
                ),
                f"{total_valuation:,.2f} EGP",
            )

            disp_bio = df_bio.copy()
            if "category" in disp_bio.columns:
                disp_bio["category_label"] = disp_bio["category"].apply(
                    lambda v: t(str(v).strip()) if pd.notna(v) else ""
                )
            else:
                disp_bio["category_label"] = ""

            if "status" in disp_bio.columns and is_arabic:
                disp_bio["status"] = disp_bio["status"].apply(
                    lambda v: t(str(v).strip()) if pd.notna(v) else ""
                )

            if not disp_bio.empty and "total_asset_value" in disp_bio.columns:
                fig_bio = px.bar(
                    disp_bio,
                    x="category_label",
                    y="total_asset_value",
                    text_auto=True,
                    title=tr(
                        "Biological Asset Capital by Category (EGP)",
                        "قيمة الأصول البيولوجية حسب الفئة (ج.م.)",
                    ),
                    labels={
                        "category_label": tr("Category", "الفئة"),
                        "total_asset_value": tr(
                            "Asset Value (EGP)", "قيمة الأصل (ج.م.)"
                        ),
                    },
                )
                st.plotly_chart(fig_bio, width="stretch")

            st.markdown("---")
            tbl_bio = disp_bio.drop(columns=["category_label"], errors="ignore")
            if is_arabic:
                tbl_bio = tbl_bio.rename(
                    columns={
                        "category": "الفئة",
                        "status": "الحالة",
                        "total_headcount": "عدد الرؤوس",
                        "valuation_per_head": "تقييم الرأس (ج.م.)",
                        "total_asset_value": "إجمالي القيمة (ج.م.)",
                    }
                )
            st.dataframe(tbl_bio, width="stretch", hide_index=True)

            st.download_button(
                label=tr("Download Valuation CSV", "تحميل تقرير التقييم (CSV)"),
                data=format_csv_bom(df_bio),
                file_name="biological_asset_valuation.csv",
                mime="text/csv",
                key="p14_dl_bio_csv",
            )
        else:
            st.warning(
                tr(
                    "No records found in biological asset valuation view.",
                    "لا توجد سجلات في عرض تقييم الأصول البيولوجية.",
                )
            )
    except Exception as e:
        st.error(f"Error loading biological asset valuation: {e}")

# ===================================================
# TAB 2: Tag-Level Unit Economics
# ===================================================
with tab2:
    st.subheader(
        tr(
            "Individual Animal Profit Centers & Unit Economics",
            "مراكز ربحية الحيوانات الفردية واقتصاديات الوحدة",
        )
    )
    st.markdown(
        tr(
            "Tracking acquisition costs, accumulated feed costs from weight logs, and realized sales margins per tag.",
            "تتبع تكاليف الاستحواذ، ومصروفات الأعلاف المتراكمة من سجلات الأوزان، وهوامش المبيعات المحققة لكل رقم أذن.",
        )
    )

    try:
        tag_data = db.get_tag_unit_economics()
        if tag_data:
            df_tag = pd.DataFrame(tag_data)

            fc1, fc2 = st.columns(2)
            if "category" in df_tag.columns:
                cat_list = ["All"] + sorted(
                    df_tag["category"]
                    .dropna()
                    .astype(str)
                    .str.strip()
                    .unique()
                    .tolist()
                )
                cat_filter = fc1.selectbox(
                    tr("Filter by Category", "تصفية حسب الفئة"),
                    options=cat_list,
                    format_func=lambda v: tr("All", "الكل") if v == "All" else t(v),
                    key="p14_tag_cat_filter",
                )
                if cat_filter != "All":
                    df_tag = df_tag[
                        df_tag["category"].astype(str).str.strip() == cat_filter
                    ]

            if "status" in df_tag.columns:
                status_list = ["All"] + sorted(
                    df_tag["status"].dropna().astype(str).str.strip().unique().tolist()
                )
                status_filter = fc2.selectbox(
                    tr("Filter by Status", "تصفية حسب الحالة"),
                    options=status_list,
                    format_func=lambda v: tr("All", "الكل") if v == "All" else t(v),
                    key="p14_tag_status_filter",
                )
                if status_filter != "All":
                    df_tag = df_tag[
                        df_tag["status"].astype(str).str.strip() == status_filter
                    ]

            tot_purch = (
                float(
                    pd.to_numeric(df_tag["purchase_price"], errors="coerce")
                    .fillna(0)
                    .sum()
                )
                if "purchase_price" in df_tag.columns
                else 0.0
            )
            tot_feed = (
                float(
                    pd.to_numeric(df_tag["total_feed_cost"], errors="coerce")
                    .fillna(0)
                    .sum()
                )
                if "total_feed_cost" in df_tag.columns
                else 0.0
            )
            tot_sales = (
                float(
                    pd.to_numeric(df_tag["total_sales"], errors="coerce")
                    .fillna(0)
                    .sum()
                )
                if "total_sales" in df_tag.columns
                else 0.0
            )
            total_net = (
                float(
                    pd.to_numeric(df_tag["net_profit"], errors="coerce").fillna(0).sum()
                )
                if "net_profit" in df_tag.columns
                else 0.0
            )

            m1, m2, m3, m4 = st.columns(4)
            m1.metric(
                tr("Evaluated Animals", "الحيوانات المقيمة"),
                f"{len(df_tag):,}",
            )
            m2.metric(
                tr("Acquisition Cost (EGP)", "تكلفة الشراء (ج.م.)"),
                f"{tot_purch:,.2f}",
            )
            m3.metric(
                tr("Feed Cost (EGP)", "تكلفة الأعلاف (ج.م.)"),
                f"{tot_feed:,.2f}",
            )
            m4.metric(
                tr("Net Margin / Profit (EGP)", "صافي الربح / الهامش (ج.م.)"),
                f"{total_net:,.2f}",
            )

            st.markdown("---")
            tbl_tag = df_tag.copy()
            if is_arabic:
                if "category" in tbl_tag.columns:
                    tbl_tag["category"] = tbl_tag["category"].apply(
                        lambda v: t(str(v).strip()) if pd.notna(v) else ""
                    )
                if "status" in tbl_tag.columns:
                    tbl_tag["status"] = tbl_tag["status"].apply(
                        lambda v: t(str(v).strip()) if pd.notna(v) else ""
                    )
                tbl_tag = tbl_tag.rename(
                    columns={
                        "tag_no": "رقم الأذن",
                        "category": "الفئة",
                        "status": "الحالة",
                        "purchase_price": "سعر الشراء (ج.م.)",
                        "total_feed_cost": "تكلفة الأعلاف (ج.م.)",
                        "total_sales": "إجمالي المبيعات (ج.م.)",
                        "net_profit": "صافي الربح / الهامش (ج.م.)",
                    }
                )
            st.dataframe(tbl_tag, width="stretch", hide_index=True)

            st.download_button(
                label=tr(
                    "Download Unit Economics CSV",
                    "تحميل تقرير اقتصاديات الوحدات (CSV)",
                ),
                data=format_csv_bom(df_tag),
                file_name="tag_unit_economics.csv",
                mime="text/csv",
                key="p14_dl_tag_csv",
            )
        else:
            st.warning(
                tr(
                    "No records found in unit economics view.",
                    "لا توجد سجلات في عرض اقتصاديات الوحدات.",
                )
            )
    except Exception as e:
        st.error(f"Error loading unit economics: {e}")

# ===================================================
# TAB 3: Feed Inventory Audit
# ===================================================
with tab3:
    st.subheader(
        tr(
            "Feed Inventory Valuation & Reorder Audit",
            "تقييم مخزون الأعلاف ومراجعة حدود الطلب",
        )
    )
    st.markdown(
        tr(
            "Reconciliation of physical inbound purchase logs against active stock levels and unit costs.",
            "مطابقة سجلات واردات المخزون مقابل أرصدة المخزون الحالية وتكاليف الوحدات.",
        )
    )

    try:
        feed_data = db.get_feed_inventory_audit()
        if feed_data:
            df_feed = pd.DataFrame(feed_data)

            total_stock_value = (
                float(
                    pd.to_numeric(df_feed["total_stock_cost"], errors="coerce")
                    .fillna(0)
                    .sum()
                )
                if "total_stock_cost" in df_feed.columns
                else 0.0
            )
            reorder_alerts = (
                df_feed[df_feed["stock_status"] == "REORDER REQUIRED"]
                if "stock_status" in df_feed.columns
                else pd.DataFrame()
            )

            col1, col2 = st.columns(2)
            col1.metric(
                tr("Total Ending Inventory Value", "إجمالي قيمة المخزون الختامي"),
                f"{total_stock_value:,.2f} EGP",
            )
            col2.metric(
                tr("Ingredients Requiring Reorder", "الأصناف التي تتطلب إعادة طلب"),
                f"{len(reorder_alerts)}",
            )

            if not reorder_alerts.empty and "ingredient_name" in reorder_alerts.columns:
                alert_items = [
                    t(str(x).strip()) if is_arabic else str(x).strip()
                    for x in reorder_alerts["ingredient_name"].dropna().tolist()
                ]
                st.warning(
                    tr(
                        f"⚠️ Reorder alert triggered for: {', '.join(alert_items)}",
                        f"⚠️ تنبيه إعادة الطلب للأصناف التالية: {'، '.join(alert_items)}",
                    )
                )

            disp_feed = df_feed.copy()
            if "ingredient_name" in disp_feed.columns:
                disp_feed["ingredient_label"] = disp_feed["ingredient_name"].apply(
                    lambda v: (
                        f"{str(v).strip()} ({t(str(v).strip())})"
                        if (is_arabic and t(str(v).strip()) != str(v).strip())
                        else str(v).strip()
                    )
                )
            else:
                disp_feed["ingredient_label"] = ""

            if not disp_feed.empty and "total_stock_cost" in disp_feed.columns:
                fig_feed = px.bar(
                    disp_feed,
                    x="ingredient_label",
                    y="total_stock_cost",
                    text_auto=True,
                    title=tr(
                        "Ending Feed Stock Value by Ingredient (EGP)",
                        "قيمة المخزون الختامي للأعلاف حسب المكون (ج.م.)",
                    ),
                    labels={
                        "ingredient_label": tr("Ingredient", "المكون العلفي"),
                        "total_stock_cost": tr(
                            "Stock Value (EGP)", "قيمة المخزون (ج.م.)"
                        ),
                    },
                )
                st.plotly_chart(fig_feed, width="stretch")

            st.markdown("---")
            tbl_feed = disp_feed.drop(columns=["ingredient_label"], errors="ignore")
            if is_arabic:
                if "stock_status" in tbl_feed.columns:
                    tbl_feed["stock_status"] = (
                        tbl_feed["stock_status"]
                        .map(
                            {
                                "REORDER REQUIRED": "مطلوب إعادة طلب",
                                "OK": "متوفر / سليم",
                            }
                        )
                        .fillna(tbl_feed["stock_status"])
                    )
                tbl_feed = tbl_feed.rename(
                    columns={
                        "ingredient_name": "المكون العلفي",
                        "total_received_kg": "إجمالي الوارد (كجم)",
                        "current_stock_kg": "الرصيد الحالي (كجم)",
                        "reorder_level_kg": "حد إعادة الطلب (كجم)",
                        "cost_per_kg": "تكلفة الكجم (ج.م.)",
                        "total_stock_cost": "إجمالي قيمة المخزون (ج.م.)",
                        "stock_status": "حالة المخزون",
                    }
                )
            st.dataframe(tbl_feed, width="stretch", hide_index=True)

            st.download_button(
                label=tr("Download Feed Audit CSV", "تحميل تقرير مراجعة الأعلاف (CSV)"),
                data=format_csv_bom(df_feed),
                file_name="feed_inventory_audit.csv",
                mime="text/csv",
                key="p14_dl_feed_csv",
            )
        else:
            st.warning(
                tr(
                    "No records found in feed audit view.",
                    "لا توجد سجلات في تقرير مراجعة الأعلاف.",
                )
            )
    except Exception as e:
        st.error(f"Error loading feed inventory audit: {e}")

# ===================================================
# TAB 4: Live Herd Reports (Excel & PDF)
# ===================================================
with tab4:
    st.info(
        tr(
            "📌 Scope Note for Sub-Tab 2 (Zero & Empty Purchase Price Audit): The 107 flagged head (34 empty + 73 zero purchase price) represent only the zero/empty-purchase subset (typically farm-born lambs) out of the full 275-head herd—not a missing-record discrepancy against total herd counts.",
            "📌 ملاحظة نطاق التبويب الفرعي ٢ (تدقيق أسعار الشراء الفارغة أو الصفرية): الـ ١٠٧ رؤوس المعروضة (٣٤ فارغ + ٧٣ بسعر شراء صفري) تمثل فقط المجموعة الفرعية ذات سعر الشراء الصفري أو الفارغ (غالباً المواليد داخل المزرعة) من إجمالي القطيع البالغ ٢٧٥ رأساً، وليست نقصاً في بيانات إجمالي القطيع.",
        )
    )
    try:
        render_live_reports_center(is_arabic=is_arabic)
    except Exception as e:
        st.error(f"Error loading live herd reports center: {e}")

# ===================================================
# 📌 Footer & Print Tip
# ===================================================
st.markdown("---")
st.info(
    tr(
        "💡 Tip: Use 'Ctrl + P' to print or export these executive reports for your board records.",
        "💡 نصيحة: استخدم 'Ctrl + P' لطباعة أو تصدير هذه التقارير التنفيذية لسجلات المجلس.",
    )
)
st.caption(
    tr(
        "System Status: 🟢 Cloud Connected | Supabase Live",
        "حالة النظام: 🟢 متصل بالسحابة | قاعدة بيانات سوبابيس نشطة",
    )
)
