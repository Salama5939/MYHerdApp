import os
import sys
from datetime import date

import pandas as pd
import streamlit as st

# ===================================================
# 🖥️ PAGE CONFIGURATION & LAYOUT
# ===================================================
st.set_page_config(
    page_title="Active Herd Registry",
    page_icon="🐏",
    layout="wide",
)

# ===================================================
# 📂 Path Management
# ===================================================
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

import database as db
from translations import TRANSLATIONS, apply_rtl_styling, init_language_state, t

# ===================================================
# 🔒 SECURITY ACCESS LOCK & LANGUAGE STATE INITIALIZATION
# ===================================================
if not st.session_state.get("authenticated", False):
    st.warning("🔒 Access Denied. Please log in on the main Home Page first.")
    st.stop()

init_language_state()
apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"
ar_dict = TRANSLATIONS.get("العربية (Arabic)", {})


def normalize_category(val) -> str:
    text = str(val).strip() if pd.notna(val) else ""
    if text == "Ewe":
        return "Ewes"
    if text in (
        "(Small) - (Female))",
        "(Small) - (Female)",
        "Small - Female",
        "Small-Female",
    ):
        return "(Small) (Female)"
    if text in ("(Small) - (Male)", "Small - Male", "Small-Male"):
        return "(Small) (Male)"
    return text


def format_category_display(cat_code: str) -> str:
    if not is_arabic:
        return cat_code
    ar_cat_map = {
        "Fattening": "تسمين",
        "Ewes": "نعاج",
        "Pregnant": "حامل",
        "(Small) (Female)": "صغير - أنثى",
        "(Small) (Male)": "صغير - ذكر",
        "Permanent Sire": "كبش رئيسي",
    }
    ar_label = ar_cat_map.get(cat_code, ar_dict.get(cat_code, cat_code))
    return f"{cat_code} ({ar_label})" if ar_label != cat_code else cat_code


def format_status_display(status_code: str) -> str:
    if not is_arabic:
        return status_code
    ar_status_map = {
        "Active/Healthy": "نشط / سليم",
        "Sold": "مباع",
        "Slaughtered": "مذبوح",
        "Died": "نافق",
        "Zakate": "زكاة",
        "LostTag#": "رقم الأذن مفقود",
        "Donate": "تبرع",
        "Sick": "مريض",
        "Vet": "تحت العلاج",
    }
    ar_label = ar_status_map.get(status_code, ar_dict.get(status_code, status_code))
    return f"{status_code} ({ar_label})" if ar_label != status_code else status_code


def localize_cell_category(cat_code: str) -> str:
    if not is_arabic:
        return cat_code
    ar_cat_map = {
        "Fattening": "تسمين",
        "Ewes": "نعاج",
        "Pregnant": "حامل",
        "(Small) (Female)": "صغير - أنثى",
        "(Small) (Male)": "صغير - ذكر",
        "Permanent Sire": "كبش رئيسي",
    }
    return ar_cat_map.get(cat_code, ar_dict.get(cat_code, cat_code))


def localize_cell_status(status_code: str) -> str:
    if not is_arabic:
        return status_code
    ar_status_map = {
        "Active/Healthy": "نشط / سليم",
        "Sold": "مباع",
        "Slaughtered": "مذبوح",
        "Died": "نافق",
        "Zakate": "زكاة",
        "LostTag#": "رقم الأذن مفقود",
        "Donate": "تبرع",
        "Sick": "مريض",
        "Vet": "تحت العلاج",
    }
    return ar_status_map.get(status_code, ar_dict.get(status_code, status_code))


# ===================================================
# 🧭 HEADER & REFRESH CONTROLS
# ===================================================
st.title(t("nav_2"))

col_h1, col_h2, col_h3 = st.columns([2, 4, 2])
with col_h1:
    db.draw_home_button()
