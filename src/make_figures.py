"""Rapor şekilleri (outputs/figures/*.png). run_pipeline.py'den sonra çalıştırın."""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from config import PROC, FIG, TAB, PLANT, QUANTILES  # noqa: E402
from forecast import qcols  # noqa: E402
from bidding import unit_costs  # noqa: E402

# Renk rolleri (doğrulanmış kategorik palet, açık tema)
S1, S2, S3, S4 = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE_LIGHT = "#b6d5f8"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": BASE,
    "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 10,
    "axes.titleweight": "bold", "axes.titlecolor": INK, "legend.frameon": False,
    "figure.dpi": 150, "savefig.dpi": 200, "savefig.bbox": "tight",
})
CAP = PLANT["kurulu_guc_mw"]
TR_AY = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def tl(x):
    return f"{x:,.0f}".replace(",", ".")


def load():
    df = pd.read_csv(PROC / "hourly.csv", index_col=0, parse_dates=True)
    P = pd.read_csv(PROC / "forecasts_oos.csv", index_col=0, parse_dates=True)
    B = pd.read_csv(PROC / "teklifler.csv", index_col=0, parse_dates=True)
    T = pd.read_csv(PROC / "tau.csv", index_col=0, parse_dates=True)
    return df, P, B, T


def fig_power_curve(df, P):
    d = df.loc["2025", ["wind_speed_100m_ecmwf_ifs025__edincik", "gen"]].dropna()
    cov = pd.read_csv(TAB / "kantil_kapsama_2025.csv", index_col=0).iloc[:, 0]
    fig, axs = plt.subplots(1, 2, figsize=(6.9, 2.9), gridspec_kw={"width_ratios": [1.7, 1]})
    ax = axs[0]
    ax.scatter(d.iloc[:, 0], d["gen"], s=3, color=S1, alpha=0.12, linewidths=0)
    b = pd.cut(d.iloc[:, 0], np.arange(0, 21, 1))
    med = d.groupby(b, observed=True)["gen"].median()
    ax.plot([i.mid for i in med.index], med.values, color=INK, lw=1.8)
    ax.text(10.6, 50, "medyan (1 m/s aralık)", color=INK, fontsize=7.5)
    ax.set_xlabel("ECMWF tahmini rüzgâr hızı, 100 m (m/s), kapanış öncesi koşu")
    ax.set_ylabel("Gerçekleşen üretim (MWh)")
    ax.set_title("a) Tahmini hız – üretim (2025)", loc="left", fontsize=9)
    ax.set_xlim(0, 18)
    ax.set_ylim(0, 80)
    ax = axs[1]
    ax.plot([0, 1], [0, 1], color=BASE, lw=1)
    ax.plot(QUANTILES, cov.values, color=S1, lw=1.8, marker="o", ms=3)
    ax.text(0.52, 0.2, "ideal: köşegen", color=INK2, fontsize=7.5)
    ax.set_xlabel("Nominal kantil (τ)")
    ax.set_ylabel("Gözlenen oran P(G ≤ q̂τ)")
    ax.set_title("b) Kantil güvenilirliği (2025)", loc="left", fontsize=9)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    fig.tight_layout()
    fig.savefig(FIG / "sekil2_guc_egrisi_guvenilirlik.png")
    plt.close(fig)


def fig_example_week(df, P, B, start="2025-02-10", days=7):
    s, e = pd.Timestamp(start), pd.Timestamp(start) + pd.Timedelta(days=days) - pd.Timedelta(hours=1)
    p = P.loc[s:e]
    fig, ax = plt.subplots(figsize=(6.6, 3.0))
    ax.fill_between(p.index, p["q10"] * CAP, p["q90"] * CAP, color=BLUE_LIGHT, lw=0, label="%10–%90 tahmin aralığı")
    ax.plot(p.index, p["q50"] * CAP, color=S1, lw=1.5, label="Medyan tahmin (q50)")
    ax.step(B.loc[s:e].index, B.loc[s:e, "S5_kantil_maliyet"], where="mid", color=S2, lw=1.3,
            label="GÖP teklifi (S5)")
    ax.plot(df.loc[s:e].index, df.loc[s:e, "gen"], color=INK, lw=1.3, label="Gerçekleşen üretim")
    ax.set_ylabel("MWh")
    ax.set_ylim(0, 82)
    ax.set_title(f"Şekil 3. Olasılıksal tahmin ve teklif – örnek hafta ({s:%d.%m}–{e:%d.%m.%Y})", loc="left")
    ax.legend(ncol=2, fontsize=7.5, loc="upper right")
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d.%m"))
    fig.savefig(FIG / "sekil3_ornek_hafta.png")
    plt.close(fig)


