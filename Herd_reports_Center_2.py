import datetime
from herd_report_data import CATEGORY_ORDER, load_herd_data
from herd_report_excel import (
    build_lambs_excel,
    build_master_excel,
    build_zero_pp_excel,
)
from herd_report_pdf import (
    build_lambs_pdf,
    build_master_pdf,
    build_zero_pp_pdf,
)
import pandas as pd  # type: ignore[import]
import streamlit as st

CAT_AR_MAP = {
    "Ewes": "نعاج (Ewes)",
    "Pregnant": "عشار / حامل (Pregnant)",
    "(Small) (Female)": "حملان إناث (Small Female)",
    "(Small) (Male)": "حملان ذكور (Small Male)",
    "Fattening": "تسمين (Fattening)",
    "Permanent Sire": "كبش طلوقة (Permanent Sire)",
}

STAT_AR_MAP = {
    "Active/Healthy": "نشط / سليم",
    "Slaughtered": "مذبوح",
    "Sold": "مباع",
    "LostTag#": "فقد رقم الأذن",
    "Died": "نافق",
    "Zakate": "زكاة",
    "Donate": "تبرع",
}


def render_live_reports_center(is_arabic: bool = False) -> None:
    def tr(en_text: str, ar_text: str) -> str:
        return ar_text if is_arabic else en_text

    st.subheader(
        tr(
            "Live Herd Reports Center (Excel & PDF)",
            "مركز تقارير القطيع الحية (إكسل و PDF)",
        )
    )
    st.caption(
        tr(
            "Generate formatted Excel (.xlsx) and PDF (.pdf) reports directly from"
            " live herd data.",
            "إنشاء تقارير إكسل (.xlsx) و PDF (.pdf) منسقة مباشرة من بيانات"
            " القطيع الحية.",
        )
    )

    top_c1, top_c2, top_c3 = st.columns([1.3, 1.8, 2.1])
    if top_c1.button(
        tr("Refresh Live Herd Data", "تحديث بيانات القطيع الحية"),
        type="primary",
        key="tab4_live_refresh_btn",
    ):
        st.cache_data.clear()
        st.rerun()

    df_live, pending_map, err_msg = load_herd_data()
    now_ts_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    stamp_file = datetime.datetime.now().strftime("%Y%m%d_%H%M")

    top_c2.info(
        tr(
            f"**Live Snapshot:** {now_ts_str} | **{len(df_live)}** Herd Rows",
            f"**لقطة حية:** {now_ts_str} | **{len(df_live)}** سجل قطيع",
        )
    )

    pending_tags_sorted = sorted(
        pending_map.keys(),
        key=lambda x: (0, int(x)) if x.isdigit() else (1, x),
    )
    if pending_tags_sorted:
        top_c3.warning(
            tr(
                f"**9. Data Audit:** {len(pending_tags_sorted)} tag(s) PENDING"
                f" ({', '.join('#' + t for t in pending_tags_sorted)})",
                f"**تدقيق البيانات (9):** ({len(pending_tags_sorted)}) كود معلق"
                f" ({', '.join('#' + t for t in pending_tags_sorted)})",
            )
        )
    else:
        top_c3.success(
            tr(
                "**9. Data Audit:** All audited herd items are CLEARED.",
                "**تدقيق البيانات (9):** جميع سجلات القطيع معتمدة.",
            )
        )

    if err_msg:
        st.error(f"Database error: {err_msg}")
        return

    if df_live.empty:
        st.warning(
            tr(
                "No records returned from public.herd.",
                "لم يتم إرجاع أي سجلات من جدول public.herd.",
            )
        )
        return

    sub_master, sub_zero_pp, sub_lambs = st.tabs(
        [
            tr("1. Full Herd Master Dataset", "1. السجل الشامل للقطيع"),
            tr(
                "2. Zero & Empty Purchase Price Audit",
                "2. تدقيق أسعار الشراء الصفرية والفارغة",
            ),
            tr("3. Newly Born Lambs Report", "3. تقرير المواليد الجدد (الحملان)"),
        ]
    )

    with sub_master:
        dl1, dl2, _ = st.columns([1.5, 1.5, 3.0])
        dl1.download_button(
            label=tr("Download Master Excel (.xlsx)", "تحميل إكسل الشامل (.xlsx)"),
            data=build_master_excel(df_live, rtl=is_arabic),
            file_name=f"Full_Herd_Master_{stamp_file}.xlsx",
            mime=("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            key="tab4_dl_master_xlsx",
        )
        dl2.download_button(
            label=tr("Download Master PDF (.pdf)", "تحميل PDF الشامل (.pdf)"),
            data=build_master_pdf(df_live, is_arabic=is_arabic),
            file_name=f"Full_Herd_Master_{stamp_file}.pdf",
            mime="application/pdf",
            key="tab4_dl_master_pdf",
        )

        active_cnt = int((df_live["status_clean"] == "Active/Healthy").sum())
        tot_pp = float(df_live["pp_num"].fillna(0.0).sum())
        tot_sp = float(df_live["sp_num"].fillna(0.0).sum())

        m1, m2, m3, m4 = st.columns(4)
        m1.metric(tr("Total Herd Rows", "إجمالي سجلات القطيع"), f"{len(df_live):,}")
        m2.metric(
            tr("Active / Healthy Head", "القطيع النشط / السليم"), f"{active_cnt:,}"
        )
        m3.metric(
            tr("Recorded Purchase Cost (EGP)", "إجمالي تكلفة الشراء (ج.م)"),
            f"{tot_pp:,.2f}",
        )
        m4.metric(
            tr("Recorded Sale Revenue (EGP)", "إجمالي إيراد المبيعات (ج.م)"),
            f"{tot_sp:,.2f}",
        )

        cats_in_data = list(
            dict.fromkeys(
                [c for c in CATEGORY_ORDER if c in df_live["category_clean"].values]
                + [
                    c
                    for c in df_live["category_clean"].unique()
                    if c not in CATEGORY_ORDER
                ]
            )
        )
        matrix_rows = []
        for cat_n in cats_in_data:
            c_sub = df_live[df_live["category_clean"] == cat_n]
            exits_sub = c_sub[c_sub["status_clean"].isin(["Sold", "Slaughtered"])]
            realized_gm = float(
                exits_sub["sp_num"].fillna(0.0).sum()
                - exits_sub["pp_num"].fillna(0.0).sum()
            )
            matrix_rows.append(
                {
                    "Category": CAT_AR_MAP.get(cat_n, cat_n) if is_arabic else cat_n,
                    "Active/Healthy": int(
                        (c_sub["status_clean"] == "Active/Healthy").sum()
                    ),
                    "Slaughtered": int((c_sub["status_clean"] == "Slaughtered").sum()),
                    "Sold": int((c_sub["status_clean"] == "Sold").sum()),
                    "LostTag#": int((c_sub["status_clean"] == "LostTag#").sum()),
                    "Died": int((c_sub["status_clean"] == "Died").sum()),
                    "Zakate": int((c_sub["status_clean"] == "Zakate").sum()),
                    "Total Head": int(len(c_sub)),
                    "Purchase Cost (EGP)": round(
                        float(c_sub["pp_num"].fillna(0.0).sum()), 2
                    ),
                    "Sale Revenue (EGP)": round(
                        float(c_sub["sp_num"].fillna(0.0).sum()), 2
                    ),
                    "Realized Gross Margin (EGP)": round(realized_gm, 2),
                }
            )
        st.dataframe(pd.DataFrame(matrix_rows), width="stretch", hide_index=True)

    with sub_zero_pp:
        z_dl1, z_dl2, _ = st.columns([1.5, 1.5, 3.0])
        z_dl1.download_button(
            label=tr("Download Zero/Empty Excel (.xlsx)", "تحميل إكسل التدقيق (.xlsx)"),
            data=build_zero_pp_excel(df_live, rtl=is_arabic),
            file_name=f"Zero_Empty_PP_Audit_{stamp_file}.xlsx",
            mime=("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            key="tab4_dl_zero_xlsx",
        )
        z_dl2.download_button(
            label=tr("Download Zero/Empty PDF (.pdf)", "تحميل PDF التدقيق (.pdf)"),
            data=build_zero_pp_pdf(df_live, is_arabic=is_arabic),
            file_name=f"Zero_Empty_PP_Audit_{stamp_file}.pdf",
            mime="application/pdf",
            key="tab4_dl_zero_pdf",
        )

        target_st = ["Active/Healthy", "Slaughtered", "Sold"]
        df_z = df_live[
            df_live["status_clean"].isin(target_st) & df_live["pp_zero_or_empty"]
        ].copy()
        empty_cnt = int(df_z["pp_raw_is_null"].sum())
        zero_cnt = int((~df_z["pp_raw_is_null"]).sum())
        z_rev = float(df_z["sp_num"].fillna(0.0).sum())

        zm1, zm2, zm3, zm4 = st.columns(4)
        zm1.metric(tr("Total Flagged Head", "إجمالي الرؤوس المميزة"), f"{len(df_z):,}")
        zm2.metric(tr("Empty (Blank) PP", "سعر شراء فارغ (Empty)"), f"{empty_cnt:,}")
        zm3.metric(tr("Zero (0 EGP) PP", "سعر شراء صفر (0 EGP)"), f"{zero_cnt:,}")
        zm4.metric(
            tr("Recorded Exit Revenue (EGP)", "إيراد المبيعات المسجل (ج.م)"),
            f"{z_rev:,.2f}",
        )

        z_rows = []
        for _, grp in df_z.groupby(["status_clean", "category_clean"], sort=True):
            st_v = grp["status_clean"].iloc[0]
            cat_v = grp["category_clean"].iloc[0]
            z_rows.append(
                {
                    "Status": STAT_AR_MAP.get(st_v, st_v) if is_arabic else st_v,
                    "Category": CAT_AR_MAP.get(cat_v, cat_v) if is_arabic else cat_v,
                    "Empty (Blank)": int(grp["pp_raw_is_null"].sum()),
                    "Zero (0 EGP)": int((~grp["pp_raw_is_null"]).sum()),
                    "Total Head": int(len(grp)),
                    "Sale Revenue (EGP)": round(
                        float(grp["sp_num"].fillna(0.0).sum()), 2
                    ),
                    "Exact Tag Numbers": ", ".join(
                        f"#{x}" for x in grp["tag_clean"].tolist()
                    ),
                }
            )
        st.dataframe(pd.DataFrame(z_rows), width="stretch", hide_index=True)

    with sub_lambs:
        l_dl1, l_dl2, _ = st.columns([1.5, 1.5, 3.0])
        l_dl1.download_button(
            label=tr("Download Lambs Excel (.xlsx)", "تحميل إكسل الحملان (.xlsx)"),
            data=build_lambs_excel(df_live, rtl=is_arabic),
            file_name=f"Newly_Born_Lambs_{stamp_file}.xlsx",
            mime=("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            key="tab4_dl_lambs_xlsx",
        )
        l_dl2.download_button(
            label=tr("Download Lambs PDF (.pdf)", "تحميل PDF الحملان (.pdf)"),
            data=build_lambs_pdf(df_live, is_arabic=is_arabic),
            file_name=f"Newly_Born_Lambs_{stamp_file}.pdf",
            mime="application/pdf",
            key="tab4_dl_lambs_pdf",
        )

        df_l = df_live[
            df_live["category_clean"].isin(["(Small) (Female)", "(Small) (Male)"])
        ].copy()
        df_l["birth_ym"] = df_l["birth_dt"].dt.strftime("%Y-%m").fillna("0000-00")
        df_l["birth_month_label"] = (
            df_l["birth_dt"].dt.strftime("%B %Y").fillna("Unknown Month")
        )
        df_l = df_l.sort_values(
            by=["birth_ym", "tag_num", "tag_clean"],  # type: ignore[arg-type]
            ascending=[False, True, True],  # type: ignore[arg-type]
            na_position="last",
        ).reset_index(drop=True)

        f_cnt = int((df_l["category_clean"] == "(Small) (Female)").sum())
        m_cnt = int((df_l["category_clean"] == "(Small) (Male)").sum())
        act_l_cnt = int((df_l["status_clean"] == "Active/Healthy").sum())

        lm1, lm2, lm3, lm4 = st.columns(4)
        lm1.metric(tr("Combined Lambs Head", "إجمالي الحملان"), f"{len(df_l):,}")
        lm2.metric(tr("Small Female", "حملان إناث"), f"{f_cnt:,}")
        lm3.metric(tr("Small Male", "حملان ذكور"), f"{m_cnt:,}")
        lm4.metric(
            tr("Active / Healthy Lambs", "الحملان النشطة / السليمة"),
            f"{act_l_cnt:,}",
        )

        l_rows = []
        for (_, blabel), grp in df_l.groupby(
            ["birth_ym", "birth_month_label"], sort=False
        ):
            ft = grp[grp["category_clean"] == "(Small) (Female)"]["tag_clean"].tolist()
            mt = grp[grp["category_clean"] == "(Small) (Male)"]["tag_clean"].tolist()
            t_parts = []
            if ft:
                t_parts.append(f"F ({len(ft)}): " + ", ".join(f"#{x}" for x in ft))
            if mt:
                t_parts.append(f"M ({len(mt)}): " + ", ".join(f"#{x}" for x in mt))
            l_rows.append(
                {
                    "Birth Month": blabel,
                    "Female Total": len(ft),
                    "Male Total": len(mt),
                    "Combined Head": len(grp),
                    "Active/Healthy": int(
                        (grp["status_clean"] == "Active/Healthy").sum()
                    ),
                    "LostTag#": int((grp["status_clean"] == "LostTag#").sum()),
                    "Died": int((grp["status_clean"] == "Died").sum()),
                    "Slaughtered": int((grp["status_clean"] == "Slaughtered").sum()),
                    "Exact Tag Numbers (tag_no Ascending)": " | ".join(t_parts),
                }
            )
        st.dataframe(pd.DataFrame(l_rows), width="stretch", hide_index=True)


if __name__ == "__main__":
    st.set_page_config(
        page_title="Live Herd Reports Center",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    if "language" not in st.session_state:
        st.session_state["language"] = "English"
    _is_ar = st.session_state["language"] == "العربية (Arabic)"
    if _is_ar:
        st.markdown(
            "<style>body, .stApp { direction: rtl; text-align: right; }</style>",
            unsafe_allow_html=True,
        )
    st.title("مركز تقارير القطيع الحية" if _is_ar else "Live Herd Reports Center")
    render_live_reports_center(is_arabic=_is_ar)
