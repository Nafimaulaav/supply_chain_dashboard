import pandas as pd
import plotly.express as px
import streamlit as st

import config
from database.connection import run_query
from utils.charts import bar_gradasi, gradasi, rapikan
from utils.helpers import BULAN, fmt_int, fmt_pct, label_bulan, per_n
from utils.style import apply_style, kpi_card

st.set_page_config(page_title="Pengembalian Barang", layout="wide")
apply_style()

WARNA = config.THEME["pengembalian"]

BUKAN_RETUR = "Bukan retur"
LABEL_ALASAN = {
    "defective": "Barang cacat",
    "not_as_described": "Tidak sesuai deskripsi",
    "late_delivery": "Pengiriman terlambat",
    "wrong_item": "Barang salah kirim",
    "changed_mind": "Berubah pikiran",
    "no_return": "Tanpa alasan tercatat",
    "UNKNOWN": "Tidak diketahui",
}
CACAT = ["Barang cacat", "Tidak sesuai deskripsi"]

# Warna alasan retur: dua alasan terkait kualitas barang (cacat / tidak sesuai) memakai merah lembut
# karena menjadi fokus analisis; alasan lain memakai gradasi teal (makin banyak = makin pekat).
WARNA_CACAT = {"Barang cacat": WARNA["defective"], "Tidak sesuai deskripsi": "#F0BDBD"}


def warna_alasan(urutan):
    """urutan: daftar alasan dari yang terbanyak ke tersedikit."""
    lain = [a for a in urutan if a not in WARNA_CACAT]
    peta = dict(zip(lain, gradasi(len(lain), WARNA["primary"], WARNA["dark"])))
    peta.update({a: WARNA_CACAT[a] for a in urutan if a in WARNA_CACAT})
    return peta


# ---------- Data (agregasi dilakukan di SQL) ----------
ringkasan = run_query("""
    SELECT d.year AS tahun, d.month AS bulan,
           COALESCE(p.category, 'Tidak diketahui') AS kategori,
           COALESCE(p.brand, 'Tidak diketahui') AS brand,
           COALESCE(p.supplier_name, 'Tidak diketahui') AS supplier,
           CASE WHEN f.is_returned = 1 THEN COALESCE(ds.return_reason, 'UNKNOWN')
                ELSE '__bukan_retur__' END AS alasan_asli,
           COUNT(*) AS transaksi,
           COALESCE(SUM(f.quantity), 0) AS kuantitas
    FROM fact_supply_chain_orders f
    LEFT JOIN dim_date d ON f.date_key = d.date_key
    LEFT JOIN dim_product_supply p ON f.product_key = p.product_key
    LEFT JOIN dim_delivery_status ds ON f.delivery_status_key = ds.delivery_status_key
    GROUP BY d.year, d.month, COALESCE(p.category, 'Tidak diketahui'), COALESCE(p.brand, 'Tidak diketahui'),
             COALESCE(p.supplier_name, 'Tidak diketahui'),
             CASE WHEN f.is_returned = 1 THEN COALESCE(ds.return_reason, 'UNKNOWN') ELSE '__bukan_retur__' END
""")

detail = run_query("""
    SELECT f.order_id_key AS id_pesanan, d.full_date AS tanggal, d.year AS tahun, d.month AS bulan,
           p.name AS produk,
           COALESCE(p.category, 'Tidak diketahui') AS kategori,
           COALESCE(p.brand, 'Tidak diketahui') AS brand,
           COALESCE(p.supplier_name, 'Tidak diketahui') AS supplier,
           COALESCE(ds.return_reason, 'UNKNOWN') AS alasan_asli,
           f.quantity AS jumlah, f.revenue_usd AS pendapatan_usd,
           f.refund_amount_usd AS refund_usd, f.return_lead_days AS lama_retur_hari,
           f.is_restocked AS masuk_stok_lagi
    FROM fact_supply_chain_orders f
    LEFT JOIN dim_date d ON f.date_key = d.date_key
    LEFT JOIN dim_product_supply p ON f.product_key = p.product_key
    LEFT JOIN dim_delivery_status ds ON f.delivery_status_key = ds.delivery_status_key
    WHERE f.is_returned = 1
    ORDER BY d.full_date DESC
    LIMIT 5000
""")