with col_h3:
    refresh_text = "🔄 Refresh Registry" if not is_arabic else "🔄 تحديث السجل"
    if st.button(refresh_text, width="stretch"):
        st.session_state.pop("df_herd_cached", None)
        try:
            db.get_table_data.clear()
        except Exception:
            pass
        st.rerun()

st.markdown("---")

# ===================================================
# 🌾 LIVE DATA EXTRACTION
# ===================================================
if "df_herd_cached" in st.session_state and st.session_state.df_herd_cached is not None:
    df_herd = st.session_state.df_herd_cached
else:
    try:
        df_herd = db.get_table_data("herd")
        st.session_state.df_herd_cached = df_herd
    except Exception as e:
        st.error(
            f"Supabase Connection Error: {e}"
            if not is_arabic
            else f"خطأ في الاتصال بقاعدة البيانات: {e}"
        )
        df_herd = pd.DataFrame(
            columns=[
                "tag_no",
                "category",
                "status",
                "birth_date",
                "registration_date",
                "purchase_price",
                "comments",
            ]
        )

if df_herd is not None and not df_herd.empty and "category" in df_herd.columns:
    df_herd = df_herd.copy()
    df_herd["category"] = df_herd["category"].apply(normalize_category)

# ===================================================
# 🗂️ INTERACTIVE TABS: ADD ANIMAL & STATUS OFF-TAKE
# ===================================================
tab1_label = "Add Single New Entry" if not is_arabic else "إضافة سجل حيوان جديد"
tab2_label = (
    "Execute Status Off-Take Action"
    if not is_arabic
    else "تنفيذ إجراء استبعاد أو تغيير الحالة"
)
tab1, tab2 = st.tabs([tab1_label, tab2_label])

category_options = [
    "Fattening",
    "Ewes",
    "Pregnant",
    "(Small) (Female)",
    "(Small) (Male)",
    "Permanent Sire",
]

status_options = [
    "Active/Healthy",
    "Sold",
    "Slaughtered",
    "Died",
    "Zakate",
    "LostTag#",
    "Donate",
]

with tab1:
    with st.form("add_animal_form", clear_on_submit=True):
        st.subheader(
            "Register New Animal Parameters"
            if not is_arabic
            else "تسجيل بيانات حيوان جديد"
        )
        col1, col2 = st.columns(2)

        with col1:
            tag_no = st.text_input(
                "RFID Ear Tag Code (Unique ID):"
                if not is_arabic
                else "كود رقم الأذن الإلكتروني (RFID):"
            ).strip()

            category = st.selectbox(
                (
                    "Herd Category Classification:"
                    if not is_arabic
                    else "تصنيف فئة القطيع:"
                ),
                options=category_options,
                format_func=format_category_display,
            )

            status = st.selectbox(
                (
                    "Current Operational Status Level:"
                    if not is_arabic
                    else "مستوى الحالة التشغيلية الحالية:"
                ),
                options=status_options,
                format_func=format_status_display,
            )

        with col2:
            birth_date = st.date_input(
                (
                    "Approximate Birth Date (Calendar):"
                    if not is_arabic
                    else "تاريخ الميلاد التقريبي:"
                ),
                value=date.today(),
            )
            reg_date = st.date_input(
                (
                    "Ledger Entry Registry Date:"
                    if not is_arabic
                    else "تاريخ تسجيل القيد:"
                ),
                value=date.today(),
            )
            price = st.number_input(
                (
                    "Purchase Price Value Amount ($):"
                    if not is_arabic
                    else "قيمة سعر الشراء ($):"
                ),
                min_value=0.0,
                step=50.0,
                value=0.0,
            )

        comments = st.text_area(
            "Structural Descriptive Comments / Observations:"
            if not is_arabic
            else "تعليقات وصفية أو ملاحظات هيكلية:"
        )
        submit_btn = st.form_submit_button(
            "Commit New Record to Ledger"
            if not is_arabic
            else "حفظ السجل الجديد في الدفتريات"
        )

        if submit_btn:
            existing_tags = (
                set(df_herd["tag_no"].astype(str).str.strip().tolist())
                if df_herd is not None
                and not df_herd.empty
                and "tag_no" in df_herd.columns
                else set()
            )
            if not tag_no:
                st.error(
                    "Validation Error: RFID Ear Tag Code cannot be empty."
                    if not is_arabic
                    else "خطأ في التحقق: لا يمكن ترك كود الأذن فارغاً."
                )
            elif tag_no in existing_tags:
                st.error(
                    f"Duplicate Row Exception: Tag '{tag_no}' already exists in data records."
                    if not is_arabic
                    else f"استثناء تكرار الصف: الكود '{tag_no}' موجود مسبقاً في سجلات القاعدة."
                )
            else:
                try:
                    db.add_animal(
                        tag_no,
                        category,
                        status,
                        str(birth_date),
                        str(reg_date),
                        price,
                        comments,
                    )
                    st.success(
                        f"Animal {tag_no} has been registered successfully."
                        if not is_arabic
                        else f"تم تسجيل الحيوان برقم {tag_no} بنجاح."
                    )
                    st.session_state.pop("df_herd_cached", None)
                    try:
                        db.get_table_data.clear()
                    except Exception:
                        pass
                    st.rerun()
                except Exception as e:
                    st.error(
                        f"Database Error: Could not add animal. Details: {e}"
                        if not is_arabic
                        else f"خطأ في قاعدة البيانات: تعذر إضافة الحيوان. التفاصيل: {e}"
                    )

