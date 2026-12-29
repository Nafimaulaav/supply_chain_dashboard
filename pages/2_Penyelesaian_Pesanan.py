import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import config
from database.connection import run_query
from utils.charts import bar_gradasi, rapikan
from utils.helpers import BULAN, fmt_int, fmt_pct, label_bulan
from utils.style import apply_style, kpi_card

st.set_page_config(page_title="Penyelesaian Pesanan", layout="wide")
apply_style()

WARNA = config.THEME["penyelesaian"]

# Nilai asli di database -> label yang mudah dipahami + warna (PRD 5.2)
LABEL_STATUS = {
    "completed": "Selesai",
    "cancelled": "Dibatalkan",
    "refunded": "Dikembalikan (refund)",
    "UNKNOWN": "Tidak diketahui",
}
WARNA_STATUS = {
    "Selesai": WARNA["completed"],
    "Dibatalkan": "#B9DCC8",
    "Dikembalikan (refund)": "#D4EBDD",
    "Tidak diketahui": "#D9DEE7",
}
URUTAN_STATUS = ["Selesai", "Dibatalkan", "Dikembalikan (refund)", "Tidak diketahui"]
SELESAI = "Selesai"


def persen_per(df, kolom):
    """Persentase kuantitas selesai per nilai pada kolom tertentu."""
    total = df.groupby(kolom)["kuantitas"].sum()
    sel = df[df["status"] == SELESAI].groupby(kolom)["kuantitas"].sum().reindex(total.index, fill_value=0)
    hasil = pd.DataFrame({"persentase": sel / total.where(total > 0) * 100, "total": total})
    return hasil.dropna().reset_index()


def komposisi_per(df, kolom):
    """Proporsi (%) tiap status terhadap total kuantitas pada tiap nilai kolom."""
    t = df.groupby([kolom, "status"], as_index=False)["kuantitas"].sum()
    total = t.groupby(kolom)["kuantitas"].transform("sum")
    t["persen"] = t["kuantitas"] / total.where(total > 0) * 100
    return t.dropna(subset=["persen"])


def proporsi_status(df, kolom, status):
    """Persentase suatu status terhadap total kuantitas pada tiap nilai kolom."""
    k = komposisi_per(df, kolom)
    return k[k["status"] == status].set_index(kolom)["persen"]


def label_tanggal(ts) -> str:
    return f"{ts.day} {BULAN[ts.month]} {ts.year}"


# ---------- Data (agregasi dilakukan di SQL) ----------
data_mentah = run_query("""
    SELECT d.full_date AS tanggal, d.year AS tahun, d.month AS bulan,
           COALESCE(c.country, 'Tidak diketahui') AS negara,
           COALESCE(p.category, 'Tidak diketahui') AS kategori,
           COALESCE(ds.order_status, 'UNKNOWN') AS status_asli,
           COALESCE(SUM(f.quantity), 0) AS kuantitas
    FROM fact_supply_chain_orders f
    LEFT JOIN dim_date d ON f.date_key = d.date_key
    LEFT JOIN dim_customer c ON f.customer_key = c.customer_key
    LEFT JOIN dim_product_supply p ON f.product_key = p.product_key
    LEFT JOIN dim_delivery_status ds ON f.delivery_status_key = ds.delivery_status_key
    GROUP BY d.full_date, d.year, d.month, COALESCE(c.country, 'Tidak diketahui'),
             COALESCE(p.category, 'Tidak diketahui'), COALESCE(ds.order_status, 'UNKNOWN')
""")

# ---------- Judul ----------
st.title("Seberapa Banyak Pesanan Berhasil Diselesaikan?")
st.caption("Menampilkan perbandingan jumlah barang yang berhasil diselesaikan "
           "dengan keseluruhan barang yang dipesan.")

if data_mentah.empty:
    st.warning("Data belum tersedia. Periksa koneksi database.")
    st.stop()

data_mentah["status"] = data_mentah["status_asli"].map(LABEL_STATUS).fillna(data_mentah["status_asli"])
data_mentah["kuantitas"] = data_mentah["kuantitas"].astype(int)
data_mentah["tanggal"] = pd.to_datetime(data_mentah["tanggal"], errors="coerce")