# ---------- Judul ----------
st.title("Bagaimana Kondisi Pengembalian Barang?")
st.caption("Menampilkan jumlah barang yang dikembalikan beserta alasan pengembaliannya.")

if ringkasan.empty:
    st.warning("Data belum tersedia. Periksa koneksi database.")
    st.stop()

ringkasan["alasan"] = ringkasan["alasan_asli"].map(
    lambda x: BUKAN_RETUR if x == "__bukan_retur__" else LABEL_ALASAN.get(x, x))
if not detail.empty:
    detail["alasan"] = detail["alasan_asli"].map(lambda x: LABEL_ALASAN.get(x, x))

# ---------- Filter ----------
st.sidebar.header("Filter Data")
opsi_tahun = sorted(ringkasan["tahun"].dropna().unique())
opsi_bulan = sorted(ringkasan["bulan"].dropna().unique())
opsi_kategori = sorted(ringkasan["kategori"].unique())
opsi_brand = sorted(ringkasan["brand"].unique())
opsi_supplier = sorted(ringkasan["supplier"].unique())
opsi_alasan = sorted(a for a in ringkasan["alasan"].unique() if a != BUKAN_RETUR)

f_tahun = st.sidebar.multiselect("Tahun", opsi_tahun, default=opsi_tahun)
f_bulan = st.sidebar.multiselect("Bulan", opsi_bulan, default=opsi_bulan,
                                 format_func=lambda b: BULAN.get(int(b), str(b)))
f_kategori = st.sidebar.multiselect("Kategori produk", opsi_kategori, default=opsi_kategori)
f_brand = st.sidebar.multiselect("Brand", opsi_brand, default=opsi_brand)
f_supplier = st.sidebar.multiselect("Supplier", opsi_supplier, default=opsi_supplier)
f_alasan = st.sidebar.multiselect("Alasan retur", opsi_alasan, default=opsi_alasan)

# Filter alasan hanya membatasi transaksi retur; transaksi non-retur tetap dihitung sebagai pembagi return rate.
data = ringkasan[ringkasan["tahun"].isin(f_tahun) & ringkasan["bulan"].isin(f_bulan)
                 & ringkasan["kategori"].isin(f_kategori) & ringkasan["brand"].isin(f_brand)
                 & ringkasan["supplier"].isin(f_supplier)
                 & ((ringkasan["alasan"] == BUKAN_RETUR) | ringkasan["alasan"].isin(f_alasan))]
if data.empty:
    st.warning("Tidak ada data untuk kombinasi filter yang dipilih.")
    st.stop()

retur = data[data["alasan"] != BUKAN_RETUR]

# ---------- Angka utama ----------
total_trx = int(data["transaksi"].sum())
n_retur = int(retur["transaksi"].sum())
rate = n_retur / total_trx * 100 if total_trx else 0
n_cacat = int(retur.loc[retur["alasan"].isin(CACAT), "transaksi"].sum())

k1, k2, k3, k4 = st.columns(4)
with k1:
    kpi_card(fmt_int(total_trx), "Total Transaksi", "Seluruh transaksi pada filter yang dipilih.", WARNA["primary"])
with k2:
    kpi_card(fmt_int(n_retur), "Transaksi yang Dikembalikan", "Transaksi dengan barang yang dikembalikan.",
             WARNA["secondary"])
with k3:
    kpi_card(fmt_pct(rate), "Tingkat Pengembalian",
             per_n(rate, "transaksi", "berakhir dengan pengembalian barang"),
             WARNA["primary"])
with k4:
    kpi_card(fmt_int(n_cacat), "Retur karena Barang Cacat atau Tidak Sesuai",
             "Pengembalian akibat barang cacat atau tidak sesuai deskripsi.", WARNA["defective"])

st.write("")

if n_retur == 0:
    st.info("Tidak ada transaksi retur pada data yang dipilih.")
    st.stop()

