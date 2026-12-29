import pandas as pd
import plotly.express as px
import streamlit as st

import config
from database.connection import check_connection, run_query, sumber_data
from utils.charts import rapikan
from utils.helpers import fmt_int, fmt_pct, label_bulan, per_n, read_csv_safe
from utils.style import apply_style, kpi_card

st.set_page_config(page_title="Ringkasan Supply Chain", layout="wide")
apply_style()

st.title("Ringkasan Kondisi Supply Chain")
st.caption("Gambaran umum indikator utama rantai pasok.")

if not check_connection():
    st.error("Belum terhubung ke sumber data. Aktifkan MySQL dan periksa file .env, atau buat salinan lokal "
             "dengan perintah `python -m database.export_to_sqlite` (cukup sekali, saat MySQL aktif).")
    st.stop()
st.sidebar.caption(f"Sumber data: {sumber_data()}")

FROM_JOIN = """
FROM fact_supply_chain_orders f
LEFT JOIN dim_date d ON f.date_key = d.date_key
LEFT JOIN dim_customer c ON f.customer_key = c.customer_key
LEFT JOIN dim_delivery_status ds ON f.delivery_status_key = ds.delivery_status_key
"""

# ---------- Data historis (MySQL) ----------
bulanan = run_query(f"""
    SELECT d.year AS tahun, d.month AS bulan, COUNT(*) AS transaksi,
           SUM(CASE WHEN ds.return_reason = 'late_delivery' THEN 1 ELSE 0 END) AS keluhan,
           SUM(CASE WHEN f.is_returned = 1 THEN 1 ELSE 0 END) AS retur,
           COALESCE(SUM(f.quantity), 0) AS kuantitas,
           COALESCE(SUM(CASE WHEN ds.order_status = 'completed' THEN f.quantity ELSE 0 END), 0) AS kuantitas_selesai
    {FROM_JOIN}
    GROUP BY d.year, d.month
""")
if bulanan.empty:
    st.warning("Data penjualan dan pengiriman belum tersedia.")
    st.stop()

bulanan = bulanan.dropna(subset=["tahun", "bulan"]).sort_values(["tahun", "bulan"])
bulanan["periode"] = [label_bulan(t, b) for t, b in zip(bulanan["tahun"], bulanan["bulan"])]
periode_hist = f"{bulanan['periode'].iloc[0]} – {bulanan['periode'].iloc[-1]}"

total_trx = int(bulanan["transaksi"].sum())
keluhan = int(bulanan["keluhan"].sum())
retur = int(bulanan["retur"].sum())
qty = int(bulanan["kuantitas"].sum())
qty_selesai = int(bulanan["kuantitas_selesai"].sum())
pct_keluhan = keluhan / total_trx * 100 if total_trx else 0
pct_selesai = qty_selesai / qty * 100 if qty else 0
pct_retur = retur / total_trx * 100 if total_trx else 0

# ---------- Data perkiraan & risiko (CSV) ----------
forecast = read_csv_safe(str(config.CSV_KPI3_HASIL))
prediksi = read_csv_safe(str(config.CSV_KPI4_PREDIKSI))

if not forecast.empty:
    forecast = forecast.copy()
    forecast["forecast_month"] = pd.to_datetime(forecast["forecast_month"])
    bln_fc = sorted(forecast["forecast_month"].unique())
    periode_fc = f"{label_bulan(bln_fc[0].year, bln_fc[0].month)} – {label_bulan(bln_fc[-1].year, bln_fc[-1].month)}"
    total_fc = forecast["predicted_units_sold"].sum()

if not prediksi.empty:
    n_uji = len(prediksi)
    n_berisiko = int((prediksi["prediksi_risiko"] == 1).sum())
    n_waspada = int(((prediksi["prediksi_risiko"] == 0)
                     & (prediksi["probabilitas_risiko"] >= config.BATAS_WASPADA)).sum())


# ---------- Kartu ringkasan ----------
WARNA_P = config.THEME
c1, c2, c3 = st.columns(3)
with c1:
    kpi_card(fmt_pct(pct_keluhan), "Pesanan Mengalami Keluhan Keterlambatan",
             f"Dari setiap 100 pesanan, sekitar {per_n(pct_keluhan, "pesanan", "mengalami keluhan keterlambatan")}",
             WARNA_P["pengiriman"]["primary"])
    st.page_link("pages/1_Keterlambatan_Pengiriman.py", label="Lihat kondisi pengiriman →")
with c2:
    kpi_card(fmt_pct(pct_selesai), "Barang Berhasil Diselesaikan",
             f"Dari setiap 100 barang yang dipesan, sekitar {round(pct_selesai)} berhasil diselesaikan.",
             WARNA_P["penyelesaian"]["completed"])
    st.page_link("pages/2_Penyelesaian_Pesanan.py", label="Lihat penyelesaian pesanan →")
with c3:
    if not forecast.empty:
        kpi_card(fmt_int(total_fc), "Perkiraan Kebutuhan Produk (unit)",
                 f"Total perkiraan permintaan untuk {periode_fc}.", WARNA_P["permintaan"]["primary"])
    else:
        kpi_card("-", "Perkiraan Kebutuhan Produk", "Data perkiraan belum tersedia.", WARNA_P["permintaan"]["primary"])
    st.page_link("pages/3_Estimasi_Permintaan_Produk.py", label="Lihat perkiraan kebutuhan →")