# ---------- Filter ----------
st.sidebar.header("Filter Data")
opsi_tahun = sorted(data_mentah["tahun"].dropna().unique())
opsi_bulan = sorted(data_mentah["bulan"].dropna().unique())
opsi_negara = sorted(data_mentah["negara"].unique())
opsi_kategori = sorted(data_mentah["kategori"].unique())
opsi_status = [s for s in data_mentah["status"].unique()]

f_tahun = st.sidebar.multiselect("Tahun", opsi_tahun, default=opsi_tahun)
f_bulan = st.sidebar.multiselect("Bulan", opsi_bulan, default=opsi_bulan,
                                 format_func=lambda b: BULAN.get(int(b), str(b)))
f_negara = st.sidebar.multiselect("Negara", opsi_negara, default=opsi_negara)
f_kategori = st.sidebar.multiselect("Kategori produk", opsi_kategori, default=opsi_kategori)
f_status = st.sidebar.multiselect("Status pesanan", opsi_status, default=opsi_status)

st.sidebar.header("Tampilan")
f_waktu = st.sidebar.radio("Pantau perkembangan per", ["Bulan", "Minggu"], horizontal=True)
target = st.sidebar.number_input("Target persentase penyelesaian (%)", min_value=0.0, max_value=100.0,
                                 value=90.0, step=0.5,
                                 help="Opsional. Dipakai sebagai garis acuan pada grafik perkembangan. "
                                      "Ubah sesuai target perusahaan.")

data = data_mentah[
    data_mentah["tahun"].isin(f_tahun) & data_mentah["bulan"].isin(f_bulan)
    & data_mentah["negara"].isin(f_negara) & data_mentah["kategori"].isin(f_kategori)
    & data_mentah["status"].isin(f_status)
].copy()
if data.empty or data["kuantitas"].sum() == 0:
    st.warning("Tidak ada data untuk kombinasi filter yang dipilih.")
    st.stop()

# ---------- Angka utama ----------
total = int(data["kuantitas"].sum())
selesai = int(data.loc[data["status"] == SELESAI, "kuantitas"].sum())
belum = total - selesai
persen = selesai / total * 100

k1, k2, k3, k4 = st.columns(4)
with k1:
    kpi_card(fmt_int(total), "Total Barang Dipesan", "Jumlah seluruh barang pada filter yang dipilih.",
             WARNA["primary"])
with k2:
    kpi_card(fmt_int(selesai), "Barang Selesai", "Barang dari pesanan yang berhasil diselesaikan.",
             WARNA["completed"])
with k3:
    kpi_card(fmt_int(belum), "Barang Belum Selesai", "Dibatalkan, dikembalikan, atau status belum diketahui.",
             WARNA["primary"])
with k4:
    kpi_card(fmt_pct(persen), "Persentase Penyelesaian",
             f"Dari setiap 100 barang yang dipesan, sekitar {round(persen)} berhasil diselesaikan.",
             WARNA["completed"])

st.write("")

# ---------- Data perkembangan (per bulan atau per minggu) ----------
if f_waktu == "Bulan":
    waktu = (data.groupby(["tahun", "bulan", "status"], as_index=False)["kuantitas"].sum()
             .sort_values(["tahun", "bulan"]))
    waktu["periode"] = [label_bulan(t, b) for t, b in zip(waktu["tahun"], waktu["bulan"])]
    sumbu_waktu, satuan_waktu = "Bulan", "bulan"
else:
    d_minggu = data.dropna(subset=["tanggal"]).copy()
    d_minggu["awal_minggu"] = d_minggu["tanggal"] - pd.to_timedelta(d_minggu["tanggal"].dt.dayofweek, unit="D")
    waktu = (d_minggu.groupby(["awal_minggu", "status"], as_index=False)["kuantitas"].sum()
             .sort_values("awal_minggu"))
    waktu["periode"] = [f"{t.day} {BULAN[t.month][:3]} {t.year}" for t in waktu["awal_minggu"]]
    sumbu_waktu, satuan_waktu = "Minggu (tanggal awal minggu, Senin)", "minggu"
urutan_periode = list(dict.fromkeys(waktu["periode"]))