# ---------- Line chart bulanan ----------
total_bln = data.groupby(["tahun", "bulan"])["transaksi"].sum().rename("total")
retur_bln = retur.groupby(["tahun", "bulan"])["transaksi"].sum().rename("retur")
bulanan = pd.concat([total_bln, retur_bln], axis=1).fillna(0).reset_index().sort_values(["tahun", "bulan"])
bulanan["periode"] = [label_bulan(t, b) for t, b in zip(bulanan["tahun"], bulanan["bulan"])]
bulanan["persentase"] = bulanan["retur"] / bulanan["total"] * 100
urutan = list(bulanan["periode"])

fig = px.line(bulanan, x="periode", y="retur", markers=True, color_discrete_sequence=[WARNA["secondary"]],
              custom_data=["persentase", "total"], category_orders={"periode": urutan})
fig.update_traces(hovertemplate="%{x}<br>Retur: %{y:,} transaksi<br>Tingkat pengembalian: %{customdata[0]:.1f}%"
                                "<br>Total transaksi: %{customdata[1]:,}<extra></extra>")
st.plotly_chart(rapikan(fig, "Perkembangan Pengembalian Barang per Bulan", "Bulan", "Jumlah transaksi retur"))
st.caption("Menunjukkan naik turunnya jumlah transaksi yang dikembalikan dari bulan ke bulan.")

# ---------- Donut alasan + kategori ----------
per_alasan = retur.groupby("alasan")["transaksi"].sum().sort_values(ascending=False).reset_index()


def retur_per(kolom):
    total = data.groupby(kolom)["transaksi"].sum()
    r = retur.groupby(kolom)["transaksi"].sum().reindex(total.index, fill_value=0)
    t = pd.DataFrame({"retur": r, "total": total}).reset_index()
    t["persentase"] = t["retur"] / t["total"] * 100
    return t


g1, g2 = st.columns(2)
with g1:
    fig = px.pie(per_alasan, names="alasan", values="transaksi", hole=0.55, color="alasan",
                 color_discrete_map=warna_alasan(list(per_alasan["alasan"])),
                 category_orders={"alasan": list(per_alasan["alasan"])})
    fig.update_traces(hovertemplate="%{label}<br>%{value:,} transaksi (%{percent})<extra></extra>",
                      textinfo="percent", marker_line_color="#FFFFFF", marker_line_width=2, sort=False)
    st.plotly_chart(rapikan(fig, "Alasan Pengembalian Barang", "", "", legenda=True))
    st.caption("Menunjukkan porsi tiap alasan dari seluruh transaksi yang dikembalikan.")

per_kategori = retur_per("kategori")
with g2:
    d = per_kategori.sort_values("retur")
    fig = bar_gradasi(d, "retur", "kategori", WARNA["primary"], WARNA["dark"],
                      custom_data=["persentase", "total"])
    fig.update_traces(hovertemplate="%{y}<br>Retur: %{x:,} transaksi<br>Tingkat pengembalian: "
                                    "%{customdata[0]:.1f}%<extra></extra>",
                      texttemplate="%{customdata[0]:.1f}%", textposition="inside", insidetextanchor="end")
    st.plotly_chart(rapikan(fig, "Pengembalian Berdasarkan Kategori", "Jumlah transaksi retur", "Kategori produk"))
    st.caption("Menunjukkan kategori produk dengan transaksi retur terbanyak.")

# ---------- Brand + supplier ----------
per_brand = retur_per("brand")
per_supplier = retur_per("supplier")
h1, h2 = st.columns(2)
with h1:
    d = per_brand.nlargest(10, "retur").sort_values("retur")
    fig = bar_gradasi(d, "retur", "brand", WARNA["primary"], WARNA["dark"],
                      custom_data=["persentase", "total"])
    fig.update_traces(hovertemplate="%{y}<br>Retur: %{x:,} transaksi<br>Tingkat pengembalian: "
                                    "%{customdata[0]:.1f}%<extra></extra>",
                      texttemplate="%{customdata[0]:.1f}%", textposition="inside", insidetextanchor="end")
    st.plotly_chart(rapikan(fig, "Pengembalian Berdasarkan Brand", "Jumlah transaksi retur", "Brand"))
    st.caption("Menampilkan sampai 10 brand dengan transaksi retur terbanyak.")
