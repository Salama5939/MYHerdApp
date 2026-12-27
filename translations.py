import json
import streamlit as st

TRANSLATIONS = {
    "English": {
        "lang_label": "Select Language",
        # Dashboard UI
        "farm_control_center": "Jalila's Farm Control Center",
        "control_room": "myHerdApp Control Room",
        "management_apps_header": "Herd Management Applications",
        "performance_reports_header": "Herd Performance Reports",
        # Categories & Recipe Types
        "Category": "Category",
        "Female": "Female",
        "Ewes": "Ewes",
        "Pregnant": "Pregnant",
        "(Small) (Male)": "(Small) (Male)",
        "(Small) (Female)": "(Small) (Female)",
        "Permanent Sire": "Permanent Sire",
        "Fattening": "Fattening",
        "General Herd": "General Herd",
        # Weight Tiers
        "ALL": "ALL",
        "< 30 kg": "< 30 kg",
        "30-45 kg": "30-45 kg",
        "> 45 kg": "> 45 kg",
        # Statuses
        "Status": "Status",
        "Active/Healthy": "Active/Healthy",
        "Sick": "Sick",
        "Vet": "Vet",
        "Slaughtered": "Slaughtered",
        "Died": "Died",
        "Zakate": "Zakate",
        "Donate": "Donate",
        # Feed Ingredients & Groups
        "Ingredients": "Ingredients",
        "Ingredents": "Ingredients",
        "Rough Food": "Rough Food",
        "Dry Food": "Dry Food",
        "Soya Bean": "Soya Bean",
        "Soybean": "Soybean",
        "Wheat": "Wheat",
        "Corn": "Corn",
        "Radda": "Radda",
        "Barley": "Barley",
        "Hay Bean": "Hay Bean",
        "Barseem Hegazy": "Barseem Hegazy",
        "Barseem Heghaz": "Barseem Heghaz",
        "Additions": "Additions",
        # Allocation Modes
        "NONE": "NONE",
        "PCT_OF_ROUGH": "PCT_OF_ROUGH",
        "KG_PER_HEAD": "KG_PER_HEAD",
        # Navigation Sidebar English Labels
        "nav_dashboard": "Dashboard",
        "nav_1": "1. Strategic Metrics",
        "nav_2": "2. Active Herd Registry",
        "nav_3": "3. Birth Records",
        "nav_4": "4. Growth Logs",
        "nav_5": "5. Feed Inventory",
        "nav_6": "6. Data Corrections",
        "nav_7": "7. Performance Reports",
        "nav_8": "8. Achievements",
        "nav_8a": "8a. Female Lifecycle & Breeding",
        "nav_8b": "8b. Male Lifecycle & Breeding",
        "nav_9": "9. Data Audit",
        "nav_10": "10. Breeding Prediction",
        "nav_11": "11. Breeding Readiness",
        "nav_12": "12. Off-Take History",
        "nav_13": "13. Feed Audit Report",
        "nav_14": "14. Executive Reports Hub",
        "nav_15": "15. Cutting & Butcher Management",
        "sidebar_user": "User",
        "sidebar_signout": "🔒 Secure Sign-Out",
        # Strategic Metrics Page Labels
        "current_inventory_status": "Current Inventory Status (Living Herd)",
        "total_living": "Total Living",
        "newborns_label": "Newborns (0-2m)",
        "structural_breakdowns": "📊 Structural Population Breakdowns",
        "herd_structure_title": "Herd Structure (Excluding Newborns & Off-Take)",
        "allocation_ratio_title": "Allocation Ratio (Excluding Newborns & Off-Take)",
        "no_active_herd": "📂 No active herd logs found.",
        # Feed Audit Report Labels
        "feed_audit_title": "📊 Biological Feed Variance & Audit Report",
        "feed_audit_desc": "Comprehensive nutritional audit cross-checking your precise ingredient mix recipes against actual ledger expenses.",
        "audit_params": "📋 Audit Parameters",
        "start_date": "Start Date",
        "end_date": "End Date",
        "active_period": "Active Period",
        "days": "days",
        "nutritional_mixes": "Nutritional Mix Profiles",
        "fattening_mix": "Fattening Mix",
        "general_mix": "General Herd Mix",
        "fat_intake_pct": "Fattening Daily Intake (% Body Weight)",
        "gen_intake_rate": "General Herd Daily Intake (kg/head/day)",
        "run_audit": "Run Comprehensive Feed Audit",
        "summary_title": "Head Count & Total Consumption Summary",
        "fattening_head_count": "Fattening Head Count",
        "general_herd_head_count": "General Herd Head Count",
        "fat_total_feed": "Fattening Total Feed (Bio)",
        "gen_total_feed": "General Herd Total Feed (Bio)",
        "head": "head",
        "avg_intake_cost": "Average Fed Amount & Cost / Head / Day",
        "fattening_intake": "Fattening Avg Intake",
        "fattening_cost_head": "Fattening Cost / Head",
        "general_intake": "General Herd Avg Intake",
        "general_cost_head": "General Herd Cost / Head",
        # Page 5: Feed Inventory Controller & Ration Plans
        "p5_caption": "Ration Plans, Ingredient Mixes, Daily Ration Summary & Warehouse Stock Control",
        "p5_refresh_btn": "🔄 Refresh Feed Data",
        "p5_master_ingredients_hdr": "Master Ingredients (feed_ingredients):",
        "p5_per_kg": "/kg",
        "p5_tab_plans": "🧮 Monthly Ration Plans & Items",
        "p5_tab_withdrawals": "📤 Ration Withdrawal Expansion",
        "p5_tab_summary": "📊 Daily Ration Summary View",
        "p5_plan_form_hdr": "Create / Update Monthly Ration Plan",
        "p5_sched_month": "Schedule Month (YYYY-MM):",
        "p5_recipe_type": "Recipe Type:",
        "p5_category": "Category:",
        "p5_weight_tier": "Weight Tier:",
        "p5_rough_kg_head": "Rough Food kg/head/day:",
        "p5_dry_kg_head": "Dry Food kg/head/day:",
        "p5_notes": "Notes:",
        "p5_alloc_subhdr": "Ingredient Allocations (PCT_OF_ROUGH or KG_PER_HEAD)",
        "p5_mode_suffix": "Mode",
        "p5_val_suffix": "(% or kg/head)",
        "p5_save_plan_btn": "💾 Save Ration Plan & Items",
        "p5_pct_err": "Fattening PCT_OF_ROUGH items must sum to 100.00%.",
        "p5_saved_plans_hdr": "Saved Monthly Ration Plans",
        "p5_col_plan_id": "Plan ID",
        "p5_col_month": "Month",
        "p5_col_recipe_type": "Recipe Type",
        "p5_col_category": "Category",
        "p5_col_weight_tier": "Weight Tier",
        "p5_col_rough_kg": "Rough Food (kg/head)",
        "p5_col_dry_kg": "Dry Food (kg/head)",
        "p5_col_notes": "Notes",
        "p5_withdraw_hdr": "Expand Ration Plan into Exact Ingredient Withdrawals",
        "p5_no_plans": "No rows in monthly_ration_plans yet.",
        "p5_select_plan": "Select Ration Plan:",
        "p5_head_count": "Head Count:",
        "p5_days_covered": "Days Covered:",
        "p5_withdrawal_date": "Withdrawal Date:",
        "p5_col_ing_id": "Ingredient ID",
        "p5_col_ingredient": "Ingredient",
        "p5_col_group": "Feeding Group",
        "p5_col_mode": "Allocation Mode",
        "p5_col_val": "Allocation Value",
        "p5_col_kg_head_day": "kg / head / day",
        "p5_col_total_withdraw": "Total Withdrawal (kg)",
        "p5_col_cur_stock": "Current Stock (kg)",
        "p5_col_rem_stock": "Remaining Stock (kg)",
        "p5_insufficient_stock": "⚠️ Insufficient stock for one or more ingredients in this plan.",
        "p5_confirm_shortage": "Confirm posting despite insufficient stock",
        "p5_post_withdrawal_btn": "📤 Post Expanded Ingredient Withdrawals",
        "p5_summary_hdr": "Daily Ration Summary (view_daily_ration_summary)",
        "p5_col_total_daily_kg": "Total Daily Ration (kg/head)",
        "p5_col_daily_cost_head": "Daily Cost / Head (EGP)",
        "p5_col_blended_cost_kg": "Blended Cost / kg (EGP)",
        "p5_chart_title": "Total Daily Ration per Head (kg/day) by Category",
        "p5_no_summary": "No rows in view_daily_ration_summary yet.",
        # Page 9: Data Audit Report, In-Place Fixer & Blocker Scanner
        "audit_page_title": "Data Audit & Executive Guardrail",
        "audit_main_header": "🔍 Data Audit Report, In-Place Fixer & Blocker Scanner",
        "audit_caption": "Verify executive figures, fix flagged herd/batch/ledger items in place, clear audit rows, and scan missing fields across tables.",
        "audit_sec_exec": "1. Executive Summary Guardrail",
        "audit_all_cleared_msg": "All audited items are cleared and reflected in Executive Summaries.",
        "audit_banner_all_cleared": "All audited items are cleared and reflected in Executive Summaries.",
        "audit_banner_recheck_prefix": "⚠️ Executive Recheck Alert: {n} audit item(s) require review.",
        "audit_kpi_sales": "Verified Herd Sales (EGP)",
        "audit_kpi_feed": "Verified Feed Cost (EGP)",
        "audit_kpi_profit": "Verified Herd Net Profit (EGP)",
        "audit_kpi_held": "Held Audit Items",
        "audit_kpi_pt_sales": "Pass-Through Sales (EGP)",
        "audit_kpi_pt_profit": "Pass-Through Net Profit (EGP)",
        "audit_kpi_herd_purch": "Verified Herd Purchases (EGP)",
        "audit_no_exec_view": "view_executive_summary_verified not found or empty.",
        "audit_sec_queue_fixer": "2. Audit Clearance Queue & In-Place Correction Workbench",
        "audit_filter_status": "Filter Clearance Status",
        "filter_opt_PENDING_HELD": "PENDING / HELD",
        "filter_opt_CLEARED": "CLEARED",
        "filter_opt_ALL": "ALL",
        "audit_select_item": "Select Audit Item ID to Inspect / Fix",
        "audit_selected_banner": "Selected Item",
        "lbl_cat": "Category",
        "lbl_status": "Status",
        "lbl_bdate": "Birth Date",
        "lbl_pprice": "Purchase Price (EGP)",
        "lbl_sprice": "Sale / Valuation Price (EGP)",
        "lbl_sdate": "Sale / Slaughter Date",
        "lbl_synced": "Ledger Synced",
        "lbl_comments": "Comments",
        "lbl_post_p_tx": "Also post missing purchase entry to financial_transactions (1200 Livestock Biological Assets / 1010 Cash)",
        "lbl_mark_cleared": "Mark audit item as CLEARED",
        "btn_save_herd": "Save Herd Record & Update Clearance",
        "batch_fix_title": "Pass-Through Batch Expense & Clearance Action",
        "lbl_batch_extra": "Extra Expenses Amount (EGP)",
        "lbl_batch_date": "Expense Date",
        "lbl_exp_acct": "Expense Account",
        "lbl_batch_desc": "Transaction Description",
        "lbl_post_batch_tx": "Post balanced expense entry to financial_transactions (Expense Debit / 1010 Cash Credit)",
        "lbl_mark_cleared_b": "Mark batch audit item as CLEARED",
        "btn_save_batch": "Record Batch Expense & Update Clearance",
        "lbl_audit_st": "Audit Status",
        "btn_upd_st": "Update Clearance Status",
        "audit_no_queue_rows": "No audit clearance rows match the selected status filter.",
        "audit_sec_scanner": "3. Database-Wide Missing-Field & Finance Blocker Scanner",
        "audit_no_blockers": "No missing-field or finance blockers detected across scanned tables.",
        "audit_blockers_found": "Detected {n} potential missing-field or finance blocker(s):",
        "btn_queue_blockers": "Queue Detected Blockers as PENDING in data_audit_clearances",
        "audit_blockers_added": "Added {added} new PENDING blocker row(s) to data_audit_clearances.",
        "audit_err_no_db": "Database module is not available.",
        "audit_err_no_write": "No compatible write helper found in database.py.",
        # Page 9 Table Headers & Value Labels
        "col_id": "ID",
        "col_record_type": "Record Type",
        "col_record_key": "Record Key / Tag",
        "col_issue_code": "Issue Code",
        "col_recheck_message": "Recheck Details",
        "col_audit_status": "Audit Status",
        "col_cleared_by": "Cleared By",
        "col_cleared_role": "Role",
        "col_cleared_at": "Cleared At",
        "col_created_at": "Created At",
        "col_updated_at": "Updated At",
        "col_blocker_detail": "Blocker / Missing Field Description",
        "val_rec_herd_tag": "Herd Tag",
        "val_rec_batch": "Pass-Through Batch",
        "val_rec_weight_log": "Weight Log",
        "val_rec_financial_tx": "Financial Transaction",
        "val_rec_feed_ing": "Feed Ingredient",
        "val_rec_inventory": "Feed Inventory",
        "val_st_pending": "PENDING",
        "val_st_held": "HELD",
        "val_st_cleared": "CLEARED",
        "val_iss_pending_sale": "Missing Sale/Slaughter Price or Date",
        "val_iss_ledger_unsynced": "Ledger Sync Unverified",
        "val_iss_batch_review": "Pass-Through Batch Expense Review",
        "val_iss_invalid_inv": "Invalid Inventory Row / Negative Stock",
        "val_iss_missing_cat": "Missing Category",
        "val_iss_missing_status": "Missing Status",
        "val_iss_missing_bdate": "Missing Birth Date",
        "val_iss_missing_tag": "Missing Tag No",
        "val_iss_invalid_wlog": "Incomplete Weight Log",
        "val_iss_neg_feed": "Negative Feed Metric in Weight Log",
        "val_iss_bad_tx": "Incomplete Financial Transaction",
        "val_iss_bad_ing": "Incomplete Feed Ingredient",
    },
    "العربية (Arabic)": {
        "lang_label": "اختر اللغة",
        # Dashboard UI
        "farm_control_center": "نظام الإدارة الشامل لمزرعة جليلة",
        "control_room": "غرفة التحكم التنفيذية",
        "management_apps_header": "التطبيقات التشغيلية الأساسية",
        "performance_reports_header": "التقارير والتحليلات وإدارة التقطيع",
        # Categories & Recipe Types
        "Category": "فئة الحيوان",
        "Female": "نعجة",
        "Ewes": "مرضعة",
        "Pregnant": "نعجة حامل",
        "(Small) (Male)": "حمل - ذكر",
        "(Small) (Female)": "حمل - أنثى",
        "Permanent Sire": "كبش",
        "Fattening": "خروف تسمين",
        "General Herd": "القطيع العام",
        # Weight Tiers
        "ALL": "الكل",
        "< 30 kg": "أقل من 30 كجم",
        "30-45 kg": "30 - 45 كجم",
        "> 45 kg": "أكثر من 45 كجم",
        # Statuses
        "Status": "الحالة الصحية",
        "Active/Healthy": "سليم",
        "Sick": "مريض",
        "Vet": "تحت العلاج",
        "Slaughtered": "تم الذبح",
        "Died": "مات",
        "Zakate": "زكاة",
        "Donate": "تبرع / صدقة",
        # Feed Ingredients & Groups
        "Ingredients": "نوع العلف",
        "Ingredents": "نوع العلف",
        "Rough Food": "علف خشن / مركزات",
        "Dry Food": "علف جاف",
        "Soya Bean": "فول صويا",
        "Soybean": "فول صويا",
        "Wheat": "غلة",
        "Corn": "ذرة",
        "Radda": "ردة",
        "Barley": "شعير",
        "Hay Bean": "تبن فول سودانى",
        "Barseem Hegazy": "برسيم حجازى",
        "Barseem Heghaz": "برسيم حجازى",
        "Additions": "إضافات",
        # Allocation Modes
        "NONE": "بدون",
        "PCT_OF_ROUGH": "نسبة من العلف الخشن (%)",
        "KG_PER_HEAD": "كجم / رأس / يوم",
        # Navigation Sidebar Arabic Labels
        "nav_dashboard": "لوحة التحكم",
        "nav_1": "1. مؤشرات الأداء الاستراتيجية",
        "nav_2": "2. سجل القطيع النشط",
        "nav_3": "3. سجلات الولادة",
        "nav_4": "4. سجلات أداء النمو",
        "nav_5": "5. مخزون العلف",
        "nav_6": "6. تصحيح إدخال البيانات",
        "nav_7": "7. تقارير الأداء",
        "nav_8": "8. الإنجازات",
        "nav_8a": "8أ. دورة حياة الإناث والتناسل",
        "nav_8b": "8ب. دورة حياة الذكور والتناسل",
        "nav_9": "9. تدقيق البيانات",
        "nav_10": "10. تقرير التنبؤ بالتكاثر",
        "nav_11": "11. تقرير جاهزية التكاثر",
        "nav_12": "12. تقرير تاريخ الاستهلاك",
        "nav_13": "13. تقرير مراجعة الأعلاف",
        "nav_14": "14. مركز التقارير التنفيذية",
        "nav_15": "15. إدارة التقطيع والجزارين",
        "sidebar_user": "المستخدم",
        "sidebar_signout": "🔒 تسجيل الخروج الآمن",
        # Strategic Metrics Page Labels (Arabic)
        "current_inventory_status": "حالة المخزون الحالية (القطيع الحي)",
        "total_living": "إجمالي الأحياء",
        "newborns_label": "الولادات (0-2 شهور)",
        "structural_breakdowns": "📊 توزيع التركيبة السكانية للقطيع",
        "herd_structure_title": "تركيبة القطيع (باستثناء المواليد الجدد والمستبعدات)",
        "allocation_ratio_title": "نسب التوزيع (باستثناء المواليد الجدد والمستبعدات)",
        "no_active_herd": "📂 لم يتم العثور على سجلات للقطيع النشط.",
        # Feed Audit Report Labels (Arabic)
        "feed_audit_title": "📊 تقرير مراجعة وتحليل الأعلاف البيولوجية",
        "feed_audit_desc": "مراجعة غذائية شاملة تقارن وصفات الخلطات الدقيقة بمصروفات دفتر الأستاذ الفعلي.",
        "audit_params": "📋 إعدادات المراجعة",
        "start_date": "تاريخ البدء",
        "end_date": "تاريخ الانتهاء",
        "active_period": "فترة المراجعة النشطة",
        "days": "يوم",
        "nutritional_mixes": "ملفات الخلطات الغذائية",
        "fattening_mix": "خلطة التسمين",
        "general_mix": "خلطة القطيع العام",
        "fat_intake_pct": "الاستهلاك اليومي للتسمين (% من وزن الجسم)",
        "gen_intake_rate": "الاستهلاك اليومي للقطيع العام (كجم/رأس/يوم)",
        "run_audit": "تشغيل تقرير مراجعة الأعلاف الشامل",
        "summary_title": "ملخص أعداد الرأس وإجمالي الاستهلاك",
        "fattening_head_count": "أعداد رؤوس التسمين",
        "general_herd_head_count": "أعداد رؤوس القطيع العام",
        "fat_total_feed": "إجمالي أعلاف التسمين (بيولوجي)",
        "gen_total_feed": "إجمالي أعلاف القطيع العام (بيولوجي)",
        "head": "رأس",
        "avg_intake_cost": "متوسط كمية التغذية والتكلفة / رأس / يوم",
        "fattening_intake": "متوسط استهلاك التسمين",
        "fattening_cost_head": "تكلفة التسمين / رأس",
        "general_intake": "متوسط استهلاك القطيع العام",
        "general_cost_head": "تكلفة القطيع العام / رأس",
        # Page 5: Feed Inventory Controller & Ration Plans (Arabic)
        "p5_caption": "خطط التغذية ونسب المكونات وملخص الوجبة اليومية ومراقبة المخزون",
        "p5_refresh_btn": "🔄 تحديث بيانات الأعلاف",
        "p5_master_ingredients_hdr": "المكونات المعتمدة (feed_ingredients):",
        "p5_per_kg": " ج.م/كجم",
        "p5_tab_plans": "🧮 خطط التغذية الشهرية ومكوناتها",
        "p5_tab_withdrawals": "📤 صرف الوجبات وتفصيل الأصناف",
        "p5_tab_summary": "📊 ملخص الوجبة اليومية والتكلفة",
        "p5_plan_form_hdr": "إضافة / تحديث خطة التغذية الشهرية",
        "p5_sched_month": "شهر الجدول (YYYY-MM):",
        "p5_recipe_type": "نوع الوصفة:",
        "p5_category": "الفئة:",
        "p5_weight_tier": "شريحة الوزن:",
        "p5_rough_kg_head": "كمية العلف الخشن (كجم / رأس / يوم):",
        "p5_dry_kg_head": "كمية العلف الجاف (كجم / رأس / يوم):",
        "p5_notes": "ملاحظات:",
        "p5_alloc_subhdr": "توزيع مكونات الخلطة (نسبة من العلف الخشن أو كجم / رأس / يوم)",
        "p5_mode_suffix": "طريقة الحساب",
        "p5_val_suffix": "(نسبة % أو كجم/رأس)",
        "p5_save_plan_btn": "💾 حفظ خطة التغذية ومكوناتها",
        "p5_pct_err": "مجموع نسب العلف الخشن للتسمين يجب أن يساوي 100.00%.",
        "p5_saved_plans_hdr": "خطط التغذية الشهرية المحفوظة",
        "p5_col_plan_id": "رقم الخطة",
        "p5_col_month": "الشهر",
        "p5_col_recipe_type": "نوع الوصفة",
        "p5_col_category": "الفئة",
        "p5_col_weight_tier": "شريحة الوزن",
        "p5_col_rough_kg": "علف خشن (كجم/رأس)",
        "p5_col_dry_kg": "علف جاف (كجم/رأس)",
        "p5_col_notes": "ملاحظات",
        "p5_withdraw_hdr": "تحويل خطة التغذية إلى كميات صرف دقيقة لكل صنف",
        "p5_no_plans": "لا توجد خطط تغذية محفوظة في monthly_ration_plans بعد.",
        "p5_select_plan": "اختر خطة التغذية:",
        "p5_head_count": "عدد الرؤوس:",
        "p5_days_covered": "عدد الأيام:",
        "p5_withdrawal_date": "تاريخ الصرف:",
        "p5_col_ing_id": "كود الصنف",
        "p5_col_ingredient": "الصنف",
        "p5_col_group": "المجموعة الغذائية",
        "p5_col_mode": "طريقة الحساب",
        "p5_col_val": "القيمة المدخلة",
        "p5_col_kg_head_day": "كجم / رأس / يوم",
        "p5_col_total_withdraw": "إجمالي المنصرف (كجم)",
        "p5_col_cur_stock": "الرصيد الحالي (كجم)",
        "p5_col_rem_stock": "المتبقي بعد الصرف (كجم)",
        "p5_insufficient_stock": "⚠️ الرصيد الحالي غير كافٍ لواحد أو أكثر من الأصناف في هذه الخطة.",
        "p5_confirm_shortage": "أؤكد تسجيل الصرف رغم عدم كفاية الرصيد المتاح",
        "p5_post_withdrawal_btn": "📤 تأكيد صرف الأصناف المحسوبة",
        "p5_summary_hdr": "ملخص الوجبة اليومية والتكلفة (view_daily_ration_summary)",
        "p5_col_total_daily_kg": "إجمالي الوجبة اليومية (كجم/رأس)",
        "p5_col_daily_cost_head": "تكلفة الرأس اليومية (ج.م)",
        "p5_col_blended_cost_kg": "متوسط تكلفة الكيلو (ج.م)",
        "p5_chart_title": "إجمالي الوجبة اليومية للرأس (كجم/يوم) حسب الفئة",
        "p5_no_summary": "لا توجد بيانات في view_daily_ration_summary بعد.",
        # Page 9: Data Audit Report, In-Place Fixer & Blocker Scanner (Arabic)
        "audit_page_title": "التدقيق البياني وضبط التقارير التنفيذية",
        "audit_main_header": "🔍 تقرير تدقيق البيانات والمعالجة المباشرة وفحص النواقص",
        "audit_caption": "التحقق من الأرقام التنفيذية، وتعديل سجلات القطيع والدفعات والقيود مباشرة، واعتماد بنود التدقيق، وفحص الحقول الناقصة.",
        "audit_sec_exec": "1. ملخص المؤشرات التنفيذية المراجعة",
        "audit_all_cleared_msg": "تم اعتماد جميع بنود التدقيق وانعكاسها في التقارير التنفيذية.",
        "audit_banner_all_cleared": "تم اعتماد جميع بنود التدقيق وانعكاسها في التقارير التنفيذية.",
        "audit_banner_recheck_prefix": "⚠️ تنبيه مراجعة تنفيذية: يوجد {n} بند تدقيق قيد المراجعة.",
        "audit_kpi_sales": "مبيعات القطيع المعتمدة (ج.م)",
        "audit_kpi_feed": "تكلفة الأعلاف المعتمدة (ج.م)",
        "audit_kpi_profit": "صافي ربح القطيع المعتمد (ج.م)",
        "audit_kpi_held": "بنود التدقيق المعلقة",
        "audit_kpi_pt_sales": "مبيعات الدفعات المباشرة (ج.م)",
        "audit_kpi_pt_profit": "صافي ربح الدفعات المباشرة (ج.م)",
        "audit_kpi_herd_purch": "مشتريات القطيع المعتمدة (ج.م)",
        "audit_no_exec_view": "العرض view_executive_summary_verified غير متاح أو فارغ.",
        "audit_sec_queue_fixer": "2. قائمة اعتماد التدقيق ومعالجة السجلات مباشرة",
        "audit_filter_status": "تصفية حالة الاعتماد",
        "filter_opt_PENDING_HELD": "قيد الانتظار / معلق",
        "filter_opt_CLEARED": "معتمد (CLEARED)",
        "filter_opt_ALL": "الكل",
        "audit_select_item": "اختر رقم بند التدقيق للفحص أو التعديل",
        "audit_selected_banner": "البند المحدد",
        "lbl_cat": "الفئة",
        "lbl_status": "الحالة",
        "lbl_bdate": "تاريخ الميلاد",
        "lbl_pprice": "سعر الشراء (ج.م)",
        "lbl_sprice": "سعر البيع / التقييم (ج.م)",
        "lbl_sdate": "تاريخ البيع / الذبح",
        "lbl_synced": "تمت المطابقة مع دفتر الأستاذ",
        "lbl_comments": "ملاحظات",
        "lbl_post_p_tx": "ترحيل قيد الشراء إلى financial_transactions (1200 أصول بيولوجية / 1010 نقدية)",
        "lbl_mark_cleared": "اعتماد بند التدقيق كـ CLEARED",
        "btn_save_herd": "حفظ سجل الحيوان وتحديث الاعتماد",
        "batch_fix_title": "تسجيل مصاريف الدفعة المباشرة واعتماد البند",
        "lbl_batch_extra": "قيمة المصاريف الإضافية (ج.م)",
        "lbl_batch_date": "تاريخ المصروف",
        "lbl_exp_acct": "حساب المصروف",
        "lbl_batch_desc": "بيان القيد",
        "lbl_post_batch_tx": "ترحيل قيد المصروف المتوازن إلى financial_transactions (مدين مصروف / دائن 1010 نقدية)",
        "lbl_mark_cleared_b": "اعتماد بند دفعة التدقيق كـ CLEARED",
        "btn_save_batch": "حفظ مصروف الدفعة وتحديث الاعتماد",
        "lbl_audit_st": "حالة التدقيق",
        "btn_upd_st": "تحديث حالة الاعتماد",
        "audit_no_queue_rows": "لا توجد بنود تدقيق مطابقة لحالة التصفية المحددة.",
        "audit_sec_scanner": "3. فاحص الحقول الناقصة وموانع البيانات عبر قاعدة البيانات",
        "audit_no_blockers": "لم يتم رصد أي حقول ناقصة أو موانع مالية في الجداول المفحوصة.",
        "audit_blockers_found": "تم رصد {n} ملاحظة تتعلق بحقول ناقصة أو موانع مالية:",
        "btn_queue_blockers": "إضافة الملاحظات المكتشفة بحالة PENDING إلى data_audit_clearances",
        "audit_blockers_added": "تمت إضافة {added} بند جديد بحالة PENDING إلى data_audit_clearances.",
        "audit_err_no_db": "وحدة قاعدة البيانات غير متاحة.",
        "audit_err_no_write": "لم يتم العثور على دالة كتابة متوافقة في ملف database.py.",
        # Page 9 Table Headers & Value Labels (Arabic)
        "col_id": "الرقم",
        "col_record_type": "نوع السجل",
        "col_record_key": "معرف السجل / الرقم",
        "col_issue_code": "رمز الملاحظة",
        "col_recheck_message": "تفاصيل المراجعة",
        "col_audit_status": "حالة التدقيق",
        "col_cleared_by": "تم الاعتماد بواسطة",
        "col_cleared_role": "الدور",
        "col_cleared_at": "تاريخ الاعتماد",
        "col_created_at": "تاريخ الإنشاء",
        "col_updated_at": "آخر تحديث",
        "col_blocker_detail": "وصف النقص / المانع",
        "val_rec_herd_tag": "حيوان بالقطيع",
        "val_rec_batch": "دفعة مباشرة",
        "val_rec_weight_log": "سجل وزن",
        "val_rec_financial_tx": "قيد مالي",
        "val_rec_feed_ing": "مكون علف",
        "val_rec_inventory": "مخزون العلف",
        "val_st_pending": "قيد الانتظار",
        "val_st_held": "معلق",
        "val_st_cleared": "معتمد",
        "val_iss_pending_sale": "نقص سعر/تاريخ البيع أو الذبح",
        "val_iss_ledger_unsynced": "غير مطابق مع دفتر الأستاذ",
        "val_iss_batch_review": "مراجعة مصاريف الدفعة المباشرة",
        "val_iss_invalid_inv": "بيانات مخزون غير صالحة أو كمية سالبة",
        "val_iss_missing_cat": "نقص الفئة",
        "val_iss_missing_status": "نقص الحالة",
        "val_iss_missing_bdate": "نقص تاريخ الميلاد",
        "val_iss_missing_tag": "نقص رقم الحيوان",
        "val_iss_invalid_wlog": "سجل وزن غير مكتمل",
        "val_iss_neg_feed": "قيمة علف سالبة في سجل الوزن",
        "val_iss_bad_tx": "قيد مالي غير مكتمل",
        "val_iss_bad_ing": "بيانات مكون علف غير مكتملة",
        "blk_inv_detail": "صنف المخزون '{item}' يفتقد الاسم أو يحتوي على كمية سالبة ({qty}).",
        "blk_tag_unsynced_detail": "الحيوان رقم #{tag} قيمة شراؤه {price:,.2f} ج.م ولم تتم مطابقته مع دفتر الأستاذ (ledger_synced = false).",
        "blk_tag_pending_sale_detail": "الحيوان رقم #{tag} بحالة ({status}) ويفتقد سعر البيع/الذبح أو التاريخ.",
        "blk_tag_missing_cat": "الحيوان رقم #{tag} يفتقد الفئة.",
        "blk_tag_missing_status": "الحيوان رقم #{tag} يفتقد الحالة.",
        "blk_tag_missing_bdate": "الحيوان رقم #{tag} يفتقد تاريخ الميلاد.",
    },
}