st.write("")
c4, c5, _ = st.columns(3)
with c4:
    if not prediksi.empty:
        kpi_card(fmt_int(n_berisiko), "Pesanan Terindikasi Berisiko",
                 f"Dari {fmt_int(n_uji)} pesanan pada data pengujian model.", WARNA_P["risiko"]["tinggi"])
    else:
        kpi_card("-", "Pesanan Terindikasi Berisiko", "Data prediksi belum tersedia.", WARNA_P["risiko"]["tinggi"])
    st.page_link("pages/4_Risiko_Pesanan_Bermasalah.py", label="Lihat risiko pesanan →")
with c5:
    kpi_card(fmt_pct(pct_retur), "Tingkat Pengembalian Barang",
             f"Dari setiap 100 transaksi, sekitar {per_n(pct_retur, "transaksi", "berakhir dengan pengembalian barang")}",
             WARNA_P["pengembalian"]["primary"])
    st.page_link("pages/5_Pengembalian_Barang.py", label="Lihat pengembalian barang →")

st.write("")

# ---------- Grafik ringkasan perkembangan operasional ----------
tren = pd.DataFrame({
    "periode": bulanan["periode"],
    "Keluhan keterlambatan": bulanan["keluhan"] / bulanan["transaksi"] * 100,
    "Pengembalian barang": bulanan["retur"] / bulanan["transaksi"] * 100,
    "Penyelesaian pesanan": bulanan["kuantitas_selesai"] / bulanan["kuantitas"].where(bulanan["kuantitas"] > 0) * 100,
}).melt(id_vars="periode", var_name="indikator", value_name="persentase").dropna()

fig = px.line(tren, x="periode", y="persentase", color="indikator", markers=True,
              category_orders={"periode": list(bulanan["periode"])},
              color_discrete_map={"Keluhan keterlambatan": WARNA_P["pengiriman"]["secondary"],
                                  "Pengembalian barang": WARNA_P["pengembalian"]["secondary"],
                                  "Penyelesaian pesanan": WARNA_P["penyelesaian"]["completed"]})
fig.update_traces(hovertemplate="%{x}<br>%{fullData.name}: %{y:.1f}%<extra></extra>")
st.plotly_chart(rapikan(fig, "Perkembangan Operasional per Bulan", "Bulan", "Persentase (%)", legenda=True))
st.caption(f"Menunjukkan perkembangan tiga indikator historis dari bulan ke bulan ({periode_hist}). "
           "Keluhan dan pengembalian dihitung terhadap jumlah transaksi, penyelesaian terhadap jumlah barang.")

# ---------- Kondisi yang membutuhkan perhatian ----------
st.subheader("Kondisi yang Perlu Mendapat Perhatian")
perhatian = []

negara = run_query(f"""
    SELECT COALESCE(c.country, 'Tidak diketahui') AS negara,
           SUM(CASE WHEN ds.return_reason = 'late_delivery' THEN 1 ELSE 0 END) AS keluhan
    {FROM_JOIN}
    GROUP BY COALESCE(c.country, 'Tidak diketahui')
""")
if not negara.empty and negara["keluhan"].max() > 0 and negara["keluhan"].nunique() > 1:
    top = negara.loc[negara["keluhan"].idxmax()]
    perhatian.append(f"**Pengiriman:** keluhan keterlambatan paling banyak berasal dari **{top['negara']}** "
                     f"({fmt_int(top['keluhan'])} pesanan).")

belum = 100 - pct_selesai
if qty:
    perhatian.append(f"**Penyelesaian pesanan:** sekitar {fmt_pct(belum, 0)} barang yang dipesan belum "
                     "berhasil diselesaikan (dibatalkan, dikembalikan, atau status belum diketahui).")

if not forecast.empty:
    per_bln = forecast.groupby("forecast_month")["predicted_units_sold"].sum()
    if len(per_bln) > 1 and per_bln.nunique() > 1:
        t = per_bln.idxmax()
        perhatian.append(f"**Kebutuhan produk:** permintaan diperkirakan paling tinggi pada "
                         f"**{label_bulan(t.year, t.month)}** (sekitar {fmt_int(per_bln.max())} unit).")

if not prediksi.empty and n_berisiko > 0:
    teks = (f"**Risiko pesanan:** {fmt_int(n_berisiko)} dari {fmt_int(n_uji)} pesanan pada data uji "
            f"({fmt_pct(n_berisiko / n_uji * 100)}) ditandai berisiko")
    if n_waspada:
        teks += f", dan {fmt_int(n_waspada)} pesanan lain berstatus Waspada"
    perhatian.append(teks + ".")

alasan = run_query("""
    SELECT COALESCE(ds.return_reason, 'UNKNOWN') AS alasan, COUNT(*) AS jumlah
    FROM fact_supply_chain_orders f
    LEFT JOIN dim_delivery_status ds ON f.delivery_status_key = ds.delivery_status_key
    WHERE f.is_returned = 1
    GROUP BY COALESCE(ds.return_reason, 'UNKNOWN')
""")
LABEL = {"defective": "barang cacat", "not_as_described": "tidak sesuai deskripsi",
         "late_delivery": "pengiriman terlambat", "wrong_item": "barang salah kirim",
         "changed_mind": "berubah pikiran", "no_return": "tanpa alasan tercatat", "UNKNOWN": "tidak diketahui"}
if not alasan.empty and alasan["jumlah"].nunique() > 1:
    top = alasan.loc[alasan["jumlah"].idxmax()]
    perhatian.append(f"**Pengembalian barang:** alasan retur terbanyak adalah **{LABEL.get(top['alasan'], top['alasan'])}** "
                     f"({fmt_int(top['jumlah'])} transaksi).")

if perhatian:
    for p in perhatian:
        st.info(p)
else:
    st.info("Belum ada kondisi khusus yang dapat disimpulkan dari data yang tersedia.")