# ---------- Donut + Stacked bar ----------
g1, g2 = st.columns(2)

with g1:
    d = pd.DataFrame({"kelompok": ["Selesai", "Belum selesai"], "kuantitas": [selesai, belum]})
    fig = px.pie(d, names="kelompok", values="kuantitas", hole=0.55, color="kelompok",
                 color_discrete_map={"Selesai": WARNA["completed"], "Belum selesai": WARNA["belum"]})
    fig.update_traces(hovertemplate="%{label}<br>%{value:,} barang (%{percent})<extra></extra>",
                      textinfo="percent")
    st.plotly_chart(rapikan(fig, "Perbandingan Barang Selesai dan Belum Selesai", "", "", legenda=True))
    st.caption("Menunjukkan porsi barang yang berhasil diselesaikan dibandingkan yang belum selesai.")

with g2:
    fig = px.bar(waktu, x="periode", y="kuantitas", color="status", barmode="stack",
                 color_discrete_map=WARNA_STATUS,
                 category_orders={"periode": urutan_periode, "status": URUTAN_STATUS})
    fig.update_traces(hovertemplate="%{x}<br>%{fullData.name}: %{y:,} barang<extra></extra>")
    fig = rapikan(fig, f"Jumlah Barang Berdasarkan Status per {sumbu_waktu.split(' (')[0]}",
                  sumbu_waktu, "Jumlah barang", legenda=True)
    if f_waktu == "Minggu":
        fig.update_xaxes(nticks=30)
    st.plotly_chart(fig)
    st.caption(f"Menunjukkan komposisi status barang pada tiap {satuan_waktu}.")

# ---------- Line chart: persentase penyelesaian ----------
tren = persen_per(waktu, "periode")
tren["urut"] = tren["periode"].map({p: i for i, p in enumerate(urutan_periode)})
tren = tren.sort_values("urut")
fig = px.line(tren, x="periode", y="persentase", markers=True,
              color_discrete_sequence=[WARNA["completed"]], custom_data=["total"],
              category_orders={"periode": urutan_periode})
fig.update_traces(hovertemplate="%{x}<br>Penyelesaian: %{y:.1f}%"
                                "<br>Total barang: %{customdata[0]:,}<extra></extra>")
fig = rapikan(fig, f"Perkembangan Persentase Penyelesaian per {sumbu_waktu.split(' (')[0]}",
              sumbu_waktu, "Persentase penyelesaian (%)")
# Sumbu menyesuaikan data (sudah termasuk garis target) agar naik-turunnya terlihat
batas_bawah = max(0, min(tren["persentase"].min(), target) - 3)
batas_atas = min(100, max(tren["persentase"].max(), target) + 2)
fig.update_yaxes(range=[batas_bawah, batas_atas])
fig.add_hline(y=target, line_dash="dash", line_color=config.COLOR_TEXT_SECONDARY,
              annotation_text=f"Target {fmt_pct(target)}", annotation_position="top left")
if f_waktu == "Minggu":
    fig.update_xaxes(nticks=30)
st.plotly_chart(fig)
st.caption(f"Menunjukkan naik turunnya persentase barang yang berhasil diselesaikan dari {satuan_waktu} ke "
           f"{satuan_waktu}. Sumbu vertikal disesuaikan dengan data, jadi perhatikan angka pada sumbunya.")

# ---------- Per kategori & per negara ----------
per_kategori = persen_per(data, "kategori")
per_negara = persen_per(data, "negara")
MAKS_NEGARA = 15
negara_tampil = per_negara.nlargest(MAKS_NEGARA, "total")

h1, h2 = st.columns(2)
with h1:
    d = per_kategori.sort_values("persentase", ascending=False)   # terendah tampil paling atas
    fig = bar_gradasi(d, "persentase", "kategori", WARNA["primary"], WARNA["dark"], custom_data=["total"])
    fig.update_traces(hovertemplate="%{y}<br>Penyelesaian: %{x:.1f}%"
                                    "<br>Total barang: %{customdata[0]:,}<extra></extra>",
                      texttemplate="%{x:.1f}%", textposition="inside", insidetextanchor="end")
    fig = rapikan(fig, "Penyelesaian Berdasarkan Kategori Produk", "Persentase penyelesaian (%)", "Kategori produk")
    fig.update_xaxes(range=[0, 100])
    st.plotly_chart(fig)
    st.caption("Menunjukkan persentase barang selesai pada tiap kategori produk. "
               "Kategori dengan persentase terendah berada di paling atas.")

