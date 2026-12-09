import streamlit as st

st.set_page_config(
    page_title="Hello Test",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
        [data-testid="stSidebar"],
        section[data-testid="stSidebar"],
        [data-testid="collapsedControl"] {
            display: none !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Hello World — Streamlit Render Check")
st.write("If you see this text, Streamlit renders cleanly on your screen.")
