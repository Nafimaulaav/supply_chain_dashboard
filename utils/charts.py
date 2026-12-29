"""Gaya grafik Plotly yang seragam di seluruh halaman.

Prinsip warna: satu halaman memakai satu warna identitas. Besar-kecilnya angka ditunjukkan
dengan gradasi warna yang sama (terang = kecil, pekat = besar), bukan dengan warna berbeda.
"""
import plotly.express as px

import config


def _rgb(hex_warna):
    h = hex_warna.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def campur(terang, gelap, t):
    """Warna di antara `terang` (t=0) dan `gelap` (t=1)."""
    a, b = _rgb(terang), _rgb(gelap)
    return "#%02X%02X%02X" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def gradasi(n, terang, gelap):
    """Daftar n warna dari pekat (urutan pertama) ke terang (urutan terakhir), untuk kategori berurutan."""
    if n <= 1:
        return [gelap]
    return [campur(gelap, terang, i / (n - 1)) for i in range(n)]


def bar_gradasi(df, nilai, kategori, terang, gelap, horizontal=True, custom_data=None, rentang=None):
    """Bar chart satu warna: batang dengan nilai lebih besar tampil lebih pekat.

    rentang=(min, max) dipakai agar dua grafik yang dibandingkan memakai skala warna yang sama.
    """
    arah = dict(x=nilai, y=kategori, orientation="h") if horizontal else dict(x=kategori, y=nilai)
    fig = px.bar(df, color=nilai, color_continuous_scale=[[0, terang], [1, gelap]],
                 custom_data=custom_data, **arah)
    fig.update_coloraxes(showscale=False)
    if rentang is not None:
        fig.update_coloraxes(cmin=rentang[0], cmax=rentang[1])
    return fig


def rapikan(fig, judul, sumbu_x, sumbu_y, legenda=False, tinggi=360):
    fig.update_layout(
        title=judul, xaxis_title=sumbu_x, yaxis_title=sumbu_y,
        paper_bgcolor=config.COLOR_CARD, plot_bgcolor=config.COLOR_CARD,
        font_color=config.COLOR_TEXT, margin=dict(l=10, r=10, t=50, b=10),
        height=tinggi, showlegend=legenda, legend_title_text="",
    )
    fig.update_xaxes(gridcolor=config.COLOR_BORDER)
    fig.update_yaxes(gridcolor=config.COLOR_BORDER)
    return fig