with h2:
    d = negara_tampil.sort_values("persentase", ascending=False)   # terendah tampil paling atas
    fig = bar_gradasi(d, "persentase", "negara", WARNA["primary"], WARNA["dark"], custom_data=["total"])
    fig.update_traces(hovertemplate="%{y}<br>Penyelesaian: %{x:.1f}%"
                                    "<br>Total barang: %{customdata[0]:,}<extra></extra>",
                      texttemplate="%{x:.1f}%", textposition="inside", insidetextanchor="end")
    fig = rapikan(fig, "Penyelesaian Berdasarkan Negara", "Persentase penyelesaian (%)", "Negara")
    fig.update_xaxes(range=[0, 100])
    st.plotly_chart(fig)
    if len(per_negara) > MAKS_NEGARA:
        st.caption(f"Menampilkan {MAKS_NEGARA} negara dengan jumlah barang terbanyak. "
                   "Negara dengan persentase terendah berada di paling atas.")
    else:
        st.caption("Menampilkan seluruh negara. Negara dengan persentase terendah berada di paling atas.")

# ---------- Rincian status: dibatalkan & dikembalikan per kategori / negara ----------
st.subheader("Seberapa Besar Pembatalan dan Pengembalian?")
st.caption("Setiap batang berjumlah 100% dari barang yang dipesan pada kategori atau negara tersebut.")

s1, s2 = st.columns(2)
for kolom_ui, df_grup, judul, label_y, urut_grup in [
    (s1, per_kategori, "Proporsi Status Berdasarkan Kategori Produk", "Kategori produk", None),
    (s2, negara_tampil, "Proporsi Status Berdasarkan Negara", "Negara", None),
]:
    with kolom_ui:
        grup = "kategori" if label_y == "Kategori produk" else "negara"
        komp = komposisi_per(data[data[grup].isin(df_grup[grup])], grup)
        urut_grup = list(df_grup.sort_values("persentase", ascending=False)[grup])
        fig = px.bar(komp, x="persen", y=grup, color="status", orientation="h", barmode="stack",
                     color_discrete_map=WARNA_STATUS, custom_data=["kuantitas"],
                     category_orders={grup: urut_grup, "status": URUTAN_STATUS})
        fig.update_traces(hovertemplate="%{y}<br>%{fullData.name}: %{x:.1f}%"
                                        "<br>%{customdata[0]:,} barang<extra></extra>",
                          texttemplate="%{x:.1f}%", textposition="inside")
        fig = rapikan(fig, judul, "Proporsi dari barang yang dipesan (%)", label_y, legenda=True)
        fig.update_xaxes(range=[0, 100])
        fig.update_layout(uniformtext_minsize=9, uniformtext_mode="hide")
        st.plotly_chart(fig)
st.caption("Menunjukkan berapa persen barang yang selesai, dibatalkan, dan dikembalikan pada tiap kategori dan negara.")

# ---------- Heatmap kategori x negara ----------
if len(per_kategori) > 1 and len(negara_tampil) > 1:
    silang = data[data["negara"].isin(negara_tampil["negara"])]
    tot = silang.pivot_table(index="kategori", columns="negara", values="kuantitas", aggfunc="sum", fill_value=0)
    sel = (silang[silang["status"] == SELESAI]
           .pivot_table(index="kategori", columns="negara", values="kuantitas", aggfunc="sum", fill_value=0)
           .reindex(index=tot.index, columns=tot.columns, fill_value=0))
    pct = sel / tot.where(tot > 0) * 100
    fig = go.Figure(go.Heatmap(
        z=pct.values, x=list(pct.columns), y=list(pct.index), customdata=tot.values,
        colorscale=[[0, WARNA["belum"]], [1, WARNA["dark"]]], colorbar=dict(title="%"),
        texttemplate="%{z:.1f}", hoverongaps=False,
        hovertemplate="%{y} – %{x}<br>Penyelesaian: %{z:.1f}%<br>Total barang: %{customdata:,}<extra></extra>",
    ))
    fig = rapikan(fig, "Persentase Penyelesaian Berdasarkan Kategori Produk dan Negara", "Negara",
                  "Kategori produk", tinggi=420)
    st.plotly_chart(fig)
    st.caption("Warna yang lebih pucat menunjukkan persentase penyelesaian yang lebih rendah "
               "dibandingkan kombinasi lainnya.")

