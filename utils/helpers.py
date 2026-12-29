"""Fungsi bantu bersama: pembacaan CSV aman, nama bulan, dan format angka."""
from pathlib import Path

import pandas as pd
import streamlit as st

BULAN = {1: "Januari", 2: "Februari", 3: "Maret", 4: "April", 5: "Mei", 6: "Juni",
         7: "Juli", 8: "Agustus", 9: "September", 10: "Oktober", 11: "November", 12: "Desember"}


@st.cache_data(show_spinner=False)
def read_csv_safe(path: str) -> pd.DataFrame:
    """Baca CSV tanpa crash jika file tidak ditemukan. File asli tidak pernah diubah."""
    p = Path(path)
    if not p.exists():
        st.warning(f"File data '{p.name}' tidak ditemukan.")
        return pd.DataFrame()
    return pd.read_csv(p)


def label_bulan(tahun, bulan) -> str:
    return f"{BULAN[int(bulan)]} {int(tahun)}"


def fmt_int(n) -> str:
    return f"{int(round(n)):,}".replace(",", ".")


def fmt_pct(x, digits: int = 1) -> str:
    return f"{x:.{digits}f}%".replace(".", ",")


def desimal(x, digit: int = 3) -> str:
    return f"{x:.{digit}f}".replace(".", ",")

def per_n(persen, objek, kejadian) -> str:
    """Kalimat 'dari setiap N ..., sekitar K ...' dengan N menyesuaikan besar persentase,
    agar persentase kecil (mis. 0,7%) tidak dibulatkan menjadi 1 dari 100."""
    for n in (100, 1000, 10000):
        k = persen / 100 * n
        if k >= 5 or n == 10000:
            return f"Dari setiap {fmt_int(n)} {objek}, sekitar {fmt_int(k)} {kejadian}."

def per_n(persen, objek, kejadian) -> str:
    """Kalimat 'dari setiap N ..., sekitar K ...' dengan N menyesuaikan besar persentase,
    agar persentase kecil (mis. 0,7%) tidak dibulatkan menjadi 1 dari 100."""
    for n in (100, 1000, 10000):
        k = persen / 100 * n
        if k >= 5 or n == 10000:
            return f"Dari setiap {fmt_int(n)} {objek}, sekitar {fmt_int(k)} {kejadian}."