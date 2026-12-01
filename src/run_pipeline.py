"""Uçtan uca çalıştırma: veri -> öznitelik -> tahmin -> teklif -> 2025 uzlaştırma.

Kullanım:  python src/run_pipeline.py
Çıktılar:  data/processed/*.csv, outputs/tables/*.csv, outputs/figures/*.png
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from config import PROC, TAB, PLANT, TEST_START, TEST_END, QUANTILES  # noqa: E402
from load_data import build_hourly  # noqa: E402
from features import build_features  # noqa: E402
from forecast import walk_forward, point_metrics, pinball, coverage, qcols  # noqa: E402
from bidding import settle, summarize, tau_from_costs, quantile_at, tau_revenue_opt  # noqa: E402

WARMUP_START = "2024-11-01"   # Kas-Ara 2024: strateji kalibrasyonu için örneklem-dışı ısınma dönemi


def estimate_capacity(gen: pd.Series) -> float:
    if PLANT.get("kurulu_guc_mw"):
        return float(PLANT["kurulu_guc_mw"])
    return float(np.ceil(gen.quantile(0.9995)))


def main(hourly: pd.DataFrame | None = None, tag: str = ""):
    df = hourly if hourly is not None else build_hourly()
    df.to_csv(PROC / f"hourly{tag}.csv")
    cap = estimate_capacity(df["gen"].dropna())
    print(f"Kurulu güç (tahmini/verilen): {cap:.1f} MW")

    points = ("edincik", "bandirma_borusan")
    X, y = build_features(df, cap, points)
    ws_col = f"ws100_ecmwf_{PLANT['hava_noktasi'][:4]}"

    print("Kayan pencere tahminleri:")
    P = walk_forward(X, y, WARMUP_START, TEST_END, ws_col)
    P.to_csv(PROC / f"forecasts_oos{tag}.csv")

    test = (P.index >= TEST_START) & (P.index <= TEST_END)
    Pt, yt = P[test], y.reindex(P.index)[test]
    ok = yt.notna()
    met = point_metrics(yt[ok], Pt[ok], ["persist48", "climo", "pcurve", "gbm_mean", "q50"])
    met["Pinball_%"] = np.nan
    met.loc["q50", "Pinball_%"] = pinball(yt[ok], Pt[ok])
    met.to_csv(TAB / f"tahmin_metrikleri_2025{tag}.csv")
    coverage(yt[ok], Pt[ok]).to_csv(TAB / f"kantil_kapsama_2025{tag}.csv")
    print(met.round(2))

    # ------------------------------------------------------------ stratejiler
    tau_c = tau_from_costs(df, P.index)
    tau_r = tau_revenue_opt(P, df, cap)
    bids = pd.DataFrame(index=P.index)
    bids["S0_mukemmel_bilgi"] = df["gen"].reindex(P.index)
    bids["S1_naif_D2"] = P["persist48"] * cap
    bids["S2_guc_egrisi"] = P["pcurve"] * cap
    bids["S3_ML_ortalama"] = P["gbm_mean"] * cap
    bids["S4_ML_medyan"] = P["q50"] * cap
    bids["S5_kantil_maliyet"] = quantile_at(P, tau_c) * cap
    bids["S6_kantil_gelir_opt"] = quantile_at(P, tau_r) * cap
    if "kgup" in df and df["kgup"].notna().sum() > 1000:
        bids["R_santral_KGUP"] = df["kgup"].reindex(P.index)
    bids = bids.clip(lower=0, upper=cap)
    bids.to_csv(PROC / f"teklifler{tag}.csv")

    tdf = df.loc[P.index[test]]
    have = tdf[["gen", "ptf", "smf"]].notna().all(axis=1)
    if "R_santral_KGUP" in bids:
        have &= bids.loc[P.index[test], "R_santral_KGUP"].notna()
    tidx = tdf.index[have]

    rows, hourly_res = {}, {}
    for s in bids.columns:
        b = bids.loc[tidx, s].fillna(0)
        R = settle(b, df.loc[tidx])
        rows[s] = summarize(R)
        hourly_res[s] = R
    # S7: S6 + fiyat duyarlı teklif (PTF < 0,1 TL/MWh ise satma)
    R = settle(bids.loc[tidx, "S6_kantil_gelir_opt"].fillna(0), df.loc[tidx], price_floor=0.1)
    rows["S7_kantil_gelir_opt+fiyat_esigi"] = summarize(R)
    hourly_res["S7_kantil_gelir_opt+fiyat_esigi"] = R

    summ = pd.DataFrame(rows).T
    summ.to_csv(TAB / f"strateji_ozet_2025{tag}.csv")
    pd.concat({k: v[["teklif", "sapma", "net_gelir", "dengesizlik_maliyeti"]] for k, v in hourly_res.items()},
              axis=1).round(2).to_csv(PROC / f"uzlastirma_saatlik_2025{tag}.csv")

    monthly = pd.DataFrame({s: r["dengesizlik_maliyeti"].groupby(r.index.month).sum()
                            for s, r in hourly_res.items()})
    monthly.to_csv(TAB / f"aylik_dengesizlik_maliyeti_2025{tag}.csv")
    monthly_net = pd.DataFrame({s: r["net_gelir"].groupby(r.index.month).sum()
                                for s, r in hourly_res.items()})
    monthly_net.to_csv(TAB / f"aylik_net_gelir_2025{tag}.csv")
    pd.DataFrame({"tau_maliyet": tau_c, "tau_gelir_opt": tau_r}).to_csv(PROC / f"tau{tag}.csv")

    # Tanı amaçlı (sonradan bakış): yıl boyu sabit tau ile 2025 sonucu
    sab = []
    for q, c in zip(QUANTILES, qcols()):
        Rq = settle(P.loc[tidx, c] * cap, df.loc[tidx])
        sab.append({"tau": q, "net_MTL": Rq["net_gelir"].sum() / 1e6,
                    "ceza_MTL": Rq["dengesizlik_maliyeti"].sum() / 1e6})
    pd.DataFrame(sab).set_index("tau").to_csv(TAB / f"sabit_tau_expost_2025{tag}.csv")

    info = {"kurulu_guc_mw": cap, "test_saat": int(len(tidx)),
            "ortalama_ptf_2025": float(df.loc[tidx, "ptf"].mean()),
            "kapasite_faktoru_2025": float(df.loc[tidx, "gen"].mean() / cap)}
    json.dump(info, open(TAB / f"bilgi{tag}.json", "w"), ensure_ascii=False, indent=1)
    pd.set_option("display.width", 200)
    print(summ[["Net gelir (TL)", "Dengesizlik maliyeti (TL)", "Birim dengesizlik maliyeti (TL/MWh)",
                "Mükemmel bilgiye göre gelir oranı (%)"]].round(1))
    return df, P, bids, summ, hourly_res


if __name__ == "__main__":
    main()