_KEY_ALIASES = {
    "Ewe": "Ewes",
    "Barseem Hegazy": "Barseem Heghaz",
    "Soya Bean": "Soybean",
    "Ingredients": "Ingredents",
}

SIDEBAR_AR_LABELS = {
    "dashboard": "لوحة التحكم",
    "strategic": "1. مؤشرات الأداء الاستراتيجية",
    "active herd": "2. سجل القطيع النشط",
    "birth": "3. سجلات الولادة",
    "growth": "4. سجلات أداء النمو",
    "feed inventory controller 2": "5ب. مراقبة مخزون العلف 2",
    "feed inventory": "5. مخزون العلف",
    "data entry corrections": "6. تصحيح إدخال البيانات",
    "performance report": "7. تقارير الأداء",
    "achievements": "8. الإنجازات",
    "female lifecycle": "8أ. دورة حياة الإناث والتناسل",
    "male lifecycle": "8ب. دورة حياة الذكور والتناسل",
    "data audit": "9. تدقيق البيانات",
    "breeding prediction": "10. تقرير التنبؤ بالتكاثر",
    "breeding readiness": "11. تقرير جاهزية التكاثر",
    "off take": "12. تقرير تاريخ الاستهلاك",
    "feed audit": "13. تقرير مراجعة الأعلاف",
    "executive reports": "14. مركز التقارير التنفيذية",
    "cutting management": "15. إدارة التقطيع والجزارين",
}


