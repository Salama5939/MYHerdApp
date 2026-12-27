import streamlit as st
import pandas as pd
import numpy as np

try:
    import database as db
except Exception:
    db = None

from translations import t, init_language_state, apply_rtl_styling

init_language_state()


def _is_ar() -> bool:
    return st.session_state.get("language", "English") == "العربية (Arabic)"


def _read_sql_df(sql: str, params: tuple | None = None) -> pd.DataFrame:
    if db is None:
        return pd.DataFrame()
    for fn_name in ("execute_custom_query", "run_query", "read_sql", "fetch_df"):
        fn = getattr(db, fn_name, None)
        if callable(fn):
            try:
                if fn_name == "execute_custom_query":
                    res = fn(sql, params or (), is_select=True)
                else:
                    res = fn(sql, params) if params is not None else fn(sql)
                if isinstance(res, pd.DataFrame):
                    return res
                if isinstance(res, list):
                    return pd.DataFrame(res)
            except TypeError:
                try:
                    res = fn(sql)
                    if isinstance(res, pd.DataFrame):
                        return res
                except Exception:
                    pass
            except Exception:
                pass
    return pd.DataFrame()


def _exec_sql_write(sql: str, params: tuple = ()) -> tuple[bool, str]:
    if db is None:
        return False, t("audit_err_no_db")
    exec_custom = getattr(db, "execute_custom_query", None)
    if callable(exec_custom):
        try:
            exec_custom(sql, params, is_select=False)
            return True, ""
        except Exception as exc:
            return False, str(exc)

    exec_q = getattr(db, "execute_query", None)
    if callable(exec_q):
        try:
            exec_q(sql, params)
            return True, ""
        except Exception as exc:
            return False, str(exc)

    return False, t("audit_err_no_write")


def _clear_all_caches() -> None:
    try:
        st.cache_data.clear()
    except Exception:
        pass


@st.cache_data(ttl=15)
def load_table_or_view(name: str) -> pd.DataFrame:
    safe_name = "".join(ch for ch in str(name) if ch.isalnum() or ch == "_")
    if not safe_name:
        return pd.DataFrame()
    return _read_sql_df(f"SELECT * FROM public.{safe_name}")


