import plotly.express as px
import streamlit as st

import config
from database.connection import run_query
from utils.charts import bar_gradasi, rapikan
from utils.helpers import BULAN, fmt_int, fmt_pct, label_bulan, per_n
from utils.style import apply_style, kpi_card

st.set_page_config(page_title="Keterlambatan Pengiriman", layout="wide")
apply_style()

WARNA = config.THEME["pengiriman"]

FROM_JOIN = """
FROM fact_supply_chain_orders f
LEFT JOIN dim_date d ON f.date_key = d.date_key
LEFT JOIN dim_customer c ON f.customer_key = c.customer_key
LEFT JOIN dim_product_supply p ON f.product_key = p.product_key
LEFT JOIN dim_delivery_status ds ON f.delivery_status_key = ds.delivery_status_key
"""

# ---------- Data (agregasi dilakukan di SQL) ----------
ringkasan = run_query(f"""
    SELECT d.year AS tahun, d.month AS bulan,
           COALESCE(c.country, 'Tidak diketahui') AS negara,
           COALESCE(p.warehouse_location, 'Tidak diketahui') AS gudang,
           COUNT(*) AS total_transaksi,
           SUM(CASE WHEN ds.return_reason = 'late_delivery' THEN 1 ELSE 0 END) AS keluhan
    {FROM_JOIN}
    GROUP BY d.year, d.month, COALESCE(c.country, 'Tidak diketahui'),
             COALESCE(p.warehouse_location, 'Tidak diketahui')
""")

detail = run_query(f"""
    SELECT f.order_id_key AS id_pesanan, d.full_date AS tanggal,
           d.year AS tahun, d.month AS bulan,
           COALESCE(c.country, 'Tidak diketahui') AS negara,
           COALESCE(p.warehouse_location, 'Tidak diketahui') AS gudang,
           p.name AS produk, p.category AS kategori,
           f.quantity AS jumlah, f.revenue_usd AS pendapatan_usd
    {FROM_JOIN}
    WHERE ds.return_reason = 'late_delivery'
    ORDER BY d.full_date DESC
""")

# ---------- Judul ----------
st.title("Bagaimana Kondisi Pengiriman?")
st.caption("Menampilkan jumlah pesanan yang mendapatkan keluhan karena keterlambatan pengiriman.")

if ringkasan.empty:
    st.warning("Data belum tersedia. Periksa koneksi database.")
    st.stop()

# ---------- Filter ----------
st.sidebar.header("Filter Data")
opsi_tahun = sorted(ringkasan["tahun"].dropna().unique())
opsi_bulan = sorted(ringkasan["bulan"].dropna().unique())
opsi_negara = sorted(ringkasan["negara"].unique())
opsi_gudang = sorted(ringkasan["gudang"].unique())

f_tahun = st.sidebar.multiselect("Tahun", opsi_tahun, default=opsi_tahun)
f_bulan = st.sidebar.multiselect("Bulan", opsi_bulan, default=opsi_bulan,
                                 format_func=lambda b: BULAN.get(int(b), str(b)))
f_negara = st.sidebar.multiselect("Negara", opsi_negara, default=opsi_negara)
f_gudang = st.sidebar.multiselect("Lokasi gudang", opsi_gudang, default=opsi_gudang)


def terapkan(df):
    return df[df["tahun"].isin(f_tahun) & df["bulan"].isin(f_bulan)
              & df["negara"].isin(f_negara) & df["gudang"].isin(f_gudang)]


data = terapkan(ringkasan)
if data.empty:
    st.warning("Tidak ada data untuk kombinasi filter yang dipilih.")
    st.stop()

# ---------- Angka utama ----------
total = int(data["total_transaksi"].sum())
keluhan = int(data["keluhan"].sum())
persen = keluhan / total * 100 if total else 0
per_negara = data.groupby("negara")["keluhan"].sum().sort_values(ascending=False)
negara_top = per_negara.index[0]

k1, k2, k3, k4 = st.columns(4)
with k1:
    kpi_card(fmt_int(total), "Total Pesanan", "Seluruh pesanan pada filter yang dipilih.", WARNA["primary"])
with k2:
    kpi_card(fmt_int(keluhan), "Pesanan dengan Keluhan Keterlambatan",
             "Pesanan yang dikembalikan karena terlambat.", WARNA["secondary"])
with k3:
    kpi_card(fmt_pct(persen), "Persentase Keluhan Keterlambatan",
             per_n(persen, "pesanan", "mengalami keluhan keterlambatan"),
             WARNA["secondary"])
with k4:
    kpi_card(negara_top if keluhan else "-", "Wilayah dengan Keluhan Tertinggi",
             f"{fmt_int(per_negara.iloc[0])} keluhan." if keluhan else "Tidak ada keluhan.",
             WARNA["primary"])

