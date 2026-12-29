import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import config
from utils.charts import bar_gradasi, rapikan
from utils.helpers import fmt_int, fmt_pct, read_csv_safe
from utils.style import apply_style, kpi_card

st.set_page_config(page_title="Risiko Pesanan Bermasalah", layout="wide")
apply_style()

WARNA = config.THEME["risiko"]
BATAS_WASPADA = config.BATAS_WASPADA

# Target model = backorder (is_backordered): terbukti dari rasio 17,0% pada data (17.007 dari 100.000)
# dan pada data uji (3.401 dari 20.000). Ini menggantikan "keterlambatan atau pembatalan" di PRD.
PENJELASAN = ("Menampilkan hasil identifikasi pesanan yang berpotensi tertunda atau belum dapat dipenuhi "
              "karena stok barang tidak mencukupi.")

# ---------- Data ----------
df = read_csv_safe(str(config.CSV_KPI4_PREDIKSI)).copy()

st.title("Pesanan Mana yang Berpotensi Bermasalah?")
st.caption(PENJELASAN)
st.caption("Pesanan \"bermasalah\" di halaman ini berarti pesanan yang berisiko tidak dapat langsung dipenuhi "
           "dan harus menunggu stok tersedia (pesanan yang belum dapat dipenuhi).")

if df.empty:
    st.warning("Data prediksi belum tersedia.")
    st.stop()

df["tingkat"] = np.select(
    [df["prediksi_risiko"] == 1, df["probabilitas_risiko"] >= BATAS_WASPADA],
    ["Risiko Tinggi", "Waspada"], default="Aman")

# ---------- Filter ----------
st.sidebar.header("Filter Data")
f_kategori = st.sidebar.multiselect("Kategori produk", sorted(df["category"].unique()),
                                    default=sorted(df["category"].unique()))
f_brand = st.sidebar.multiselect("Brand", sorted(df["brand"].unique()), default=sorted(df["brand"].unique()))
f_negara = st.sidebar.multiselect("Negara", sorted(df["country"].unique()), default=sorted(df["country"].unique()))
f_tingkat = st.sidebar.multiselect("Tingkat risiko", ["Aman", "Waspada", "Risiko Tinggi"],
                                   default=["Aman", "Waspada", "Risiko Tinggi"])

data = df[df["category"].isin(f_kategori) & df["brand"].isin(f_brand)
          & df["country"].isin(f_negara) & df["tingkat"].isin(f_tingkat)]
if data.empty:
    st.warning("Tidak ada data untuk kombinasi filter yang dipilih.")
    st.stop()

# ---------- Angka utama ----------
total = len(data)
berisiko = int((data["prediksi_risiko"] == 1).sum())
tidak_berisiko = total - berisiko
persen = berisiko / total * 100

k1, k2, k3, k4 = st.columns(4)
with k1:
    kpi_card(fmt_int(total), "Total Pesanan Dievaluasi", "Pesanan pada data pengujian sesuai filter.",
             WARNA["oranye"])
with k2:
    kpi_card(fmt_int(berisiko), "Pesanan Berisiko", "Pesanan yang ditandai model berpotensi bermasalah.",
             WARNA["tinggi"])
with k3:
    kpi_card(fmt_int(tidak_berisiko), "Pesanan Tidak Berisiko", "Pesanan yang dinilai model aman.",
             WARNA["aman"])
with k4:
    kpi_card(fmt_pct(persen), "Persentase Pesanan Berisiko",
             f"Dari setiap 100 pesanan, sekitar {round(persen)} ditandai berisiko.", WARNA["tinggi"])

st.write("")
jumlah = data["tingkat"].value_counts()
a1, a2, a3 = st.columns(3)
with a1:
    kpi_card(fmt_int(jumlah.get("Aman", 0)), "Aman", "Probabilitas risiko rendah.", WARNA["aman"])
with a2:
    kpi_card(fmt_int(jumlah.get("Waspada", 0)), "Waspada",
             "Dinilai aman, tetapi probabilitas risikonya mulai mendekati batas.", WARNA["waspada"])
with a3:
    kpi_card(fmt_int(jumlah.get("Risiko Tinggi", 0)), "Risiko Tinggi",
             "Ditandai berisiko oleh model.", WARNA["tinggi"])
