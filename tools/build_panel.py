"""Etkileşimli teklif panelinin verisini ve çevrimdışı sürümünü üretir.

Kullanım:  python tools/build_panel.py      (önce: python src/run_pipeline.py)
Çıktılar:
  panel/panel_data.json            – panelin okuduğu 2025 saatlik verisi
  panel/index.html                 – panel_data.json'u aynı klasörden okur (GitHub Pages vb.)
  panel/Edincik_RES_Panel.html     – veri gömülü, çift tıklayınca tarayıcıda açılan tek dosya
Kaynak: panel/panel.src.html (Claude Artifact olarak da yayımlanan sayfa gövdesi).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from config import PROC, QUANTILES, PLANT  # noqa: E402
from forecast import qcols  # noqa: E402

PANEL = ROOT / "panel"
STRATS = {
    "S1": ("S1_naif_D2", "Naif (D-2 aynı saat)"),
    "S2": ("S2_guc_egrisi", "Güç eğrisi"),
    "S3": ("S3_ML_ortalama", "ML nokta tahmini"),
    "S4": ("S4_ML_medyan", "ML medyan (q50)"),
    "S5": ("S5_kantil_maliyet", "Maliyet kantili (önerilen)"),
    "S6": ("S6_kantil_gelir_opt", "Gelir-optimal kantil"),
}


def r(a, n):
    a = np.asarray(a, dtype=float)
    out = np.round(a, n)
    return [None if np.isnan(v) else (int(v) if n == 0 else float(v)) for v in out]


def main():
    df = pd.read_csv(PROC / "hourly.csv", index_col=0, parse_dates=True).loc["2025"]
    P = pd.read_csv(PROC / "forecasts_oos.csv", index_col=0, parse_dates=True).reindex(df.index)
    B = pd.read_csv(PROC / "teklifler.csv", index_col=0, parse_dates=True).reindex(df.index)
    T = pd.read_csv(PROC / "tau.csv", index_col=0, parse_dates=True).reindex(df.index)
    cap = float(PLANT["kurulu_guc_mw"])
    lot = lambda s: np.round(s.clip(0, cap).fillna(0) / 0.1) * 0.1  # noqa: E731
    data = {
        "meta": {"santral": PLANT["ad"], "kurulu_guc_mw": cap, "baslangic": str(df.index[0]),
                 "saat": len(df), "k": 0.03, "kantiller": QUANTILES,
                 "stratejiler": {k: v[1] for k, v in STRATS.items()}},
        "gen": r(df["gen"], 2), "ptf": r(df["ptf"], 2), "smf": r(df["smf"], 2),
        "q": [r(P[c] * cap, 1) for c in qcols()],
        "bid": {k: r(lot(B[v[0]]), 1) for k, v in STRATS.items()},
        "tau": {"S5": r(T["tau_maliyet"], 2), "S6": r(T["tau_gelir_opt"], 2)},
    }
    PANEL.mkdir(exist_ok=True)
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (PANEL / "panel_data.json").write_text(js, encoding="utf-8")
    src = (PANEL / "panel.src.html").read_text(encoding="utf-8")
    head = ('<!doctype html>\n<html lang="tr">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            '<style>body{margin:0}[hidden]{display:none!important}</style>\n</head>\n<body>\n')
    tail = "\n</body>\n</html>\n"
    (PANEL / "index.html").write_text(head + src + tail, encoding="utf-8")
    inline = src.replace("<!--PANEL_DATA-->", "<script>window.PANEL_DATA=" + js + ";</script>")
    (PANEL / "Edincik_RES_Panel.html").write_text(head + inline + tail, encoding="utf-8")
    print("panel_data.json", len(js) // 1024, "KB; Edincik_RES_Panel.html hazır")


if __name__ == "__main__":
    main()