st.write("")

# ---------- Grafik utama: perkembangan bulanan ----------
bulanan = (data.groupby(["tahun", "bulan"], as_index=False)[["total_transaksi", "keluhan"]].sum()
           .sort_values(["tahun", "bulan"]))
bulanan["periode"] = [label_bulan(t, b) for t, b in zip(bulanan["tahun"], bulanan["bulan"])]
bulanan["persentase"] = bulanan["keluhan"] / bulanan["total_transaksi"] * 100

fig = px.line(bulanan, x="periode", y="keluhan", markers=True,
              color_discrete_sequence=[WARNA["secondary"]],
              custom_data=["persentase", "total_transaksi"],
              category_orders={"periode": list(bulanan["periode"])})
fig.update_traces(hovertemplate="%{x}<br>Keluhan: %{y:,} pesanan"
                                "<br>Persentase: %{customdata[0]:.1f}%"
                                "<br>Total pesanan: %{customdata[1]:,}<extra></extra>")
st.plotly_chart(rapikan(fig, "Perkembangan Keluhan Keterlambatan per Bulan",
                        "Bulan", "Jumlah pesanan dengan keluhan"))
st.caption("Menunjukkan naik turunnya jumlah pesanan yang dikeluhkan terlambat dari bulan ke bulan.")

# ---------- Grafik pendukung ----------
g1, g2 = st.columns(2)

with g1:
    d = per_negara.head(10).sort_values().reset_index()
    fig = bar_gradasi(d, "keluhan", "negara", WARNA["primary"], WARNA["secondary"])
    fig.update_traces(hovertemplate="%{y}<br>Keluhan: %{x:,} pesanan<extra></extra>")
    st.plotly_chart(rapikan(fig, "Negara dengan Keluhan Terbanyak", "Jumlah pesanan dengan keluhan", "Negara"))
    st.caption("Menampilkan sampai 10 negara dengan keluhan keterlambatan terbanyak.")

with g2:
    d = data.groupby("gudang")["keluhan"].sum().sort_values().reset_index()
    fig = bar_gradasi(d, "keluhan", "gudang", WARNA["primary"], WARNA["secondary"])
    fig.update_traces(hovertemplate="%{y}<br>Keluhan: %{x:,} pesanan<extra></extra>")
    st.plotly_chart(rapikan(fig, "Keluhan Berdasarkan Lokasi Gudang", "Jumlah pesanan dengan keluhan", "Lokasi gudang"))
    st.caption("Menampilkan gudang asal produk dari pesanan yang dikeluhkan terlambat.")

