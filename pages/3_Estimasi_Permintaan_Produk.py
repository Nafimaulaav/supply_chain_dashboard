import pandas as pd
import plotly.express as px
import streamlit as st

import config
from database.connection import run_query
from utils.charts import bar_gradasi, rapikan
from utils.helpers import fmt_int, fmt_pct, label_bulan, read_csv_safe
from utils.style import apply_style, kpi_card

st.set_page_config(page_title="Estimasi Permintaan Produk", layout="wide")
apply_style()

WARNA = config.THEME["permintaan"]

# ---------- Data ----------
forecast = read_csv_safe(str(config.CSV_KPI3_HASIL)).copy()

st.title("Bagaimana Perkiraan Kebutuhan Produk?")
st.caption("Menampilkan perkiraan jumlah permintaan produk pada periode mendatang "
           "berdasarkan pola data yang tersedia.")

if forecast.empty:
    st.warning("Data perkiraan belum tersedia.")
    st.stop()

forecast["forecast_month"] = pd.to_datetime(forecast["forecast_month"])
forecast["periode"] = [label_bulan(t.year, t.month) for t in forecast["forecast_month"]]
urutan_periode = [label_bulan(t.year, t.month) for t in sorted(forecast["forecast_month"].unique())]

# Nama produk diambil dari MySQL (CSV hanya berisi product_key)
nama = run_query("SELECT product_key, product_id, name FROM dim_product_supply")
if not nama.empty:
    nama["produk"] = nama["name"].fillna("Produk") + " (" + nama["product_id"].fillna("-") + ")"
    forecast = forecast.merge(nama[["product_key", "produk"]], on="product_key", how="left")
else:
    forecast["produk"] = None
forecast["produk"] = forecast["produk"].fillna("Produk #" + forecast["product_key"].astype(str))

# ---------- Filter ----------
st.sidebar.header("Filter Data")
f_bulan = st.sidebar.multiselect("Bulan prediksi", urutan_periode, default=urutan_periode)
f_kategori = st.sidebar.multiselect("Kategori", sorted(forecast["category"].unique()),
                                    default=sorted(forecast["category"].unique()))
f_brand = st.sidebar.multiselect("Brand", sorted(forecast["brand"].unique()),
                                 default=sorted(forecast["brand"].unique()))
f_produk = st.sidebar.multiselect("Produk (kosongkan untuk semua produk)",
                                  sorted(forecast["produk"].unique()), default=[])

data = forecast[forecast["periode"].isin(f_bulan) & forecast["category"].isin(f_kategori)
                & forecast["brand"].isin(f_brand)]
if f_produk:
    data = data[data["produk"].isin(f_produk)]
if data.empty:
    st.warning("Tidak ada data untuk kombinasi filter yang dipilih.")
    st.stop()

periode_awal = urutan_periode[0]
periode_akhir = urutan_periode[-1]
st.markdown(f"**Periode perkiraan yang tersedia: {periode_awal} – {periode_akhir}.**")

# ---------- Angka utama ----------
per_bulan = (data.groupby(["forecast_month", "periode"], as_index=False)["predicted_units_sold"].sum()
             .sort_values("forecast_month"))
total = data["predicted_units_sold"].sum()
jumlah_produk = data["product_key"].nunique()
bulan_tinggi = per_bulan.loc[per_bulan["predicted_units_sold"].idxmax()]
bulan_rendah = per_bulan.loc[per_bulan["predicted_units_sold"].idxmin()]

k1, k2, k3, k4 = st.columns(4)
with k1:
    kpi_card(fmt_int(total), "Total Perkiraan Permintaan",
             "Jumlah unit yang diperkirakan dibutuhkan pada periode terpilih.", WARNA["primary"])
with k2:
    kpi_card(fmt_int(jumlah_produk), "Jumlah Produk yang Diperkirakan",
             "Produk yang masuk dalam perkiraan sesuai filter.", WARNA["primary"])
with k3:
    kpi_card(bulan_tinggi["periode"], "Periode Permintaan Tertinggi",
             f"Sekitar {fmt_int(bulan_tinggi['predicted_units_sold'])} unit.", WARNA["primary"])
with k4:
    kpi_card(bulan_rendah["periode"], "Periode Permintaan Terendah",
             f"Sekitar {fmt_int(bulan_rendah['predicted_units_sold'])} unit.", WARNA["primary"])

st.write("")

# ---------- Line chart bulanan ----------
fig = px.line(per_bulan, x="periode", y="predicted_units_sold", markers=True,
              color_discrete_sequence=[WARNA["secondary"]],
              category_orders={"periode": urutan_periode})
fig.update_traces(hovertemplate="%{x}<br>Perkiraan permintaan: %{y:,.0f} unit<extra></extra>")
st.plotly_chart(rapikan(fig, "Perkiraan Permintaan per Bulan", "Bulan prediksi", "Perkiraan permintaan (unit)"))
st.caption("Menunjukkan perkiraan total kebutuhan produk pada tiap bulan dalam periode forecast.")