st.caption(f"Tingkat \"Waspada\" adalah aturan tampilan tambahan (pesanan aman dengan probabilitas risiko "
           f"≥ {int(BATAS_WASPADA * 100)}%). Aturan ini tidak mengubah batas keputusan asli model.")

st.write("")

# ---------- Donut + risiko per kategori ----------
g1, g2 = st.columns(2)
with g1:
    d = pd.DataFrame({"kelompok": ["Berisiko", "Tidak berisiko"], "jumlah": [berisiko, tidak_berisiko]})
    fig = px.pie(d, names="kelompok", values="jumlah", hole=0.55, color="kelompok",
                 color_discrete_map={"Berisiko": WARNA["tinggi"], "Tidak berisiko": WARNA["aman"]})
    fig.update_traces(hovertemplate="%{label}<br>%{value:,} pesanan (%{percent})<extra></extra>",
                      textinfo="percent")
    st.plotly_chart(rapikan(fig, "Distribusi Pesanan Berisiko dan Tidak Berisiko", "", "", legenda=True))
    st.caption("Menunjukkan porsi pesanan yang ditandai berisiko dibandingkan yang tidak berisiko.")


def risiko_per(kolom):
    t = data.groupby(kolom).agg(total=("prediksi_risiko", "size"),
                                berisiko=("prediksi_risiko", "sum")).reset_index()
    t["persentase"] = t["berisiko"] / t["total"] * 100
    return t


per_kategori = risiko_per("category")
per_brand = risiko_per("brand")

with g2:
    d = per_kategori.sort_values("persentase")
    fig = bar_gradasi(d, "persentase", "category", WARNA["tinggi_terang"], WARNA["tinggi_gelap"],
                      custom_data=["berisiko", "total"])
    fig.update_traces(hovertemplate="%{y}<br>Risiko: %{x:.1f}%<br>%{customdata[0]:,} dari %{customdata[1]:,} "
                                    "pesanan<extra></extra>")
    st.plotly_chart(rapikan(fig, "Risiko Berdasarkan Kategori Produk", "Persentase pesanan berisiko (%)",
                            "Kategori produk"))
    st.caption("Menunjukkan persentase pesanan berisiko pada tiap kategori produk.")

# ---------- Brand + heatmap ----------
h1, h2 = st.columns(2)
with h1:
    d = per_brand.sort_values("persentase")
    fig = bar_gradasi(d, "persentase", "brand", WARNA["tinggi_terang"], WARNA["tinggi_gelap"],
                      custom_data=["berisiko", "total"])
    fig.update_traces(hovertemplate="%{y}<br>Risiko: %{x:.1f}%<br>%{customdata[0]:,} dari %{customdata[1]:,} "
                                    "pesanan<extra></extra>")
    st.plotly_chart(rapikan(fig, "Risiko Berdasarkan Brand", "Persentase pesanan berisiko (%)", "Brand",
                            tinggi=460))
    st.caption("Menunjukkan persentase pesanan berisiko pada tiap brand.")

with h2:
    pv = data.pivot_table(index="category", columns="country", values="prediksi_risiko", aggfunc="mean") * 100
    cnt = data.pivot_table(index="category", columns="country", values="prediksi_risiko", aggfunc="size")
    fig = go.Figure(go.Heatmap(
        z=pv.values, x=list(pv.columns), y=list(pv.index), customdata=cnt.values, zmin=0,
        colorscale=[[0, WARNA["tinggi_terang"]], [1, WARNA["tinggi_gelap"]]], colorbar=dict(title="% berisiko"),
        texttemplate="%{z:.0f}",
        hovertemplate="%{y} – %{x}<br>Risiko: %{z:.1f}%<br>Jumlah pesanan: %{customdata:,}<extra></extra>"))
    st.plotly_chart(rapikan(fig, "Risiko Berdasarkan Kategori dan Negara (%)", "Negara", "Kategori produk",
                            tinggi=460))
    st.caption("Warna lebih pekat berarti persentase pesanan berisiko lebih tinggi. Kotak kosong berarti tidak ada pesanan.")

