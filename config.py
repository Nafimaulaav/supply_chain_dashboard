"""Konfigurasi pusat: path file, kredensial database (dari .env), dan palet warna."""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# --- Database (jangan tulis password di kode) ---
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "dw_supply_chain")

# Sumber data: "auto" (MySQL bila aktif, jika tidak pakai salinan SQLite), "mysql", atau "sqlite"
DB_MODE = os.getenv("DB_MODE", "auto").strip().lower()

# --- Path model & data deployment (hanya dibaca, tidak pernah ditulis) ---
MODELS_DIR = BASE_DIR / "models"
DATA_DIR = BASE_DIR / "data"
SQLITE_PATH = DATA_DIR / "dw_supply_chain.db"   # salinan lokal data warehouse (dibuat oleh export_to_sqlite)

MODEL_KPI3 = MODELS_DIR / "model_kpi3_gradient_boosting.pkl"
MODEL_KPI4 = MODELS_DIR / "model_kpi4_random_forest.pkl"

CSV_KPI3_HASIL = DATA_DIR / "hasil_forecast_kpi3.csv"
CSV_KPI3_BULANAN = DATA_DIR / "forecast_bulanan_kpi3.csv"
CSV_KPI3_PRODUK = DATA_DIR / "forecast_produk_kpi3.csv"
CSV_KPI4_PREDIKSI = DATA_DIR / "hasil_prediksi_kpi4.csv"
CSV_KPI4_RISIKO = DATA_DIR / "risiko_kategori_brand_kpi4.csv"
CSV_KPI4_EVALUASI = DATA_DIR / "evaluasi_kpi4.csv"

# --- Warna umum (PRD 6.8) ---
COLOR_BG = "#F7F8FA"
COLOR_CARD = "#FFFFFF"
COLOR_TEXT = "#344054"
COLOR_TEXT_SECONDARY = "#8491A3"
COLOR_BORDER = "#E7EAF0"

# --- Identitas warna per halaman (PRD bagian 5) ---
# Prinsip: satu halaman = satu warna identitas. Perbedaan besar-kecilnya angka ditunjukkan dengan
# GRADASI warna itu (terang -> pekat), bukan dengan warna lain. Warna kedua hanya dipakai bila
# memang punya arti (mis. hijau/kuning/merah pada tingkat risiko, merah untuk barang cacat).
THEME = {
    "pengiriman": {"primary": "#A9C7E8", "secondary": "#547DA8", "accent": "#F3C58D"},
    "penyelesaian": {"primary": "#A8D5BA", "completed": "#8FC7A5", "dark": "#5FA67F",
                     "belum": "#CFE8D9", "cancelled": "#E9A6A6", "returned": "#F2D58A"},
    "permintaan": {"primary": "#C8B6E2", "secondary": "#8E79B8", "light": "#D9E1EB"},
    "risiko": {"aman": "#B7D9C4", "waspada": "#F4D58D", "tinggi": "#E9A6A6",
               "tinggi_terang": "#F5D0D0", "tinggi_gelap": "#CF7A7A",
               "oranye": "#F3C58D", "oranye_gelap": "#D79A4E"},
    "pengembalian": {"primary": "#A8DADC", "secondary": "#6FAEB0", "dark": "#3F8A8E",
                     "defective": "#E9A6A6", "other": "#F2D58A"},
}

# --- Aturan tampilan "Waspada" (halaman risiko & Overview) ---
# Pesanan yang dinilai AMAN oleh model, tetapi probabilitas risikonya >= batas ini.
# Ini hanya aturan visual dan TIDAK mengubah threshold asli model.
BATAS_WASPADA = 0.30