@st.cache_data(ttl=15)
def load_existing_tables() -> set[str]:
    df_t = _read_sql_df("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
        """)
    if df_t.empty or "table_name" not in df_t.columns:
        return set()
    return set(df_t["table_name"].astype(str).str.strip().tolist())


def _get_flow_labels() -> tuple[str, str]:
    df_f = _read_sql_df("""
        SELECT
            MAX(CASE WHEN l.debit > 0 THEN ft.tx_flow END) AS debit_flow,
            MAX(CASE WHEN l.credit > 0 THEN ft.tx_flow END) AS credit_flow
        FROM public.financial_transactions ft
        JOIN public.printable_financial_ledger l
            ON l.transaction_date = ft.date
           AND l.description = ft.description
           AND COALESCE(l.batch_target, '') = COALESCE(ft.batch_id_tag, '')
           AND (l.debit = ft.amount OR l.credit = ft.amount)
        """)
    debit_flow = "DEBIT"
    credit_flow = "CREDIT"
    if not df_f.empty:
        d_val = df_f.iloc[0].get("debit_flow")
        c_val = df_f.iloc[0].get("credit_flow")
        if pd.notna(d_val) and str(d_val).strip():
            debit_flow = str(d_val).strip()
        if pd.notna(c_val) and str(c_val).strip():
            credit_flow = str(c_val).strip()
    return debit_flow, credit_flow


def _post_balanced_tx(
    tx_date: str,
    debit_acct_code: int,
    credit_acct_code: int,
    amount: float,
    description: str,
    batch_id_tag: str,
    approved_int: int = 1,
) -> tuple[bool, str]:
    debit_flow, credit_flow = _get_flow_labels()
    sql = """
        INSERT INTO public.financial_transactions (
            date, account_code, description, amount, tx_flow, batch_id_tag, approved
        )
        VALUES
            (%s, %s, %s, %s, %s, %s, %s),
            (%s, %s, %s, %s, %s, %s, %s)
    """
    params = (
        tx_date,
        int(debit_acct_code),
        description,
        float(amount),
        debit_flow,
        str(batch_id_tag),
        int(approved_int),
        tx_date,
        int(credit_acct_code),
        description,
        float(amount),
        credit_flow,
        str(batch_id_tag),
        int(approved_int),
    )
    return _exec_sql_write(sql, params)


def _update_clearance_row(
    clearance_id: int,
    new_status: str,
    cleared_by: str = "admin",
    cleared_role: str = "admin",
) -> tuple[bool, str]:
    is_cleared = str(new_status).strip().upper() == "CLEARED"
    if is_cleared:
        sql = """
            UPDATE public.data_audit_clearances
            SET audit_status = %s,
                cleared_by = %s,
                cleared_role = %s,
                cleared_at = NOW(),
                updated_at = NOW()
            WHERE id = %s
        """
        return _exec_sql_write(
            sql, (new_status, cleared_by, cleared_role, int(clearance_id))
        )
    sql = """
        UPDATE public.data_audit_clearances
        SET audit_status = %s,
            cleared_at = NULL,
            updated_at = NOW()
        WHERE id = %s
    """
    return _exec_sql_write(sql, (new_status, int(clearance_id)))


def format_exec_banner(raw_banner: str, held_items: int) -> str:
    if _is_ar():
        if held_items == 0:
            return t("audit_banner_all_cleared")
        return t("audit_banner_recheck_prefix").format(n=held_items)
    return raw_banner or (
        t("audit_banner_all_cleared")
        if held_items == 0
        else t("audit_banner_recheck_prefix").format(n=held_items)
    )


def _translate_recheck_message(msg: str) -> str:
    if not _is_ar():
        return msg
    s = str(msg or "").strip()
    if "Tag #76" in s and "Slaughtered" in s:
        return "الحيوان رقم #76 مسجل كـ (تم الذبح) ويحتاج مراجعة سعر البيع/الذبح والتاريخ ثم اعتماده في تدقيق البيانات."
    if "Tag #85" in s and "Slaughtered" in s:
        return "الحيوان رقم #85 يظهر بتنبيه (تم الذبح) بينما حالته في السجل (سليم) — يلزم التحقق واعتماد البند."
    if "Idris_001" in s:
        return "دفعة مباشرة Idris_001: تأكيد تسجيل مصاريف النقل والعمولة والشراء ثم اعتماد البند في تدقيق البيانات."
    if "Tag #55" in s and "ledger_synced = false" in s:
        return "الحيوان رقم #55 (قيمة الشراء 8,800.00 ج.م) غير مطابق مع دفتر الأستاذ — يلزم التحقق واعتماد البند."
    if "Tag #537" in s and "ledger_synced = false" in s:
        return "الحيوان رقم #537 (قيمة الشراء 11,300.00 ج.م) غير مطابق مع دفتر الأستاذ — يلزم التحقق واعتماد البند."
    return s


def prepare_display_df(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty or not _is_ar():
        return df

    out = df.copy()
    rec_map = {
        "herd_tag": t("val_rec_herd_tag"),
        "batch_id_tag": t("val_rec_batch"),
        "pass_through_batch": t("val_rec_batch"),
        "weight_log": t("val_rec_weight_log"),
        "financial_tx": t("val_rec_financial_tx"),
        "feed_ingredient": t("val_rec_feed_ing"),
        "inventory": t("val_rec_inventory"),
    }
    status_map = {
        "PENDING": t("val_st_pending"),
        "HELD": t("val_st_held"),
        "CLEARED": t("val_st_cleared"),
    }
    issue_map = {
        "PENDING_SALE_PRICE": t("val_iss_pending_sale"),
        "LEDGER_SYNC_UNVERIFIED": t("val_iss_ledger_unsynced"),
        "PASS_THROUGH_BATCH_REVIEW": t("val_iss_batch_review"),
        "INVALID_INVENTORY_ROW": t("val_iss_invalid_inv"),
        "MISSING_CATEGORY": t("val_iss_missing_cat"),
        "MISSING_STATUS": t("val_iss_missing_status"),
        "MISSING_BIRTH_DATE": t("val_iss_missing_bdate"),
        "MISSING_TAG_NO": t("val_iss_missing_tag"),
        "INVALID_WEIGHT_LOG": t("val_iss_invalid_wlog"),
        "NEGATIVE_FEED_METRIC": t("val_iss_neg_feed"),
        "INCOMPLETE_FINANCIAL_TX": t("val_iss_bad_tx"),
        "INVALID_FEED_INGREDIENT": t("val_iss_bad_ing"),
    }
    col_map = {
        "id": t("col_id"),
        "record_type": t("col_record_type"),
        "record_key": t("col_record_key"),
        "issue_code": t("col_issue_code"),
        "recheck_message": t("col_recheck_message"),
        "audit_status": t("col_audit_status"),
        "cleared_by": t("col_cleared_by"),
        "cleared_role": t("col_cleared_role"),
        "cleared_at": t("col_cleared_at"),
        "created_at": t("col_created_at"),
        "updated_at": t("col_updated_at"),
        "detail": t("col_blocker_detail"),
    }

    if "record_type" in out.columns:
        out["record_type"] = (
            out["record_type"]
            .astype(str)
            .str.strip()
            .map(lambda v: rec_map.get(str(v), t(str(v))))
        )
    if "audit_status" in out.columns:
        out["audit_status"] = (
            out["audit_status"]
            .astype(str)
            .str.strip()
            .str.upper()
            .map(lambda v: status_map.get(str(v), t(str(v))))
        )
    if "issue_code" in out.columns:
        out["issue_code"] = (
            out["issue_code"]
            .astype(str)
            .str.strip()
            .str.upper()
            .map(lambda v: issue_map.get(str(v), t(str(v))))
        )
    if "recheck_message" in out.columns:
        out["recheck_message"] = out["recheck_message"].apply(
            lambda v: v if pd.isna(v) else _translate_recheck_message(str(v))
        )
    if "record_key" in out.columns:
        out["record_key"] = (
            out["record_key"].astype(str).str.strip().map(lambda v: t(v))
        )

    return out.rename(columns={k: v for k, v in col_map.items() if k in out.columns})


def scan_missing_field_blockers(
    tables_present: set[str], ar: bool = False
) -> pd.DataFrame:
    """Scans core tables for missing or invalid fields that block clean executive reporting."""
    blockers: list[dict] = []

    # 1. Herd blockers
    if "herd" in tables_present:
        df_h = load_table_or_view("herd")
        if not df_h.empty:
            for _, r in df_h.iterrows():
                tag = str(r.get("tag_no", "") or "").strip()
                cat = str(r.get("category", "") or "").strip()
                status = str(r.get("status", "") or "").strip()
                bdate = pd.to_datetime(
                    str(r.get("birth_date", "") or ""), errors="coerce"
                )
                pprice = pd.to_numeric(r.get("purchase_price", pd.NA), errors="coerce")
                sprice = pd.to_numeric(r.get("sale_price", pd.NA), errors="coerce")
                sdate = pd.to_datetime(
                    str(r.get("sale_date", "") or ""), errors="coerce"
                )
                synced = bool(r.get("ledger_synced", False))

                if not tag:
                    blockers.append(
                        {
                            "record_type": "herd_tag",
                            "record_key": "(blank)",
                            "issue_code": "MISSING_TAG_NO",
                            "detail": (
                                "سجل في جدول القطيع بدون رقم حيوان."
                                if ar
                                else "Herd row is missing tag_no."
                            ),
                        }
                    )
                    continue

                if not cat:
                    blockers.append(
                        {
                            "record_type": "herd_tag",
                            "record_key": tag,
                            "issue_code": "MISSING_CATEGORY",
                            "detail": (
                                f"الحيوان رقم #{tag} يفتقد الفئة."
                                if ar
                                else f"Tag #{tag} is missing category."
                            ),
                        }
                    )

                if not status:
                    blockers.append(
                        {
                            "record_type": "herd_tag",
                            "record_key": tag,
                            "issue_code": "MISSING_STATUS",
                            "detail": (
                                f"الحيوان رقم #{tag} يفتقد الحالة."
                                if ar
                                else f"Tag #{tag} is missing status."
                            ),
                        }
                    )

                if pd.isna(bdate):
                    blockers.append(
                        {
                            "record_type": "herd_tag",
                            "record_key": tag,
                            "issue_code": "MISSING_BIRTH_DATE",
                            "detail": (
                                f"الحيوان رقم #{tag} يفتقد تاريخ الميلاد."
                                if ar
                                else f"Tag #{tag} is missing birth_date."
                            ),
                        }
                    )

                if status in ("Slaughtered", "Sold") and (
                    pd.isna(sprice) or pd.isna(sdate)
                ):
                    st_lbl = t(status) if ar else status
                    blockers.append(
                        {
                            "record_type": "herd_tag",
                            "record_key": tag,
                            "issue_code": "PENDING_SALE_PRICE",
                            "detail": (
                                f"الحيوان رقم #{tag} بحالة ({st_lbl}) ويفتقد سعر البيع/الذبح أو التاريخ."
                                if ar
                                else f"Tag #{tag} ({status}) is missing sale_price or sale_date."
                            ),
                        }
                    )

                if pd.notna(pprice) and float(pprice) > 0 and not synced:
                    blockers.append(
                        {
                            "record_type": "herd_tag",
                            "record_key": tag,
                            "issue_code": "LEDGER_SYNC_UNVERIFIED",
                            "detail": (
                                f"الحيوان رقم #{tag} قيمة شراؤه {float(pprice):,.2f} ج.م ولم تتم مطابقته مع دفتر الأستاذ."
                                if ar
                                else f"Tag #{tag} has purchase_price={float(pprice):,.2f} with ledger_synced=False."
                            ),
                        }
                    )

    # 2. Weight logs blockers
    if "weight_logs" in tables_present:
        df_w = load_table_or_view("weight_logs")
        if not df_w.empty:
            for idx, r in df_w.iterrows():
                tag = str(r.get("tag_no", "") or "").strip()
                weigh_date = r.get("weigh_date")
                wdate = pd.to_datetime(weigh_date or "", errors="coerce")
                wkg = pd.to_numeric(r.get("weight_kg") or "", errors="coerce")
                fkg = pd.to_numeric(
                    r.get("feed_consumed_since_last_kg") or "", errors="coerce"
                )
                fcost = pd.to_numeric(r.get("feed_cost") or "", errors="coerce")
                key = tag or f"row_{idx}"

                if not tag or pd.isna(wdate) or pd.isna(wkg) or float(wkg) <= 0:
                    blockers.append(
                        {
                            "record_type": "weight_log",
                            "record_key": key,
                            "issue_code": "INVALID_WEIGHT_LOG",
                            "detail": (
                                f"سجل الوزن ({key}) يفتقد رقم الحيوان أو تاريخ الوزن أو وزن صحيح."
                                if ar
                                else f"Weight log ({key}) missing tag_no, weigh_date, or positive weight_kg."
                            ),
                        }
                    )
                elif (pd.notna(fkg) and float(fkg) < 0) or (
                    pd.notna(fcost) and float(fcost) < 0
                ):
                    blockers.append(
                        {
                            "record_type": "weight_log",
                            "record_key": key,
                            "issue_code": "NEGATIVE_FEED_METRIC",
                            "detail": (
                                f"سجل الوزن ({key}) يحتوي على كمية أو تكلفة علف سالبة."
                                if ar
                                else f"Weight log ({key}) has negative feed_consumed_since_last_kg or feed_cost."
                            ),
                        }
                    )

    # 3. Financial transactions blockers
    if "financial_transactions" in tables_present:
        df_ft = load_table_or_view("financial_transactions")
        if not df_ft.empty:
            for _, r in df_ft.iterrows():
                tx_id = r.get("tx_id", "")
                raw_date = r.get("date")
                tdate = (
                    pd.to_datetime([raw_date], errors="coerce")[0]
                    if raw_date is not None
                    else pd.NaT
                )
                acct = r.get("account_code")
                raw_amount = r.get("amount")
                amt = (
                    pd.to_numeric(raw_amount, errors="coerce")
                    if raw_amount is not None
                    else float("nan")
                )
                flow = str(r.get("tx_flow", "") or "").strip()
                if (
                    pd.isna(tdate)
                    or pd.isna(acct)
                    or pd.isna(amt)
                    or float(amt) <= 0
                    or not flow
                ):
                    blockers.append(
                        {
                            "record_type": "financial_tx",
                            "record_key": str(tx_id),
                            "issue_code": "INCOMPLETE_FINANCIAL_TX",
                            "detail": (
                                f"القيد المالي رقم {tx_id} يفتقد التاريخ أو كود الحساب أو اتجاه الحركة أو مبلغ صحيح."
                                if ar
                                else f"tx_id={tx_id} missing date, account_code, tx_flow, or positive amount."
                            ),
                        }
                    )

    # 4. Feed ingredients & inventory blockers
    if "feed_ingredients" in tables_present:
        df_fi = load_table_or_view("feed_ingredients")
        if not df_fi.empty:
            for idx, r in df_fi.iterrows():
                iname = str(r.get("ingredient_name", "") or "").strip()
                fgrp = str(r.get("feeding_group", "") or "").strip()
                ucost = pd.to_numeric(
                    pd.Series([r.get("unit_cost_egp")]), errors="coerce"
                ).iloc[0]
                if not iname or not fgrp or pd.isna(ucost) or float(ucost) <= 0:
                    item_lbl = t(iname) if (ar and iname) else (iname or str(idx))
                    blockers.append(
                        {
                            "record_type": "feed_ingredient",
                            "record_key": iname or f"row_{idx}",
                            "issue_code": "INVALID_FEED_INGREDIENT",
                            "detail": (
                                f"مكون العلف '{item_lbl}' يفتقد المجموعة الغذائية أو سعر الوحدة."
                                if ar
                                else f"Ingredient '{iname or idx}' missing feeding_group/name or unit_cost_egp <= 0."
                            ),
                        }
                    )

    if "inventory" in tables_present:
        df_inv = load_table_or_view("inventory")
        if not df_inv.empty:
            for idx, r in df_inv.iterrows():
                item = str(
                    r.get("item_name", r.get("ingredient_name", "")) or ""
                ).strip()
                qty = pd.to_numeric(
                    pd.Series([r.get("quantity_kg", r.get("stock_kg"))]),
                    errors="coerce",
                ).iloc[0]
                if not item or (pd.notna(qty) and float(qty) < 0):
                    item_lbl = t(item) if (ar and item) else (item or str(idx))
                    blockers.append(
                        {
                            "record_type": "inventory",
                            "record_key": item or f"row_{idx}",
                            "issue_code": "INVALID_INVENTORY_ROW",
                            "detail": (
                                f"صنف المخزون '{item_lbl}' يفتقد الاسم أو يحتوي على كمية سالبة."
                                if ar
                                else f"Inventory item '{item or idx}' missing name or has negative quantity."
                            ),
                        }
                    )

    return pd.DataFrame(blockers)


# ---------------------------------------------------------------------------
# Page Render
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title=t("audit_page_title"),
    page_icon="🔍",
    layout="wide",
)
apply_rtl_styling()

is_ar = _is_ar()

st.title(t("audit_main_header"))
st.caption(t("audit_caption"))

tables_present = load_existing_tables()

# ---------------------------------------------------------------------------
# Section 1: Verified Executive Summary Banner & KPIs
# ---------------------------------------------------------------------------
st.subheader(t("audit_sec_exec"))

df_exec = (
    load_table_or_view("view_executive_summary_verified")
    if "view_executive_summary_verified" in tables_present
    else pd.DataFrame()
)
held_count = 0

if not df_exec.empty:
    row0 = df_exec.iloc[0]
    held_count = int(
        pd.to_numeric(row0.get("held_audit_items_count", 0), errors="coerce") or 0
    )
    raw_banner = str(row0.get("executive_recheck_banner", "") or "").strip()
    banner_msg = format_exec_banner(raw_banner, held_count)

    if held_count > 0:
        st.warning(banner_msg)
    else:
        st.success(banner_msg)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        t("audit_kpi_sales"),
        f"{float(pd.to_numeric(row0.get('verified_herd_sales', 0), errors='coerce') or 0):,.2f}",
    )
    c2.metric(
        t("audit_kpi_feed"),
        f"{float(pd.to_numeric(row0.get('verified_feed_cost', 0), errors='coerce') or 0):,.2f}",
    )
    c3.metric(
        t("audit_kpi_profit"),
        f"{float(pd.to_numeric(row0.get('verified_herd_net_profit', 0), errors='coerce') or 0):,.2f}",
    )
    c4.metric(
        t("audit_kpi_held"),
        str(held_count),
    )

    if (
        "verified_pass_through_sales" in row0
        or "verified_pass_through_net_profit" in row0
    ):
        p1, p2, p3 = st.columns(3)
        p1.metric(
            t("audit_kpi_pt_sales"),
            f"{float(pd.to_numeric(row0.get('verified_pass_through_sales', 0), errors='coerce') or 0):,.2f}",
        )
        p2.metric(
            t("audit_kpi_pt_profit"),
            f"{float(pd.to_numeric(row0.get('verified_pass_through_net_profit', 0), errors='coerce') or 0):,.2f}",
        )
        p3.metric(
            t("audit_kpi_herd_purch"),
            f"{float(pd.to_numeric(row0.get('verified_herd_purchase_price', 0), errors='coerce') or 0):,.2f}",
        )
else:
    st.info(t("audit_no_exec_view"))

st.divider()

# ---------------------------------------------------------------------------
# Section 2: Audit Clearances Queue & In-Place Record Correction Workbench
# ---------------------------------------------------------------------------
st.subheader(t("audit_sec_queue_fixer"))

df_clr = (
    load_table_or_view("data_audit_clearances")
    if "data_audit_clearances" in tables_present
    else pd.DataFrame()
)
df_coa = (
    load_table_or_view("chart_of_accounts")
    if "chart_of_accounts" in tables_present
    else pd.DataFrame()
)

acct_map: dict[str, int] = {}
if not df_coa.empty and {"account_code", "account_name"}.issubset(df_coa.columns):
    for _, ar_row in df_coa.iterrows():
        try:
            acct_map[str(ar_row["account_name"]).strip()] = int(ar_row["account_code"])
        except Exception:
            pass

filter_codes = ["PENDING_HELD", "CLEARED", "ALL"]
status_filter = st.selectbox(
    t("audit_filter_status"),
    options=filter_codes,
    index=0,
    format_func=lambda code: t(f"filter_opt_{code}"),
    key="audit_status_filter_code",
)

df_clr_view = df_clr.copy()
if not df_clr_view.empty and "audit_status" in df_clr_view.columns:
    st_upper = df_clr_view["audit_status"].astype(str).str.strip().str.upper()
    if status_filter == "PENDING_HELD":
        df_clr_view = df_clr_view[st_upper.isin(["PENDING", "HELD", ""])]
    elif status_filter == "CLEARED":
        df_clr_view = df_clr_view[st_upper == "CLEARED"]

if not df_clr_view.empty:
    st.dataframe(prepare_display_df(df_clr_view), width="stretch", hide_index=True)

    id_options = (
        [int(x) for x in df_clr_view["id"].dropna().tolist()]
        if "id" in df_clr_view.columns
        else []
    )
    selected_id = (
        st.selectbox(
            t("audit_select_item"),
            options=id_options,
        )
        if id_options
        else None
    )

    if selected_id is not None:
        sel_row = df_clr_view[df_clr_view["id"] == selected_id].iloc[0]
        rec_type = str(sel_row.get("record_type", "") or "").strip()
        rec_key = str(sel_row.get("record_key", "") or "").strip()
        issue_code = str(sel_row.get("issue_code", "") or "").strip()
        cur_audit_status = str(
            sel_row.get("audit_status", "PENDING") or "PENDING"
        ).strip()
        recheck_msg = _translate_recheck_message(
            str(sel_row.get("recheck_message", "") or "")
        )

        rec_type_map = {
            "herd_tag": t("val_rec_herd_tag"),
            "batch_id_tag": t("val_rec_batch"),
            "pass_through_batch": t("val_rec_batch"),
            "weight_log": t("val_rec_weight_log"),
            "financial_tx": t("val_rec_financial_tx"),
            "feed_ingredient": t("val_rec_feed_ing"),
            "inventory": t("val_rec_inventory"),
        }
        issue_code_map = {
            "PENDING_SALE_PRICE": t("val_iss_pending_sale"),
            "LEDGER_SYNC_UNVERIFIED": t("val_iss_ledger_unsynced"),
            "PASS_THROUGH_BATCH_REVIEW": t("val_iss_batch_review"),
            "INVALID_INVENTORY_ROW": t("val_iss_invalid_inv"),
            "MISSING_CATEGORY": t("val_iss_missing_cat"),
            "MISSING_STATUS": t("val_iss_missing_status"),
            "MISSING_BIRTH_DATE": t("val_iss_missing_bdate"),
            "MISSING_TAG_NO": t("val_iss_missing_tag"),
            "INVALID_WEIGHT_LOG": t("val_iss_invalid_wlog"),
            "NEGATIVE_FEED_METRIC": t("val_iss_neg_feed"),
            "INCOMPLETE_FINANCIAL_TX": t("val_iss_bad_tx"),
            "INVALID_FEED_INGREDIENT": t("val_iss_bad_ing"),
        }
        rec_type_disp = rec_type_map.get(rec_type, t(rec_type)) if is_ar else rec_type
        issue_code_disp = (
            issue_code_map.get(issue_code.upper(), t(issue_code))
            if is_ar
            else issue_code
        )

        st.markdown(
            f"**{t('audit_selected_banner')} #{selected_id}** — "
            f"`{rec_type_disp}` | `{t(rec_key) if is_ar else rec_key}` | `{issue_code_disp}`"
        )
        if recheck_msg:
            st.caption(recheck_msg)

        # ---- Branch A: Herd Tag Record ----
        if rec_type == "herd_tag" and "herd" in tables_present:
            df_h = load_table_or_view("herd")
            norm_key = rec_key.lstrip("0") or rec_key
            tag_s = df_h["tag_no"].astype(str).str.strip()
            matched_h = (
                df_h[(tag_s == rec_key) | (tag_s.str.lstrip("0") == norm_key)]
                if not df_h.empty
                else pd.DataFrame()
            )

            if not matched_h.empty:
                h_row = matched_h.iloc[0]
                actual_tag = str(h_row.get("tag_no", rec_key) or "").strip()
                cur_cat = str(h_row.get("category", "") or "").strip()
                cur_stat = str(
                    h_row.get("status", "Active/Healthy") or "Active/Healthy"
                ).strip()
                cur_pprice = float(
                    pd.to_numeric(h_row.get("purchase_price", 0.0), errors="coerce")
                    or 0.0
                )
                cur_sprice = float(
                    pd.to_numeric(h_row.get("sale_price", 0.0), errors="coerce") or 0.0
                )
                cur_synced = bool(h_row.get("ledger_synced", False))
                cur_comm = str(h_row.get("comments", "") or "")

                raw_bdate = h_row.get("birth_date")
                raw_sdate = h_row.get("sale_date")
                b_dt = (
                    pd.to_datetime(str(raw_bdate), errors="coerce")
                    if raw_bdate is not None
                    else pd.NaT
                )
                s_dt = (
                    pd.to_datetime(str(raw_sdate), errors="coerce")
                    if raw_sdate is not None
                    else pd.NaT
                )
                default_bdate = (
                    b_dt.date() if pd.notna(b_dt) else pd.Timestamp("2026-03-01").date()
                )
                default_sdate = (
                    s_dt.date() if pd.notna(s_dt) else pd.Timestamp("2026-11-10").date()
                )

                with st.form(f"fix_herd_form_{selected_id}"):
                    c1, c2, c3 = st.columns(3)
                    cat_opts = [
                        "Ewes",
                        "Pregnant",
                        "(Small) (Male)",
                        "(Small) (Female)",
                        "Permanent Sire",
                        "Fattening",
                    ]
                    if cur_cat and cur_cat not in cat_opts:
                        cat_opts.insert(0, cur_cat)
                    upd_cat = c1.selectbox(
                        t("lbl_cat"),
                        options=cat_opts,
                        index=cat_opts.index(cur_cat) if cur_cat in cat_opts else 0,
                        format_func=lambda v: t(v),
                    )
                    status_opts = [
                        "Active/Healthy",
                        "Slaughtered",
                        "Sold",
                        "Died",
                        "Zakate",
                        "Donate",
                    ]
                    upd_stat = c2.selectbox(
                        t("lbl_status"),
                        options=status_opts,
                        index=(
                            status_opts.index(cur_stat)
                            if cur_stat in status_opts
                            else 0
                        ),
                        format_func=lambda v: t(v),
                    )
                    upd_bdate = c3.date_input(t("lbl_bdate"), value=default_bdate)

                    c4, c5, c6 = st.columns(3)
                    upd_pprice = c4.number_input(
                        t("lbl_pprice"),
                        min_value=0.0,
                        step=100.0,
                        value=cur_pprice,
                    )
                    upd_sprice = c5.number_input(
                        t("lbl_sprice"),
                        min_value=0.0,
                        step=100.0,
                        value=cur_sprice,
                    )
                    upd_sdate = c6.date_input(
                        t("lbl_sdate"),
                        value=default_sdate,
                    )

                    c7, c8 = st.columns([1, 2])
                    upd_synced = c7.checkbox(
                        t("lbl_synced"),
                        value=cur_synced,
                    )
                    upd_comm = c8.text_input(
                        t("lbl_comments"),
                        value=cur_comm,
                    )

                    post_purchase_tx = False
                    if (
                        issue_code == "LEDGER_SYNC_UNVERIFIED"
                        and "financial_transactions" in tables_present
                        and upd_pprice > 0
                    ):
                        post_purchase_tx = st.checkbox(
                            t("lbl_post_p_tx"),
                            value=False,
                        )

                    mark_cleared = st.checkbox(
                        t("lbl_mark_cleared"),
                        value=True,
                    )

                    if st.form_submit_button(t("btn_save_herd"), type="primary"):
                        sdate_val = (
                            upd_sdate.isoformat()
                            if upd_stat in ("Slaughtered", "Sold") and upd_sprice > 0
                            else None
                        )
                        sprice_val = (
                            float(upd_sprice)
                            if upd_stat in ("Slaughtered", "Sold") and upd_sprice > 0
                            else None
                        )

                        ok_h, err_h = _exec_sql_write(
                            """
                            UPDATE public.herd
                            SET category = %s,
                                status = %s,
                                birth_date = %s,
                                purchase_price = %s,
                                sale_price = %s,
                                sale_date = %s,
                                ledger_synced = %s,
                                comments = %s
                            WHERE TRIM(tag_no) = %s
                            """,
                            (
                                upd_cat.strip(),
                                upd_stat,
                                upd_bdate.isoformat(),
                                float(upd_pprice),
                                sprice_val,
                                sdate_val,
                                bool(upd_synced),
                                upd_comm.strip() or None,
                                actual_tag,
                            ),
                        )
                        if not ok_h:
                            st.error(err_h)
                        else:
                            tx_ok = True
                            if post_purchase_tx:
                                code_1200 = acct_map.get(
                                    "Livestock Biological Assets", 1200
                                )
                                code_1010 = acct_map.get("Cash", 1010)
                                raw_purchase_date = h_row.get("purchase_date")
                                tx_dt_str = upd_bdate.isoformat()
                                if raw_purchase_date is not None:
                                    p_dt = pd.to_datetime(
                                        str(raw_purchase_date), errors="coerce"
                                    )
                                    if isinstance(p_dt, pd.Timestamp) and pd.notna(
                                        p_dt
                                    ):
                                        tx_dt_str = p_dt.date().isoformat()
                                tx_ok, err_tx = _post_balanced_tx(
                                    tx_date=tx_dt_str,
                                    debit_acct_code=code_1200,
                                    credit_acct_code=code_1010,
                                    amount=float(upd_pprice),
                                    description=f"Auto-Sync: Purchase of {upd_cat.strip()} Tag #{actual_tag}",
                                    batch_id_tag=actual_tag,
                                    approved_int=1,
                                )
                                if not tx_ok:
                                    st.error(err_tx)

                            if tx_ok:
                                if mark_cleared:
                                    _update_clearance_row(int(selected_id), "CLEARED")
                                _clear_all_caches()
                                st.rerun()

        # ---- Branch B: Pass-Through Batch Record (e.g., Idris_001) ----
        elif "batch" in rec_type.lower() or "idris" in rec_key.lower():
            st.markdown(t("batch_fix_title"))
            with st.form(f"fix_batch_form_{selected_id}"):
                bc1, bc2, bc3 = st.columns(3)
                batch_extra_amt = bc1.number_input(
                    t("lbl_batch_extra"),
                    min_value=0.0,
                    step=100.0,
                    value=2000.0,
                )
                batch_tx_date = bc2.date_input(
                    t("lbl_batch_date"),
                    value=pd.Timestamp("2026-05-27").date(),
                )
                expense_choices = [k for k in acct_map.keys() if k != "Cash"] or [
                    "Transport/Logistics"
                ]
                default_exp_idx = (
                    expense_choices.index("Transport/Logistics")
                    if "Transport/Logistics" in expense_choices
                    else 0
                )
                sel_exp_acct = bc3.selectbox(
                    t("lbl_exp_acct"),
                    options=expense_choices,
                    index=default_exp_idx,
                )

                batch_desc = st.text_input(
                    t("lbl_batch_desc"),
                    value=f"Direct pass-through batch {rec_key}: Transportation and purchasing commission expenses",
                )
                post_batch_tx = st.checkbox(
                    t("lbl_post_batch_tx"),
                    value=True,
                )
                mark_cleared_b = st.checkbox(
                    t("lbl_mark_cleared_b"),
                    value=True,
                )

                if st.form_submit_button(t("btn_save_batch"), type="primary"):
                    tx_ok = True
                    if (
                        post_batch_tx
                        and batch_extra_amt > 0
                        and "financial_transactions" in tables_present
                    ):
                        exp_code = acct_map.get(sel_exp_acct, 5100)
                        cash_code = acct_map.get("Cash", 1010)
                        tx_ok, err_b = _post_balanced_tx(
                            tx_date=batch_tx_date.isoformat(),
                            debit_acct_code=exp_code,
                            credit_acct_code=cash_code,
                            amount=float(batch_extra_amt),
                            description=batch_desc.strip(),
                            batch_id_tag=rec_key,
                            approved_int=1,
                        )
                        if not tx_ok:
                            st.error(err_b)

                    if tx_ok:
                        if mark_cleared_b:
                            _update_clearance_row(int(selected_id), "CLEARED")
                        _clear_all_caches()
                        st.rerun()

        # ---- Branch C: Generic Status Toggle for Any Other Clearance Row ----
        else:
            with st.form(f"fix_generic_form_{selected_id}"):
                st_opts = ["CLEARED", "HELD", "PENDING"]
                st_disp = {
                    "PENDING": t("val_st_pending"),
                    "HELD": t("val_st_held"),
                    "CLEARED": t("val_st_cleared"),
                }
                next_st = st.selectbox(
                    t("lbl_audit_st"),
                    options=st_opts,
                    index=(
                        st_opts.index(cur_audit_status)
                        if cur_audit_status in st_opts
                        else 2
                    ),
                    format_func=lambda v: str(st_disp.get(v, v)),
                )

                if st.form_submit_button(t("btn_save_status"), type="primary"):
                    _update_clearance_row(int(selected_id), next_st)
                    _clear_all_caches()
                    st.rerun()

# Section 3: Database-Wide Missing-Field & Finance Blocker Scanner
# ---------------------------------------------------------------------------
st.subheader(t("audit_sec_scanner"))

df_blockers = scan_missing_field_blockers(tables_present, ar=is_ar)
if df_blockers.empty:
    st.success(t("audit_no_blockers"))
else:
    st.warning(t("audit_blockers_found").format(n=len(df_blockers)))
    st.dataframe(prepare_display_df(df_blockers), width="stretch", hide_index=True)

    if "data_audit_clearances" in tables_present and st.button(t("btn_queue_blockers")):
        existing_keys = set()
        if not df_clr.empty and {"record_type", "record_key", "issue_code"}.issubset(
            df_clr.columns
        ):
            for _, er in df_clr.iterrows():
                existing_keys.add(
                    (
                        str(er.get("record_type", "")).strip(),
                        str(er.get("record_key", "")).strip(),
                        str(er.get("issue_code", "")).strip(),
                    )
                )

        added = 0
        for _, br in df_blockers.iterrows():
            rt = str(br["record_type"]).strip()
            rk = str(br["record_key"]).strip()
            ic = str(br["issue_code"]).strip()
            dt = str(br["detail"]).strip()
            if (rt, rk, ic) not in existing_keys:
                ok_ins, _ = _exec_sql_write(
                    """
                    INSERT INTO public.data_audit_clearances
                        (record_type, record_key, issue_code, recheck_message, audit_status, created_at, updated_at)
                    VALUES
                        (%s, %s, %s, %s, 'PENDING', NOW(), NOW())
                    """,
                    (rt, rk, ic, dt),
                )
                if ok_ins:
                    added += 1

        _clear_all_caches()
        st.success(t("audit_blockers_added").format(added=added))