with tab2:
    st.subheader(
        "Process Off-Take / Change Operational Status"
        if not is_arabic
        else "معالجة الاستبعاد أو تغيير الحالة التشغيلية"
    )
    if df_herd is None or df_herd.empty:
        st.warning(
            "No records found in database to modify."
            if not is_arabic
            else "لم يتم العثور على سجلات في قاعدة البيانات للتعديل."
        )
    else:
        active_list = (
            df_herd[df_herd["status"] == "Active/Healthy"]["tag_no"]
            .astype(str)
            .tolist()
        )

        if not active_list:
            st.info(
                "No active animals are currently present in your herd ledger registry."
                if not is_arabic
                else "لا توجد حيوانات نشطة حالياً في سجل دفتر القطيع الخاص بك."
            )
        else:
            with st.form("status_offtake_form"):
                target_tag = st.selectbox(
                    (
                        "Select Target Ear Tag Code:"
                        if not is_arabic
                        else "اختر كود الأذن المستهدف:"
                    ),
                    options=active_list,
                )

                exit_actions = [
                    "Sold",
                    "Slaughtered",
                    "Died",
                    "Zakate",
                    "LostTag#",
                    "Donate",
                ]
                target_action = st.selectbox(
                    (
                        "Select Exit Action Description:"
                        if not is_arabic
                        else "اختر وصف إجراء الخروج/الاستبعاد:"
                    ),
                    options=exit_actions,
                    format_func=format_status_display,
                )
                sale_price = st.number_input(
                    (
                        "Observed Sale Price Value ($) - If applicable:"
                        if not is_arabic
                        else "قيمة سعر البيع المرصودة ($) - إن وجدت:"
                    ),
                    min_value=0.0,
                    step=100.0,
                    value=0.0,
                )
                transaction_date = st.date_input(
                    (
                        "Off-Take Execution Date:"
                        if not is_arabic
                        else "تاريخ تنفيذ الاستبعاد:"
                    ),
                    value=date.today(),
                )

                submit_action = st.form_submit_button(
                    "Execute Change Status Command"
                    if not is_arabic
                    else "تنفيذ أمر تغيير الحالة"
                )

                if submit_action:
                    effective_price = (
                        float(sale_price)
                        if target_action == "Sold" and float(sale_price) > 0
                        else None
                    )
                    try:
                        db.sell_or_slaughter_animal(
                            target_tag,
                            target_action,
                            effective_price,
                            transaction_date.isoformat(),
                        )
                        st.success(
                            f"Animal {target_tag} has been updated to '{target_action}' status successfully."
                            if not is_arabic
                            else f"تم تحديث الحيوان {target_tag} إلى حالة '{format_status_display(target_action)}' بنجاح."
                        )
                        st.session_state.pop("df_herd_cached", None)
                        try:
                            db.get_table_data.clear()
                        except Exception:
                            pass
                        st.rerun()
                    except Exception as e:
                        st.error(
                            f"Database Error: Could not update animal. Details: {e}"
                            if not is_arabic
                            else f"خطأ في قاعدة البيانات: تعذر تحديث الحيوان. التفاصيل: {e}"
                        )

