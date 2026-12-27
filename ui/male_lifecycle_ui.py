from __future__ import annotations

from datetime import date
import pandas as pd
import streamlit as st

from services import male_lifecycle_service as msvc

try:
    from translations import t as _shared_t
except Exception:
    _shared_t = None


def is_ar() -> bool:
    return st.session_state.get("language", "English") == "العربية (Arabic)"


def tr(en: str, ar: str) -> str:
    if callable(_shared_t):
        try:
            out = _shared_t(en)
            if isinstance(out, str) and out.strip():
                return out
        except Exception:
            pass
    return ar if is_ar() else en


def safe_col(df: pd.DataFrame, col: str, default=None) -> pd.Series:
    if df is None or df.empty:
        return pd.Series([], dtype="object")
    if col in df.columns:
        return df[col]
    return pd.Series([default] * len(df), index=df.index)


@st.cache_data(ttl=120, show_spinner=False)
def load_male_lifecycle_df() -> pd.DataFrame:
    return msvc._read_df(
        "SELECT * FROM public.view_male_lifecycle_tracker ORDER BY tag_no"
    )


def clear_male_caches() -> None:
    try:
        load_male_lifecycle_df.clear()
    except Exception:
        pass
    try:
        st.cache_data.clear()
    except Exception:
        pass