# ---------- Top 10 tertinggi & terendah ----------
per_produk = data.groupby(["produk", "category"], as_index=False)["predicted_units_sold"].sum()
n = min(10, len(per_produk))
# Kedua grafik produk memakai skala warna yang sama, sehingga pekat = permintaan besar di kedua grafik.
rentang = (per_produk["predicted_units_sold"].min(), per_produk["predicted_units_sold"].max())

g1, g2 = st.columns(2)
with g1:
    d = per_produk.nlargest(n, "predicted_units_sold").sort_values("predicted_units_sold")
    fig = bar_gradasi(d, "predicted_units_sold", "produk", WARNA["primary"], WARNA["secondary"],
                      custom_data=["category"], rentang=rentang)
    fig.update_traces(hovertemplate="%{y}<br>Kategori: %{customdata[0]}"
                                    "<br>Perkiraan: %{x:,.0f} unit<extra></extra>")
    st.plotly_chart(rapikan(fig, f"{n} Produk dengan Perkiraan Permintaan Tertinggi",
                            "Perkiraan permintaan (unit)", "Produk", tinggi=420))
    st.caption("Produk yang diperkirakan paling banyak dibutuhkan pada periode terpilih.")

with g2:
    d = per_produk.nsmallest(n, "predicted_units_sold").sort_values("predicted_units_sold", ascending=False)
    fig = bar_gradasi(d, "predicted_units_sold", "produk", WARNA["primary"], WARNA["secondary"],
                      custom_data=["category"], rentang=rentang)
    fig.update_traces(hovertemplate="%{y}<br>Kategori: %{customdata[0]}"
                                    "<br>Perkiraan: %{x:,.0f} unit<extra></extra>")
    st.plotly_chart(rapikan(fig, f"{n} Produk dengan Perkiraan Permintaan Terendah",
                            "Perkiraan permintaan (unit)", "Produk", tinggi=420))
    st.caption("Produk yang diperkirakan paling sedikit dibutuhkan pada periode terpilih.")

# ---------- Per kategori ----------
per_kategori = (data.groupby("category", as_index=False)["predicted_units_sold"].sum()
                .sort_values("predicted_units_sold", ascending=False))
fig = bar_gradasi(per_kategori, "predicted_units_sold", "category", WARNA["primary"], WARNA["secondary"],
                  horizontal=False)
fig.update_traces(hovertemplate="%{x}<br>Perkiraan: %{y:,.0f} unit<extra></extra>")
st.plotly_chart(rapikan(fig, "Perkiraan Permintaan Berdasarkan Kategori", "Kategori produk",
                        "Perkiraan permintaan (unit)"))
st.caption("Menunjukkan kategori produk yang diperkirakan paling banyak dibutuhkan.")

# ---------- Insight (mengikuti filter) ----------
st.subheader("Apa Artinya?")
produk_top = per_produk.loc[per_produk["predicted_units_sold"].idxmax()]
st.info(f"Produk dengan perkiraan permintaan tertinggi adalah **{produk_top['produk']}** "
        f"(sekitar {fmt_int(produk_top['predicted_units_sold'])} unit). "
        "Produk dengan perkiraan permintaan tinggi dapat menjadi perhatian dalam perencanaan persediaan.")

if len(per_kategori) > 1 and per_kategori["predicted_units_sold"].nunique() > 1:
    kat_top = per_kategori.iloc[0]
    st.info(f"Kategori dengan perkiraan permintaan terbesar adalah **{kat_top['category']}**, "
            f"sekitar {fmt_pct(kat_top['predicted_units_sold'] / total * 100)} dari total perkiraan.")

if len(per_bulan) > 1 and per_bulan["predicted_units_sold"].nunique() > 1:
    st.info(f"Permintaan diperkirakan paling tinggi pada **{bulan_tinggi['periode']}** "
            f"dan paling rendah pada **{bulan_rendah['periode']}**.")

# ---------- Tabel produk x periode ----------
st.subheader("Perkiraan Permintaan Berdasarkan Produk dan Periode")
tabel = data.pivot_table(index=["produk", "category", "brand"], columns="periode",
                         values="predicted_units_sold", aggfunc="sum").reset_index()
kolom_periode = [p for p in urutan_periode if p in tabel.columns]
tabel["Total"] = tabel[kolom_periode].sum(axis=1)
tabel = tabel.sort_values("Total", ascending=False)
tabel = tabel.rename(columns={"produk": "Produk", "category": "Kategori", "brand": "Brand"})
tabel = tabel[["Produk", "Kategori", "Brand"] + kolom_periode + ["Total"]]
st.dataframe(tabel, hide_index=True, column_config={
    p: st.column_config.NumberColumn(p, format="%.1f") for p in kolom_periode + ["Total"]})

