import os
import psycopg2
import streamlit as st

st.set_page_config(page_title="Render Test", layout="wide")
st.title("Standalone Render Test")
conn_str = st.secrets.get("CONNECTION_STRING") or os.environ.get(
    "CONNECTION_STRING", ""
)
st.write("Has CONNECTION_STRING:", bool(conn_str))
if conn_str and st.button("Test DB"):
    with psycopg2.connect(conn_str) as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM public.herd;")
        result = cur.fetchone()
        if result is not None:
            st.success(f"Connected! Herd rows: {result[0]}")