with h2:
    d = per_supplier.nlargest(10, "retur").sort_values("retur")
    fig = bar_gradasi(d, "retur", "supplier", WARNA["primary"], WARNA["dark"],
                      custom_data=["persentase", "total"])
    fig.update_traces(hovertemplate="%{y}<br>Retur: %{x:,} transaksi<br>Tingkat pengembalian: "
                                    "%{customdata[0]:.1f}%<extra></extra>",
                      texttemplate="%{customdata[0]:.1f}%", textposition="inside", insidetextanchor="end")
    st.plotly_chart(rapikan(fig, "Pengembalian Berdasarkan Supplier", "Jumlah transaksi retur", "Supplier"))
    st.caption("Menampilkan sampai 10 supplier dengan transaksi retur terbanyak.")

# ---------- Insight (mengikuti filter) ----------
st.subheader("Apa Artinya?")
st.info(f"Dari {fmt_int(total_trx)} transaksi, {fmt_int(n_retur)} ({fmt_pct(rate)}) berakhir dengan pengembalian barang.")

if len(per_alasan) > 1 and per_alasan["transaksi"].iloc[0] != per_alasan["transaksi"].iloc[1]:
    st.info(f"Alasan pengembalian yang paling sering muncul adalah **{per_alasan['alasan'].iloc[0]}** "
            f"({fmt_pct(per_alasan['transaksi'].iloc[0] / n_retur * 100)} dari seluruh retur). "
            "Alasan ini dapat menjadi bahan evaluasi kualitas produk dan pelayanan.")

if n_cacat > 0:
    st.info(f"Sekitar {fmt_pct(n_cacat / n_retur * 100)} retur disebabkan barang cacat atau tidak sesuai deskripsi, "
            "sehingga kualitas barang dan kesesuaian informasi produk perlu diperhatikan.")

for judul, t, kolom in [("Kategori", per_kategori, "kategori"), ("Supplier", per_supplier, "supplier")]:
    if len(t) > 1 and t["retur"].nunique() > 1:
        top = t.loc[t["retur"].idxmax()]
        st.info(f"{judul} dengan retur terbanyak adalah **{top[kolom]}** "
                f"({fmt_int(top['retur'])} transaksi, tingkat pengembalian {fmt_pct(top['persentase'])}).")

# ---------- Tabel detail ----------
st.subheader("Detail Transaksi yang Dikembalikan")
if detail.empty:
    st.info("Detail transaksi retur belum tersedia.")
else:
    tabel = detail[detail["tahun"].isin(f_tahun) & detail["bulan"].isin(f_bulan)
                   & detail["kategori"].isin(f_kategori) & detail["brand"].isin(f_brand)
                   & detail["supplier"].isin(f_supplier) & detail["alasan"].isin(f_alasan)].copy()
    tabel["masuk_stok_lagi"] = tabel["masuk_stok_lagi"].map({1: "Ya", 0: "Tidak"})
    tabel = tabel.drop(columns=["tahun", "bulan", "alasan_asli"])
    tabel = tabel[["id_pesanan", "tanggal", "produk", "kategori", "brand", "supplier", "alasan", "jumlah",
                   "pendapatan_usd", "refund_usd", "lama_retur_hari", "masuk_stok_lagi"]]
    st.dataframe(tabel, hide_index=True, column_config={
        "id_pesanan": "ID Pesanan", "tanggal": "Tanggal", "produk": "Produk", "kategori": "Kategori",
        "brand": "Brand", "supplier": "Supplier", "alasan": "Alasan Retur", "jumlah": "Jumlah Barang",
        "pendapatan_usd": st.column_config.NumberColumn("Nilai Pesanan (USD)", format="$%.2f"),
        "refund_usd": st.column_config.NumberColumn("Nilai Refund (USD)", format="$%.2f"),
        "lama_retur_hari": "Lama Proses Retur (hari)", "masuk_stok_lagi": "Masuk Stok Kembali"})
    st.caption("Menampilkan sampai 5.000 transaksi retur terbaru sesuai filter.")

# ---------- Periode & catatan ----------
st.caption(f"Periode data: {urutan[0]} – {urutan[-1]}.")