# ---------- Stok vs reorder point ----------
if {"stock_units", "reorder_point"}.issubset(data.columns):
    s = data.groupby("category").agg(stok=("stock_units", "mean"),
                                     rop=("reorder_point", "mean")).reset_index()
    s = s.melt(id_vars="category", var_name="ukuran", value_name="rata_rata")
    s["ukuran"] = s["ukuran"].map({"stok": "Rata-rata stok", "rop": "Rata-rata titik pemesanan ulang"})
    fig = px.bar(s, x="category", y="rata_rata", color="ukuran", barmode="group",
                 color_discrete_map={"Rata-rata stok": WARNA["oranye"],
                                     "Rata-rata titik pemesanan ulang": WARNA["oranye_gelap"]})
    fig.update_traces(hovertemplate="%{x}<br>%{fullData.name}: %{y:.1f} unit<extra></extra>")
    st.plotly_chart(rapikan(fig, "Rata-rata Stok dan Titik Pemesanan Ulang per Kategori",
                            "Kategori produk", "Jumlah unit", legenda=True))
    st.caption("Titik pemesanan ulang adalah batas stok saat produk perlu dipesan kembali. "
               "Semakin dekat stok ke batas ini, semakin besar kemungkinan pesanan terhambat.")

# ---------- Insight (mengikuti filter) ----------
st.subheader("Apa Artinya?")
if berisiko == 0:
    st.info("Tidak ada pesanan yang ditandai berisiko pada data yang dipilih.")
else:
    st.info(f"Dari {fmt_int(total)} pesanan yang dievaluasi, {fmt_int(berisiko)} pesanan "
            f"({fmt_pct(persen)}) ditandai berisiko. Pesanan dengan indikasi risiko tinggi dapat menjadi "
            "prioritas pemeriksaan operasional.")

    for judul, tabel_risiko, kolom in [("Kategori produk", per_kategori, "category"), ("Negara", None, "country")]:
        t = tabel_risiko if tabel_risiko is not None else risiko_per(kolom)
        if len(t) > 1 and t["persentase"].nunique() > 1:
            top = t.loc[t["persentase"].idxmax()]
            st.info(f"{judul} dengan persentase risiko tertinggi adalah **{top[kolom]}** "
                    f"({fmt_pct(top['persentase'])} dari {fmt_int(top['total'])} pesanan).")

    if "is_below_rop" in data.columns:
        bagian = data.loc[data["prediksi_risiko"] == 1, "is_below_rop"].mean() * 100
        if bagian >= 80:
            st.info(f"Sekitar {fmt_pct(bagian, 0)} pesanan berisiko terjadi saat stok produk sudah di bawah "
                    "titik pemesanan ulang. Pemantauan stok yang lebih awal dapat membantu mengurangi risiko.")

    if jumlah.get("Waspada", 0) > 0:
        st.info(f"Ada {fmt_int(jumlah['Waspada'])} pesanan berstatus Waspada: dinilai aman oleh model, "
                "tetapi probabilitas risikonya sudah mendekati batas.")

# ---------- Tabel pesanan berisiko tertinggi ----------
st.subheader("Pesanan dengan Indikasi Risiko Tertinggi")
tabel = data.sort_values(["probabilitas_risiko", "stock_to_rop_ratio"], ascending=[False, True]).head(100)
tabel = tabel[["order_id_key", "category", "brand", "country", "quantity", "stock_units",
               "reorder_point", "supplier_lead_days", "probabilitas_risiko", "tingkat"]].copy()
tabel["probabilitas_risiko"] = tabel["probabilitas_risiko"] * 100
st.dataframe(tabel, hide_index=True, column_config={
    "order_id_key": "ID Pesanan", "category": "Kategori", "brand": "Brand", "country": "Negara",
    "quantity": "Jumlah Dipesan", "stock_units": "Stok Tersedia", "reorder_point": "Titik Pemesanan Ulang",
    "supplier_lead_days": "Waktu Pasokan (hari)",
    "probabilitas_risiko": st.column_config.NumberColumn("Kemungkinan Bermasalah", format="%.1f%%"),
    "tingkat": "Tingkat Risiko"})
st.caption("Menampilkan maksimal 100 pesanan dengan kemungkinan bermasalah tertinggi sesuai filter.")

