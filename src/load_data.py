"""Ham verileri okuyup tek bir saatlik tabloya (data/processed/hourly.csv) dönüştürür.

Girdiler (data/raw/):
  * EPİAŞ Şeffaflık Platformu dışa aktarımları (CSV, ';' ayraçlı, Türkçe sayı biçimi):
      epias_ptf_smf_sdf_<yıl>.csv  – "PTF, SMF ve SDF Listeleme": PTF, SMF,
                                      pozitif/negatif dengesizlik fiyatı, SMF yönü
      epias_uretim_<yıl>Q<n>.csv   – Edincik RES santral bazlı gerçek zamanlı üretim
  * Open-Meteo Previous Runs API (D-1 sayısal hava tahmini):
      openmeteo_prevday1_<nokta>.csv
Tüm zamanlar Türkiye yerel saatidir (UTC+3, yaz saati uygulaması yok).
"""
from __future__ import annotations

import glob

import numpy as np
import pandas as pd

from config import RAW, PROC, K_IMB, DATA_START, TEST_END


def _num(s: pd.Series) -> pd.Series:
    """'3.400,50' -> 3400.5"""
    return pd.to_numeric(s.astype(str).str.replace(".", "", regex=False)
                         .str.replace(",", ".", regex=False), errors="coerce")


def _read_epias(pattern: str) -> pd.DataFrame:
    files = sorted(glob.glob(str(RAW / pattern)))
    if not files:
        raise FileNotFoundError(pattern)
    df = pd.concat([pd.read_csv(f, sep=";", dtype=str, encoding="utf-8-sig") for f in files])
    df["time"] = pd.to_datetime(df["Tarih"] + " " + df["Saat"], format="%d.%m.%Y %H:%M")
    # dışa aktarım dosyaları bitiş gününü de içerdiği için çakışan saatler var
    return df.drop_duplicates("time", keep="first").set_index("time").sort_index()


def load_prices() -> pd.DataFrame:
    p = _read_epias("epias_ptf_smf_sdf_*.csv")
    out = pd.DataFrame(index=p.index)
    out["ptf"] = _num(p["PTF"])
    out["smf"] = _num(p["SMF"])
    out["poz_df_epias"] = _num(p["Pozitif Dengesizlik Fiyatı (TL/MWh)"])
    out["neg_df_epias"] = _num(p["Negatif Dengesizlik Fiyatı (TL/MWh)"])
    out["sistem_yonu"] = p["SMF Yön"].map({"Enerji Açığı": 1, "Enerji Fazlası": -1, "Dengede": 0})
    return out


def load_generation() -> pd.Series:
    g = _read_epias("epias_uretim_*.csv")
    return _num(g["Rüzgar"]).rename("gen")


def _read_om(path) -> pd.DataFrame:
    w = pd.read_csv(path, comment="#")
    w["time"] = pd.to_datetime(w["time"])
    return w.set_index("time").sort_index()


# GÖP kapı kapanışında (D-1 12:30 yerel = 09:30 UTC) elde olan en yeni küresel model
# koşusu D-1 00 UTC koşusudur. Open-Meteo "previous_day1" değeri, geçerlilik
# zamanından 24 saat önceki koşudan gelir; bu koşu yalnızca yerel saat 00-05 için
# D-1 00 UTC veya daha eskidir (3 saatlik koşu yapan modeller dahil). Diğer saatlerde
# daha eski "previous_day2" (48 saat önceki koşu) kullanılır -> bilgi sızıntısı yok.
PREV_DAY1_HOURS = range(0, 6)


def load_weather(point: str) -> pd.DataFrame:
    w1 = _read_om(RAW / f"openmeteo_prevday1_{point}.csv")
    w2 = _read_om(RAW / f"openmeteo_prevday2_{point}.csv").reindex(w1.index)
    use1 = w1.index.hour.isin(PREV_DAY1_HOURS)
    w = w2.copy()
    w.loc[use1] = w1.loc[use1]
    w.columns = [f"{c}__{point}" for c in w.columns]
    return w


def build_hourly(weather_points=("edincik", "bandirma_borusan")) -> pd.DataFrame:
    idx = pd.date_range(DATA_START, TEST_END, freq="h", name="time")
    df = pd.DataFrame(index=idx)
    df = df.join(load_prices()).join(load_generation())

    # Dengesizlik fiyatları – 2025 kuralı; EPİAŞ yayımladığı değerle karşılaştırılır
    df["poz_df"] = np.minimum(df["ptf"], df["smf"]) * (1 - K_IMB)
    df["neg_df"] = np.maximum(df["ptf"], df["smf"]) * (1 + K_IMB)
    err = max((df["poz_df"] - df["poz_df_epias"]).abs().max(),
              (df["neg_df"] - df["neg_df_epias"]).abs().max())
    assert err < 0.01, f"dengesizlik fiyatı formülü EPİAŞ ile uyuşmuyor: {err}"

    for p in weather_points:
        df = df.join(load_weather(p), how="left")
    return df


if __name__ == "__main__":
    h = build_hourly()
    h.to_csv(PROC / "hourly.csv")
    print(h.shape)
    print(h[["ptf", "smf", "poz_df", "neg_df", "gen"]].describe().T.round(2))