def init_language_state():
    """Initializes the language state in Streamlit session storage."""
    if "language" not in st.session_state:
        st.session_state.language = "English"


def t(text_key):
    """Returns the translated string based on the current active language state."""
    lang = st.session_state.get("language", "English")
    lang_map = TRANSLATIONS.get(lang, {})
    if text_key in lang_map:
        return lang_map[text_key]
    alias_key = _KEY_ALIASES.get(str(text_key).strip())
    if alias_key and alias_key in lang_map:
        return lang_map[alias_key]
    return text_key


def apply_rtl_styling():
    """Applies RTL or LTR layout consistently on every rerun and page navigation."""
    current_lang = st.session_state.get("language", "English")

    if current_lang == "العربية (Arabic)":
        st.markdown(
            """
            <style>
                html, body, .stApp, [data-testid="stAppViewContainer"] {
                    direction: rtl !important;
                    text-align: right !important;
                }

                section[data-testid="stSidebar"] {
                    direction: rtl !important;
                    text-align: right !important;
                    border-left: none !important;
                    border-right: none !important;
                    box-shadow: none !important;
                }

                section[data-testid="stSidebar"][aria-expanded="false"] > div,
                section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stSidebarContent"],
                section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stSidebarNav"] {
                    display: none !important;
                    visibility: hidden !important;
                    overflow: hidden !important;
                }

                [data-testid="stSidebarResizeHandle"],
                [data-testid="stDecoration"] {
                    display: none !important;
                }

                [data-testid="stSidebarNav"] ul,
                [data-testid="stSidebarNav"] li,
                [data-testid="stSidebarNav"] a {
                    direction: rtl !important;
                    text-align: right !important;
                    justify-content: flex-start !important;
                }

                h1, h2, h3, h4, h5, h6, p, span, label, .stMarkdown, .stText {
                    text-align: right !important;
                    direction: rtl;
                }

                [data-testid="stMetricValue"], [data-testid="stMetricLabel"] {
                    direction: rtl;
                    text-align: right;
                }

                .stSelectbox label, .stTextInput label, .stDateInput label,
                .stNumberInput label, .stSlider label, .stTabs [data-baseweb="tab"] {
                    direction: rtl;
                    text-align: right;
                }
            </style>
            """,
            unsafe_allow_html=True,
        )
        translate_sidebar_nav()
    else:
        st.markdown(
            """
            <style>
                html, body, .stApp, [data-testid="stAppViewContainer"] {
                    direction: ltr !important;
                    text-align: left !important;
                }

                section[data-testid="stSidebar"] {
                    direction: ltr !important;
                    text-align: left !important;
                }

                [data-testid="stSidebarResizeHandle"],
                [data-testid="stDecoration"] {
                    display: none !important;
                }

                section[data-testid="stSidebar"][aria-expanded="false"],
                section[data-testid="stSidebar"][aria-expanded="false"] > div,
                [data-testid="stSidebarCollapseButton"],
                [data-testid="collapsedControl"] {
                    border-left: none !important;
                    border-right: none !important;
                    box-shadow: none !important;
                }
            </style>
            """,
            unsafe_allow_html=True,
        )


def translate_sidebar_nav():
    """Translates Streamlit sidebar page links when Arabic is active."""
    if st.session_state.get("language", "English") != "العربية (Arabic)":
        return

    mapping_json = json.dumps(SIDEBAR_AR_LABELS, ensure_ascii=False)
    st.markdown(
        f"""
        <script>
        (function() {{
            const labels = {mapping_json};
            function applySidebarLabels() {{
                const navLinks = document.querySelectorAll('[data-testid="stSidebarNav"] a');
                navLinks.forEach((a) => {{
                    const span = a.querySelector('span');
                    const target = span || a;
                    const raw = (target.textContent || '').trim().toLowerCase();
                    if (!raw) return;
                    for (const [needle, arText] of Object.entries(labels)) {{
                        if (raw.includes(needle)) {{
                            if (target.textContent !== arText) {{
                                target.textContent = arText;
                            }}
                            break;
                        }}
                    }}
                }});
            }}
            applySidebarLabels();
            const observer = new MutationObserver(applySidebarLabels);
            observer.observe(document.body, {{ childList: true, subtree: true }});
        }})();
        </script>
        """,
        unsafe_allow_html=True,
    )
