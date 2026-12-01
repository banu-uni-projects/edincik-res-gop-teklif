"""Tahmin modeli için öznitelik (feature) üretimi.

Bilgi kümesi kuralı (sızıntı yok): D günü için teklifler D-1 günü saat 12:00'de
GÖP kapanışında verilir. O anda bilinenler:
  * Kapı kapanışından önce yayımlanmış sayısal hava tahminleri (Open-Meteo
    previous_day1 / previous_day2 birleşimi, bkz. load_data.load_weather;
    gerçek işletmedeki D-1 00 UTC koşusundan daha eski -> temkinli),
  * Santral üretimi en geç D-2 23:00'e kadar (EPİAŞ santral bazlı veriler bir
    önceki güne kadar yayımlanır).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MODELS = ["ecmwf_ifs025", "icon_seamless", "gfs_seamless"]


def _col(df, var, model, point):
    return f"{var}_{model}__{point}"


def weather_features(df: pd.DataFrame, points) -> pd.DataFrame:
    F = pd.DataFrame(index=df.index)
    for p in points:
        ws_all = []
        for m in MODELS:
            ws100 = df[_col(df, "wind_speed_100m", m, p)]
            ws10 = df[_col(df, "wind_speed_10m", m, p)]
            wd = np.deg2rad(df[_col(df, "wind_direction_100m", m, p)])
            T = df[_col(df, "temperature_2m", m, p)]
            P = df[_col(df, "surface_pressure", m, p)]
            key = f"{m.split('_')[0]}_{p[:4]}"
            F[f"ws100_{key}"] = ws100
            F[f"ws10_{key}"] = ws10
            F[f"u100_{key}"] = -ws100 * np.sin(wd)
            F[f"v100_{key}"] = -ws100 * np.cos(wd)
            F[f"shear_{key}"] = ws100 / ws10.clip(lower=0.5)
            rho = (P * 100) / (287.05 * (T + 273.15))
            F[f"pdens_{key}"] = 0.5 * rho * ws100.clip(upper=25) ** 3 / 1000.0
            # Komşu saatler: D+1 00:00 değeri (previous_day1) kapı kapanışından sonra
            # yayımlanmış bir koşudan gelebileceği için gün sınırı aşılmaz.
            m1 = ws100.shift(1)
            p1 = ws100.shift(-1).where(df.index.hour != 23)
            F[f"ws100_m1_{key}"] = m1
            F[f"ws100_p1_{key}"] = p1
            F[f"ws100_r3_{key}"] = pd.concat([m1, ws100, p1], axis=1).mean(axis=1)
            g = df.get(_col(df, "wind_gusts_10m", m, p))
            if g is not None and g.notna().mean() > 0.5:
                F[f"gust_{key}"] = g
            ws_all.append(ws100)
            if m == "ecmwf_ifs025":
                F[f"temp_{p[:4]}"] = T
                F[f"wdsin_{p[:4]}"] = np.sin(wd)
                F[f"wdcos_{p[:4]}"] = np.cos(wd)
        W = pd.concat(ws_all, axis=1)
        F[f"ws100_ensmean_{p[:4]}"] = W.mean(axis=1)
        F[f"ws100_ensstd_{p[:4]}"] = W.std(axis=1)
    return F


def calendar_features(idx: pd.DatetimeIndex) -> pd.DataFrame:
    F = pd.DataFrame(index=idx)
    h = idx.hour
    doy = idx.dayofyear
    F["hour"] = h
    F["h_sin"] = np.sin(2 * np.pi * h / 24)
    F["h_cos"] = np.cos(2 * np.pi * h / 24)
    F["d_sin"] = np.sin(2 * np.pi * doy / 365.25)
    F["d_cos"] = np.cos(2 * np.pi * doy / 365.25)
    return F


def lag_features(cf: pd.Series) -> pd.DataFrame:
    """Sadece D-2 sonuna kadar bilinen üretimden türetilen gecikmeler."""
    idx = cf.index
    F = pd.DataFrame(index=idx)
    F["cf_lag48"] = cf.shift(48)                         # D-2 aynı saat
    daily = cf.groupby(idx.normalize()).mean()
    d2 = idx.normalize() - pd.Timedelta(days=2)
    F["cf_d2_mean"] = daily.reindex(d2).values            # D-2 günlük ortalama
    last = cf.reindex(idx.normalize() - pd.Timedelta(hours=25))  # D-2 23:00
    F["cf_last_known"] = last.values
    return F


def build_features(df: pd.DataFrame, cap_mw: float, points) -> tuple[pd.DataFrame, pd.Series]:
    cf = (df["gen"] / cap_mw).clip(0, 1.05)
    X = pd.concat([weather_features(df, points), calendar_features(df.index), lag_features(cf)], axis=1)
    return X, cf