def fig_costs_by_hour(df):
    c = unit_costs(df.loc["2025"])
    g = c.groupby(c.index.hour).mean()
    tau = g["c_u"] / (g["c_u"] + g["c_o"])
    fig, axs = plt.subplots(1, 2, figsize=(6.8, 3.2))
    ax = axs[0]
    ax.plot(g.index, g["c_u"], color=S1, lw=1.8, marker="o", ms=3)
    ax.plot(g.index, g["c_o"], color=S2, lw=1.8, marker="o", ms=3)
    ax.legend(["c_u = PTF − PozDF (fazla üretim)", "c_o = NegDF − PTF (eksik üretim)"], fontsize=7,
              loc="upper center", bbox_to_anchor=(0.5, -0.28), ncol=1)
    ax.set_xlim(0, 23)
    ax.set_xticks(range(0, 24, 3))
    ax.set_xlabel("Saat")
    ax.set_ylabel("TL/MWh (2025 ort.)")
    ax.set_title("a) Birim dengesizlik maliyetleri", loc="left", fontsize=9)
    ax = axs[1]
    r = pd.read_csv(TAB / "sabit_tau_expost_2025.csv", index_col=0)
    r = r[r.index >= 0.2]
    ax.plot(r.index, r["ceza_MTL"], color=S1, lw=1.8, marker="o", ms=3)
    s5 = pd.read_csv(TAB / "strateji_ozet_2025.csv", index_col=0).loc["S5_kantil_maliyet", "Dengesizlik maliyeti (TL)"] / 1e6
    ax.axhline(s5, color=S2, lw=1.3, ls="--")
    ax.text(0.575, s5 - 0.9, f"S5, değişken τ: {s5:.2f} mn TL".replace(".", ","), color=INK, fontsize=7.5,
            ha="center", va="top")
    ax.set_ylim(20, 48)
    ax.set_xlabel("Sabit teklif kantili τ")
    ax.set_ylabel("Dengesizlik maliyeti (milyon TL)")
    ax.set_title("b) Sabit τ ile 2025 maliyeti (sonradan)", loc="left", fontsize=9)
    fig.suptitle("Şekil 4. Dengesizlik maliyet asimetrisi ve teklif kantili (2025)", x=0.01, ha="left",
                 fontsize=10, fontweight="bold", color=INK)
    fig.tight_layout()
    fig.subplots_adjust(wspace=0.55)
    fig.savefig(FIG / "sekil4_maliyet_asimetrisi.png")
    plt.close(fig)


def fig_monthly_cost():
    m = pd.read_csv(TAB / "aylik_dengesizlik_maliyeti_2025.csv", index_col=0)
    sel = [("S1_naif_D2", "S1 Naif (D-2)", "#c2c2c2"), ("S2_guc_egrisi", "S2 Güç eğrisi", "#84b9f3"),
           ("S3_ML_ortalama", "S3 ML nokta", "#338ced"), ("S5_kantil_maliyet", "S5 Kantil teklif", "#0f4a96")]
    fig, ax = plt.subplots(figsize=(6.8, 2.9))
    x = np.arange(len(m))
    w = 0.2
    for i, (c, lab, col) in enumerate(sel):
        ax.bar(x + (i - 1.5) * w, m[c] / 1e6, width=w * 0.9, color=col, label=lab)
    ax.set_xticks(x)
    ax.set_xticklabels([TR_AY[int(i) - 1] for i in m.index])
    ax.set_ylabel("Dengesizlik maliyeti (milyon TL)")
    ax.set_title("Şekil 5. Aylık dengesizlik maliyeti – teklif stratejileri (2025)", loc="left")
    ax.legend(ncol=4, fontsize=7.5, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    fig.savefig(FIG / "sekil5_aylik_dengesizlik.png")
    plt.close(fig)


if __name__ == "__main__":
    df, P, B, T = load()
    fig_power_curve(df, P)
    fig_example_week(df, P, B)
    fig_costs_by_hour(df)
    fig_monthly_cost()
    print("şekiller:", sorted(p.name for p in FIG.glob("*.png")))
