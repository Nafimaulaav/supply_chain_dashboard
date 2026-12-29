"""Koneksi data (read-only): MySQL bila aktif, atau salinan lokal SQLite bila MySQL tidak tersedia."""
from decimal import Decimal

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

import config


def _engine_mysql():
    url = URL.create(
        "mysql+pymysql",
        username=config.DB_USER,
        password=config.DB_PASSWORD,
        host=config.DB_HOST,
        port=int(config.DB_PORT),
        database=config.DB_NAME,
    )
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})


def _engine_sqlite():
    return create_engine(f"sqlite:///{config.SQLITE_PATH.as_posix()}",
                         connect_args={"check_same_thread": False})


def _coba(buat_engine, query_uji):
    """Kembalikan engine jika bisa terhubung dan query uji berhasil, jika tidak None."""
    try:
        engine = buat_engine()
        with engine.connect() as conn:
            conn.execute(text(query_uji))
        return engine
    except Exception:
        return None


@st.cache_resource(ttl=300, show_spinner=False)
def _pilih_sumber():
    """Pilih sumber data sesuai DB_MODE. Hasil di-cache 5 menit."""
    if config.DB_MODE in ("auto", "mysql"):
        engine = _coba(_engine_mysql, "SELECT 1")
        if engine is not None:
            return engine, "MySQL"
    if config.DB_MODE in ("auto", "sqlite") and config.SQLITE_PATH.exists():
        engine = _coba(_engine_sqlite, "SELECT 1 FROM fact_supply_chain_orders LIMIT 1")
        if engine is not None:
            return engine, "Salinan lokal (SQLite)"
    return None, None


def get_engine():
    return _pilih_sumber()[0]


def sumber_data() -> str:
    """Nama sumber data yang sedang dipakai (untuk ditampilkan ke pengguna)."""
    return _pilih_sumber()[1] or "-"


def normalisasi(df: pd.DataFrame) -> pd.DataFrame:
    """MySQL mengembalikan SUM/AVG sebagai Decimal; ubah ke angka biasa agar aman untuk grafik."""
    for col in df.columns:
        if df[col].dtype == object and df[col].map(lambda v: isinstance(v, Decimal)).any():
            df[col] = pd.to_numeric(df[col].astype(float), errors="coerce")
    return df


@st.cache_data(ttl=600, show_spinner=False)
def run_query(sql: str, params: dict | None = None) -> pd.DataFrame:
    """Jalankan query SELECT. Mengembalikan DataFrame kosong jika gagal."""
    engine = get_engine()
    if engine is None:
        st.error("Data belum dapat dimuat. Aktifkan MySQL, atau buat salinan lokal dengan perintah "
                 "`python -m database.export_to_sqlite`.")
        return pd.DataFrame()
    try:
        with engine.connect() as conn:
            return normalisasi(pd.read_sql(text(sql), conn, params=params))
    except Exception:
        st.error("Data belum dapat dimuat. Pastikan sumber data aktif dan strukturnya benar.")
        return pd.DataFrame()


def check_connection() -> bool:
    return get_engine() is not None