"""GÖP teklif stratejileri ve 2025 uzlaştırma (gelir + dengesizlik) hesabı.

Uzlaştırma (saat t, miktarlar MWh, fiyatlar TL/MWh):
    GÖP geliri        = x_t * PTF_t                  (x_t: eşleşen satış miktarı)
    sapma             = d_t = G_t - x_t              (G_t: gerçekleşen üretim)
    dengesizlik tutarı = d_t * PozDF_t   (d_t >= 0, fazla üretim -> sisteme satış)
                       = d_t * NegDF_t   (d_t <  0, eksik üretim -> sistemden alış)
    PozDF = min(PTF, SMF) * (1 - k),  NegDF = max(PTF, SMF) * (1 + k),  k = 0.03
    Net gelir          = GÖP geliri + dengesizlik tutarı
    Mükemmel bilgi     = G_t * PTF_t
    Dengesizlik maliyeti = Mükemmel bilgi - Net gelir
                         = d+ (PTF - PozDF) + d- (NegDF - PTF)   >= 0

Bu bir "gazete satıcısı" (newsvendor) problemidir; beklenen geliri maksimize eden
teklif, üretim dağılımının  tau* = E[c_u] / (E[c_u] + E[c_o])  kantilidir:
    c_u = PTF - PozDF   (eksik teklif / fazla üretim birim maliyeti)
    c_o = NegDF - PTF   (fazla teklif / eksik üretim birim maliyeti)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import QUANTILES, LOT_MWH
from forecast import qcols


def round_lot(x):
    return np.round(np.asarray(x, dtype=float) / LOT_MWH) * LOT_MWH


def settle(bid: pd.Series, df: pd.DataFrame, price_floor: float | None = None) -> pd.DataFrame:
    """Saatlik uzlaştırma. price_floor verilirse teklif fiyat-miktar çifti olarak
    o fiyattan sunulur; PTF < price_floor ise teklif eşleşmez (x=0)."""
    x = pd.Series(round_lot(bid.clip(lower=0)), index=bid.index)
    if price_floor is not None:
        x = x.where(df["ptf"] >= price_floor, 0.0)
    g = df["gen"]
    d = g - x
    R = pd.DataFrame(index=bid.index)
    R["teklif"] = x
    R["uretim"] = g
    R["sapma"] = d
    R["gop_gelir"] = x * df["ptf"]
    R["poz_dengesizlik"] = d.clip(lower=0) * df["poz_df"]
    R["neg_dengesizlik"] = d.clip(upper=0) * df["neg_df"]        # negatif değer
    R["net_gelir"] = R["gop_gelir"] + R["poz_dengesizlik"] + R["neg_dengesizlik"]
    R["mukemmel"] = g * df["ptf"]
    R["dengesizlik_maliyeti"] = R["mukemmel"] - R["net_gelir"]
    return R


def summarize(R: pd.DataFrame) -> dict:
    s = R.sum()
    return {
        "Üretim (MWh)": s["uretim"],
        "GÖP satış (MWh)": s["teklif"],
        "Pozitif sapma (MWh)": R["sapma"].clip(lower=0).sum(),
        "Negatif sapma (MWh)": -R["sapma"].clip(upper=0).sum(),
        "GÖP geliri (TL)": s["gop_gelir"],
        "Poz. dengesizlik geliri (TL)": s["poz_dengesizlik"],
        "Neg. dengesizlik ödemesi (TL)": -s["neg_dengesizlik"],
        "Net gelir (TL)": s["net_gelir"],
        "Dengesizlik maliyeti (TL)": s["dengesizlik_maliyeti"],
        "Birim dengesizlik maliyeti (TL/MWh)": s["dengesizlik_maliyeti"] / s["uretim"],
        "Mükemmel bilgiye göre gelir oranı (%)": 100 * s["net_gelir"] / s["mukemmel"],
        "Ortalama satış fiyatı (TL/MWh)": s["net_gelir"] / s["uretim"],
    }


# ------------------------------------------------------------- strateji araçları
def unit_costs(df: pd.DataFrame) -> pd.DataFrame:
    c = pd.DataFrame(index=df.index)
    c["c_u"] = df["ptf"] - df["poz_df"]
    c["c_o"] = df["neg_df"] - df["ptf"]
    return c


def tau_from_costs(df: pd.DataFrame, idx: pd.DatetimeIndex, window_days=60, by="hour") -> pd.Series:
    """Her teklif günü için, D-2 sonuna kadar gerçekleşmiş fiyatlardan
    saat bazında tau* = E[c_u]/(E[c_u]+E[c_o]) tahmini (kayan pencere)."""
    c = unit_costs(df)
    days = pd.DatetimeIndex(sorted(set(idx.normalize())))
    out = pd.Series(index=idx, dtype=float)
    for d in days:
        lo, hi = d - pd.Timedelta(days=window_days + 1), d - pd.Timedelta(days=1)
        w = c[(c.index >= lo) & (c.index < hi)].dropna()
        if len(w) < 24 * 7:
            continue
        g = w.groupby(w.index.hour).mean()
        tau = (g["c_u"] / (g["c_u"] + g["c_o"])).clip(0.05, 0.95)
        m = idx.normalize() == d
        out[m] = tau.reindex(idx[m].hour).values
    return out


def quantile_at(P: pd.DataFrame, tau: pd.Series) -> pd.Series:
    """Kantil tahminleri arasında doğrusal enterpolasyonla tau kantilini verir."""
    qs = np.array(QUANTILES)
    Q = P[qcols()].values
    t = np.clip(tau.reindex(P.index).fillna(0.5).values, qs[0], qs[-1])
    out = np.array([np.interp(t[i], qs, Q[i]) for i in range(len(t))])
    return pd.Series(out, index=P.index)


def tau_revenue_opt(P: pd.DataFrame, df: pd.DataFrame, cap: float, window_days=56,
                    blocks=((0, 6), (6, 12), (12, 18), (18, 24))) -> pd.Series:
    """Veri güdümlü kantil seçimi: her teklif günü için, son `window_days` gündeki
    örneklem-dışı kantil tahminleri ve gerçekleşen fiyatlarla, her saat bloğunda
    net geliri en yüksek yapan kantil seçilir (üretim hatası ile sistem yönü
    arasındaki korelasyonu da örtük olarak yakalar)."""
    qs = list(QUANTILES)
    cols = qcols()
    g = df["gen"].reindex(P.index)
    ptf, poz, neg = (df[c].reindex(P.index) for c in ("ptf", "poz_df", "neg_df"))
    # her kantil için saatlik net gelir (önceden hesapla)
    rev = {}
    for q, c in zip(qs, cols):
        x = round_lot(P[c].values * cap)
        d = g.values - x
        rev[q] = pd.Series(x * ptf.values + np.where(d >= 0, d * poz.values, d * neg.values), index=P.index)
    rev = pd.DataFrame(rev)
    days = pd.DatetimeIndex(sorted(set(P.index.normalize())))
    tau = pd.Series(index=P.index, dtype=float)
    hours = P.index.hour
    for d in days:
        lo, hi = d - pd.Timedelta(days=window_days + 1), d - pd.Timedelta(days=1)
        wmask = (rev.index >= lo) & (rev.index < hi)
        W = rev[wmask].dropna()
        if len(W) < 24 * 14:
            continue
        today = P.index.normalize() == d
        for a, b in blocks:
            wb = W[(W.index.hour >= a) & (W.index.hour < b)]
            best = wb.sum().idxmax()
            tau[today & (hours >= a) & (hours < b)] = best
    return tau
