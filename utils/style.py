"""Gaya tampilan bersama (tema terang, kartu, warna teks)."""
import streamlit as st
import config


def apply_style():
    st.markdown(f"""
    <style>
      .stApp {{ background-color: {config.COLOR_BG}; color: {config.COLOR_TEXT}; }}
      h1, h2, h3 {{ color: {config.COLOR_TEXT}; }}
      .kpi-card {{ background:{config.COLOR_CARD}; border:1px solid {config.COLOR_BORDER};
                   border-radius:12px; padding:16px 18px; }}
      .kpi-value {{ font-size:2rem; font-weight:700; color:{config.COLOR_TEXT}; }}
      .kpi-label {{ font-weight:600; color:{config.COLOR_TEXT}; }}
      .kpi-note  {{ font-size:.85rem; color:{config.COLOR_TEXT_SECONDARY}; }}
    </style>""", unsafe_allow_html=True)


def kpi_card(value: str, label: str, note: str = "", color: str = "#A9C7E8"):
    st.markdown(
        f"<div class='kpi-card' style='border-left:6px solid {color}'>"
        f"<div class='kpi-value'>{value}</div>"
        f"<div class='kpi-label'>{label}</div>"
        f"<div class='kpi-note'>{note}</div></div>",
        unsafe_allow_html=True,
    )
