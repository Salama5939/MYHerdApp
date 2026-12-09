import datetime
import os
import pandas as pd  # type: ignore[import]
import psycopg2
import streamlit as st

CATEGORY_ORDER = [
    "Ewes",
    "Pregnant",
    "(Small) (Female)",
    "(Small) (Male)",
    "Fattening",
    "Permanent Sire",
]

STATUS_ORDER = [
    "Active/Healthy",
    "Slaughtered",
    "Sold",
    "LostTag#",
    "Died",
    "Zakate",
    "Donate",
]

ALLOWED_TABLES = {"herd", "data_audit_clearances"}


def get_connection_string() -> str:
    conn_str = ""
    try:
        conn_str = str(st.secrets.get("CONNECTION_STRING", "")).strip()
    except Exception:
        conn_str = ""
    if not conn_str:
        conn_str = str(os.environ.get("CONNECTION_STRING", "")).strip()
    return conn_str


@st.cache_data(ttl=60)
def fetch_table_df(table_name: str) -> pd.DataFrame:
    if table_name not in ALLOWED_TABLES:
        return pd.DataFrame()
    conn_str = get_connection_string()
    if not conn_str:
        return pd.DataFrame()
    conn = None
    try:
        conn = psycopg2.connect(conn_str)
        with conn.cursor() as cur:
            cur.execute("SET search_path TO public;")
            cur.execute(f"SELECT * FROM public.{table_name};")
            rows = cur.fetchall()
            cols = [desc[0] for desc in cur.description] if cur.description else []
            return pd.DataFrame(rows, columns=cols)
    finally:
        if conn is not None:
            conn.close()


def load_herd_data() -> tuple[pd.DataFrame, dict[str, list[str]], str]:
    try:
        df_herd = fetch_table_df("herd")
    except Exception as exc:
        return pd.DataFrame(), {}, str(exc)

    try:
        df_audit = fetch_table_df("data_audit_clearances")
    except Exception:
        df_audit = pd.DataFrame()

    pending_by_tag: dict[str, list[str]] = {}
    cleared_by_tag: dict[str, list[str]] = {}

    if not df_audit.empty and {
        "record_type",
        "record_key",
        "audit_status",
    }.issubset(df_audit.columns):
        for _, r in df_audit.iterrows():
            rtype = str(r.get("record_type", "")).strip()
            rkey = str(r.get("record_key", "")).strip()
            rstatus = str(r.get("audit_status", "")).strip().upper()
            issue = str(r.get("issue_code", "AUDIT_ITEM")).strip()
            if rtype == "herd_tag" and rkey:
                if rstatus in ("PENDING", "HELD"):
                    pending_by_tag.setdefault(rkey, []).append(f"{rstatus} [{issue}]")
                elif rstatus == "CLEARED":
                    cleared_by_tag.setdefault(rkey, []).append(f"CLEARED [{issue}]")

    if df_herd.empty:
        return pd.DataFrame(), pending_by_tag, ""

    df = df_herd.copy()
    df["tag_clean"] = df["tag_no"].map(lambda v: str(v).strip())
    df["tag_num"] = pd.to_numeric(df["tag_clean"], errors="coerce")
    df["category_clean"] = (
        df["category"].fillna("Uncategorized").map(lambda v: str(v).strip())
    )
    df["status_clean"] = df["status"].fillna("Unknown").map(lambda v: str(v).strip())

    df["pp_raw_is_null"] = df["purchase_price"].isna() | (
        df["purchase_price"]
        .map(lambda v: str(v).strip())
        .isin(["", "None", "nan", "NaN"])
    )
    df["pp_num"] = pd.to_numeric(df["purchase_price"], errors="coerce")
    df["pp_zero_or_empty"] = df["pp_raw_is_null"] | (df["pp_num"].fillna(-1) == 0)
    df["pp_condition"] = df.apply(
        lambda r: (
            "Empty (Blank)"
            if r["pp_raw_is_null"]
            else (
                "Zero (0 EGP)"
                if pd.notna(r["pp_num"]) and r["pp_num"] == 0
                else "Priced (>0 EGP)"
            )
        ),
        axis=1,
    )

    df["sp_raw_is_null"] = df["sale_price"].isna() | (
        df["sale_price"].map(lambda v: str(v).strip()).isin(["", "None", "nan", "NaN"])
    )
    df["sp_num"] = pd.to_numeric(df["sale_price"], errors="coerce")
    df["birth_dt"] = pd.to_datetime(df["birth_date"], errors="coerce")
    df["sale_dt"] = pd.to_datetime(df["sale_date"], errors="coerce")

    today_ts = pd.Timestamp(datetime.date.today())

    def _age_label(row) -> str:
        bdt = row["birth_dt"]
        if pd.isna(bdt):
            return ""
        end_dt = (
            row["sale_dt"]
            if row["status_clean"]
            in ("Sold", "Slaughtered", "Died", "Zakate", "Donate")
            and pd.notna(row["sale_dt"])
            else today_ts
        )
        days = max(0, int((end_dt - bdt).days))
        return f"{round(days / 30.4375, 1)}m ({days}d)"

    df["age_label"] = df.apply(_age_label, axis=1)

    def _audit_flag(row) -> tuple[str, str]:
        tag = row["tag_clean"]
        notes = []
        badge = "Clean"
        if tag in pending_by_tag:
            badge = " | ".join(pending_by_tag[tag])
            notes.append(f"9. Data Audit: {badge}")
        elif tag in cleared_by_tag:
            badge = "CLEARED"
            notes.append("9. Data Audit: CLEARED")
        if row["status_clean"] in ("Slaughtered", "Sold") and (
            row["sp_raw_is_null"] or pd.isna(row["sale_dt"])
        ):
            if badge == "Clean":
                badge = "PENDING_EXIT_INFO"
            notes.append(f"CRITICAL: {row['status_clean']} missing sale info")
        if not notes:
            notes.append("Clean")
        return badge, " | ".join(notes)

    flags = df.apply(_audit_flag, axis=1)
    df["audit_status_flag"] = [x[0] for x in flags]
    df["audit_notes"] = [x[1] for x in flags]
    return df, pending_by_tag, ""