# ---------- Insight (mengikuti filter) ----------
st.subheader("Apa Artinya?")
st.info(f"Dari {fmt_int(total)} barang yang dipesan, {fmt_int(selesai)} barang "
        f"({fmt_pct(persen)}) berhasil diselesaikan. Persentase ini memberikan gambaran "
        "mengenai kemampuan perusahaan memenuhi pesanan.")

tidak_selesai = data[data["status"] != SELESAI].groupby("status")["kuantitas"].sum()
if not tidak_selesai.empty and tidak_selesai.max() > 0:
    status_top = tidak_selesai.idxmax()
    st.info(f"Barang yang belum selesai paling banyak berstatus **{status_top}**, "
            f"yaitu {fmt_int(tidak_selesai.max())} barang "
            f"({fmt_pct(tidak_selesai.max() / belum * 100)} dari barang yang belum selesai).")

if target > 0:
    if persen >= target:
        st.info(f"Persentase penyelesaian saat ini ({fmt_pct(persen)}) sudah mencapai target {fmt_pct(target)}.")
    else:
        st.info(f"Persentase penyelesaian saat ini ({fmt_pct(persen)}) masih {fmt_pct(target - persen)[:-1]} "
                f"poin persentase di bawah target {fmt_pct(target)}.")


def insight_terendah(per_grup, nama_grup, grup_kolom, dasar):
    """Kalimat insight untuk kategori/negara dengan penyelesaian terendah."""
    if len(per_grup) < 2:
        return
    rentang = per_grup["persentase"].max() - per_grup["persentase"].min()
    if rentang == 0:
        return
    terendah = per_grup.loc[per_grup["persentase"].idxmin()]
    selisih = persen - terendah["persentase"]
    teks = (f"{nama_grup.capitalize()} dengan persentase penyelesaian terendah adalah **{terendah[grup_kolom]}** "
            f"({fmt_pct(terendah['persentase'])}), sekitar {fmt_pct(abs(selisih))[:-1]} poin persentase "
            f"{'di bawah' if selisih > 0 else 'di atas'} rata-rata keseluruhan.")
    if rentang < 1:
        teks += f" Selisih antar {nama_grup} kurang dari 1 poin persentase, sehingga tidak ada yang menonjol."
    else:
        teks += f" {dasar}"
    st.info(teks)


insight_terendah(per_kategori, "kategori", "kategori",
                 "Kategori ini dapat menjadi bahan evaluasi proses pemenuhan pesanan.")
insight_terendah(per_negara, "negara", "negara",
                 "Negara ini dapat menjadi bahan evaluasi proses pemenuhan pesanan.")

# Pembatalan dan pengembalian tertinggi per kategori / negara
for status_cek in ["Dibatalkan", "Dikembalikan (refund)"]:
    if status_cek not in set(data["status"]):
        continue
    kalimat = []
    for grup, nama in [("kategori", "kategori"), ("negara", "negara")]:
        p = proporsi_status(data, grup, status_cek)
        if len(p) > 1 and p.max() > 0 and p.max() != p.min():
            kalimat.append(f"{nama} **{p.idxmax()}** ({fmt_pct(p.max())})")
    if kalimat:
        st.info(f"Proporsi barang berstatus **{status_cek}** paling tinggi pada " + " dan ".join(kalimat) + ".")

# ---------- Periode & catatan ----------
tgl = data["tanggal"].dropna()
if not tgl.empty:
    st.caption(f"Periode data: {label_tanggal(tgl.min())} – {label_tanggal(tgl.max())}.")
else:
    st.caption(f"Periode data: {urutan_periode[0]} – {urutan_periode[-1]}.")