# ===================================================
# 📋 REGISTRY TABLE WITH DROPDOWN FILTERS & CSV EXPORT
# ===================================================
st.markdown("---")
st.subheader(
    "Active Operations Tracking Matrix Grid"
    if not is_arabic
    else "مصفوفة تتبع العمليات النشطة"
)

if df_herd is not None and not df_herd.empty:
    f_col1, f_col2 = st.columns(2)

    status_filter_opts = ["All Statuses"] + sorted(
        df_herd["status"].dropna().astype(str).unique().tolist()
    )
    cat_filter_opts = ["All Categories"] + sorted(
        df_herd["category"].dropna().astype(str).unique().tolist()
    )

    with f_col1:
        selected_status_filter = st.selectbox(
            "Filter by Status:" if not is_arabic else "تصفية حسب الحالة:",
            options=status_filter_opts,
            format_func=lambda x: (
                ("كل الحالات" if x == "All Statuses" else format_status_display(x))
                if is_arabic
                else x
            ),
        )

    with f_col2:
        selected_cat_filter = st.selectbox(
            "Filter by Category:" if not is_arabic else "تصفية حسب الفئة:",
            options=cat_filter_opts,
            format_func=lambda x: (
                ("كل الفئات" if x == "All Categories" else format_category_display(x))
                if is_arabic
                else x
            ),
        )

    filtered_df = df_herd.copy()
    if selected_status_filter != "All Statuses":
        filtered_df = filtered_df[
            filtered_df["status"].astype(str) == selected_status_filter
        ]
    if selected_cat_filter != "All Categories":
        filtered_df = filtered_df[
            filtered_df["category"].astype(str) == selected_cat_filter
        ]

    # Live Total Count Summary for Current Selection
    selected_count = int(len(filtered_df))
    total_count = int(len(df_herd))
    active_in_selection = int(
        (filtered_df["status"].astype(str) == "Active/Healthy").sum()
    )

    m1, m2, m3 = st.columns(3)
    m1.metric(
        "Selected Records Count" if not is_arabic else "عدد السجلات المحددة",
        f"{selected_count} / {total_count}",
    )
    m2.metric(
        "Active/Healthy in Selection" if not is_arabic else "نشط / سليم ضمن المحدد",
        active_in_selection,
    )
    m3.metric(
        "Total Herd Ledger Records" if not is_arabic else "إجمالي سجلات القطيع",
        total_count,
    )

    display_df = filtered_df.copy()
    if is_arabic:
        if "category" in display_df.columns:
            display_df["category"] = (
                display_df["category"].astype(str).apply(localize_cell_category)
            )
        if "status" in display_df.columns:
            display_df["status"] = (
                display_df["status"].astype(str).apply(localize_cell_status)
            )

    st.dataframe(display_df, width="stretch", hide_index=True)

    csv_export = filtered_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label=(
            "📥 Export Filtered Herd Registry (CSV)"
            if not is_arabic
            else "📥 تصدير سجل القطيع المصفى (CSV)"
        ),
        data=csv_export,
        file_name=f"herd_registry_{date.today().isoformat()}.csv",
        mime="text/csv",
    )
else:
    st.info(
        "📂 No active records found in the herd database table."
        if not is_arabic
        else "📂 لم يتم العثور على سجلات نشطة في جدول قاعدة بيانات القطيع."
    )