# ---------- Per kuartal & persentase per negara ----------
data = data.assign(kuartal=((data["bulan"].astype(int) - 1) // 3 + 1))
kuartalan = (data.groupby(["tahun", "kuartal"], as_index=False)[["total_transaksi", "keluhan"]].sum()
             .sort_values(["tahun", "kuartal"]))
kuartalan["periode"] = [f"Q{int(q)} {int(t)}" for t, q in zip(kuartalan["tahun"], kuartalan["kuartal"])]
kuartalan["persentase"] = kuartalan["keluhan"] / kuartalan["total_transaksi"] * 100

tabel_negara = data.groupby("negara", as_index=False)[["total_transaksi", "keluhan"]].sum()
tabel_negara["persentase"] = tabel_negara["keluhan"] / tabel_negara["total_transaksi"] * 100
# Negara dengan pesanan sangat sedikit tidak diperingkat agar persentasenya tidak menyesatkan.
MIN_PESANAN = 100
negara_layak = tabel_negara[tabel_negara["total_transaksi"] >= MIN_PESANAN]

q1, q2 = st.columns(2)
with q1:
    fig = bar_gradasi(kuartalan, "keluhan", "periode", WARNA["primary"], WARNA["secondary"],
                      horizontal=False, custom_data=["persentase", "total_transaksi"])
    fig.update_traces(hovertemplate="%{x}<br>Keluhan: %{y:,} pesanan"
                                    "<br>Persentase: %{customdata[0]:.2f}%"
                                    "<br>Total pesanan: %{customdata[1]:,}<extra></extra>")
    fig.update_xaxes(categoryorder="array", categoryarray=list(kuartalan["periode"]))
    st.plotly_chart(rapikan(fig, "Keluhan Keterlambatan per Kuartal", "Kuartal", "Jumlah pesanan dengan keluhan"))
    st.caption("Ringkasan per tiga bulan (Q1 = Januari–Maret) untuk evaluasi triwulanan.")

with q2:
    d = negara_layak.sort_values("persentase").tail(10)
    fig = bar_gradasi(d, "persentase", "negara", WARNA["primary"], WARNA["secondary"],
                      custom_data=["keluhan", "total_transaksi"])
    fig.update_traces(hovertemplate="%{y}<br>Persentase keluhan: %{x:.2f}%"
                                    "<br>%{customdata[0]:,} dari %{customdata[1]:,} pesanan<extra></extra>")
    st.plotly_chart(rapikan(fig, "Persentase Keluhan Berdasarkan Negara", "Persentase keluhan (%)", "Negara"))
    st.caption(f"Perbandingan yang adil antar negara: keluhan dibagi total pesanan negara itu "
               f"(hanya negara dengan minimal {MIN_PESANAN} pesanan).")

# ---------- Insight (mengikuti filter) ----------
st.subheader("Apa Artinya?")
if keluhan == 0:
    st.info("Tidak ada keluhan keterlambatan pada data yang dipilih.")
else:
    bulan_top = bulanan.loc[bulanan["keluhan"].idxmax()]
    if len(per_negara) > 1 and per_negara.iloc[0] == per_negara.iloc[1]:
        st.info("Beberapa wilayah memiliki jumlah keluhan yang sama tertinggi, "
                "sehingga belum ada satu wilayah yang paling menonjol.")
    else:
        share = per_negara.iloc[0] / keluhan * 100
        st.info(f"Wilayah dengan keluhan terbanyak adalah **{negara_top}**, yaitu "
                f"{fmt_int(per_negara.iloc[0])} pesanan ({fmt_pct(share)} dari seluruh keluhan). "
                "Wilayah ini perlu mendapat perhatian dalam evaluasi proses distribusi.")
    st.info(f"Keluhan paling banyak terjadi pada **{bulan_top['periode']}**, "
            f"sebanyak {fmt_int(bulan_top['keluhan'])} pesanan.")

    if len(per_negara) >= 3:
        top3 = per_negara.head(3)
        st.info(f"Tiga wilayah teratas ({', '.join(top3.index)}) menyumbang "
                f"{fmt_pct(top3.sum() / keluhan * 100)} dari seluruh keluhan.")

    if len(negara_layak) > 1 and negara_layak["persentase"].nunique() > 1:
        t = negara_layak.loc[negara_layak["persentase"].idxmax()]
        if t["negara"] == negara_top:
            st.info(f"**{negara_top}** juga memiliki persentase keluhan tertinggi "
                    f"({fmt_pct(t['persentase'], 2)} dari {fmt_int(t['total_transaksi'])} pesanan), "
                    "sehingga tingginya keluhan bukan semata karena jumlah pesanannya besar.")
        else:
            st.info(f"Jika dibandingkan dengan jumlah pesanan, persentase keluhan tertinggi ada di "
                    f"**{t['negara']}** ({fmt_pct(t['persentase'], 2)}), berbeda dari wilayah dengan "
                    f"keluhan terbanyak ({negara_top}). Keduanya perlu dilihat bersama.")

    per_gudang = data.groupby("gudang")["keluhan"].sum().sort_values(ascending=False)
    if len(per_gudang) > 1 and per_gudang.iloc[-1] > 0:
        rasio = per_gudang.iloc[0] / per_gudang.iloc[-1]
        if rasio < 1.5:
            st.info("Keluhan tersebar cukup merata di seluruh lokasi gudang "
                    f"(tertinggi {per_gudang.index[0]}), sehingga belum ada satu gudang yang menonjol.")
        else:
            st.info(f"Gudang **{per_gudang.index[0]}** memiliki keluhan terbanyak, sekitar "
                    f"{rasio:.1f} kali gudang **{per_gudang.index[-1]}**. Gudang ini perlu mendapat perhatian.")

    if len(kuartalan) > 1 and kuartalan["keluhan"].nunique() > 1:
        kq = kuartalan.loc[kuartalan["keluhan"].idxmax()]
        st.info(f"Kuartal dengan keluhan terbanyak adalah **{kq['periode']}** "
                f"({fmt_int(kq['keluhan'])} pesanan), dapat menjadi acuan evaluasi distribusi triwulanan.")

# ---------- Tabel detail ----------
st.subheader("Daftar Pesanan dengan Keluhan Keterlambatan")
tabel = terapkan(detail).drop(columns=["tahun", "bulan"])
st.dataframe(tabel, hide_index=True, column_config={
    "id_pesanan": "ID Pesanan", "tanggal": "Tanggal", "negara": "Negara",
    "gudang": "Lokasi Gudang", "produk": "Produk", "kategori": "Kategori",
    "jumlah": "Jumlah Barang",
    "pendapatan_usd": st.column_config.NumberColumn("Nilai Pesanan (USD)", format="$%.2f"),
})

# ---------- Periode & catatan ----------
st.caption(f"Periode data: {bulanan['periode'].iloc[0]} – {bulanan['periode'].iloc[-1]}.")