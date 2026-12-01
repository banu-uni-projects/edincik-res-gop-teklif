"""Olasılıksal gün öncesi RES üretim tahmini – aylık kayan pencere (walk-forward).

Modeller
  * persist48 : D-2 aynı saat (naif referans)
  * climo     : son 60 günün saat bazlı ortalaması (klimatoloji)
  * pcurve    : ECMWF 100 m rüzgâr hızı -> kapasite faktörü, izotonik güç eğrisi
  * gbm_mean  : Gradient Boosting (kare hata) – nokta tahmin
  * gbm_q*    : Gradient Boosting (pinball/kantil kaybı) – 19 kantil

Her test ayı M için model, M'den önceki (D-1 bilgi kümesine uygun) tüm verilerle
yeniden eğitilir; tahmin edilen ayın verisi eğitimde hiç görülmez.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.isotonic import IsotonicRegression

from config import QUANTILES, RANDOM_STATE

GBM_PARAMS = dict(max_iter=250, learning_rate=0.05, max_leaf_nodes=31,
                  min_samples_leaf=60, l2_regularization=1.0,
                  early_stopping=False, random_state=RANDOM_STATE % (2**32))


def _gbm(loss="squared_error", q=None):
    p = dict(GBM_PARAMS)
    if loss == "quantile":
        return HistGradientBoostingRegressor(loss="quantile", quantile=q, **p)
    return HistGradientBoostingRegressor(loss=loss, **p)


def month_starts(first, last):
    return pd.date_range(pd.Timestamp(first).to_period("M").to_timestamp(),
                         pd.Timestamp(last), freq="MS")


def walk_forward(X: pd.DataFrame, y: pd.Series, first_test: str, last_test: str,
                 ws_col: str, min_train_days: int = 60, verbose=True) -> pd.DataFrame:
    """Aylık yeniden eğitimle örneklem-dışı tahminler üretir."""
    out = []
    valid = y.notna()
    for ms in month_starts(first_test, last_test):
        me = ms + pd.offsets.MonthBegin(1)
        cutoff = ms - pd.Timedelta(days=1)        # D-1 12:00 -> en geç D-2 sonu bilinir
        tr = (X.index < cutoff) & valid
        te = (X.index >= ms) & (X.index < me) & (X.index <= pd.Timestamp(last_test))
        if tr.sum() < min_train_days * 24 or te.sum() == 0:
            continue
        Xtr, ytr, Xte = X[tr], y[tr], X[te]
        P = pd.DataFrame(index=Xte.index)

        # --- referans modeller
        P["persist48"] = Xte["cf_lag48"].values
        recent = ytr[ytr.index >= cutoff - pd.Timedelta(days=60)]
        P["climo"] = recent.groupby(recent.index.hour).mean().reindex(Xte.index.hour).values
        ok = Xtr[ws_col].notna()
        iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip")
        iso.fit(Xtr.loc[ok, ws_col].clip(0, 30), ytr[ok])
        P["pcurve"] = iso.predict(Xte[ws_col].fillna(Xtr[ws_col].median()).clip(0, 30))

        # --- makine öğrenmesi
        m = _gbm().fit(Xtr, ytr)
        P["gbm_mean"] = m.predict(Xte)
        qs = []
        for q in QUANTILES:
            mq = _gbm("quantile", q).fit(Xtr, ytr)
            qs.append(mq.predict(Xte))
        Q = np.sort(np.clip(np.column_stack(qs), 0, 1), axis=1)   # kantil kesişmesi düzeltme
        for j, q in enumerate(QUANTILES):
            P[f"q{int(round(q * 100)):02d}"] = Q[:, j]
        P[["persist48", "climo", "pcurve", "gbm_mean"]] = P[["persist48", "climo", "pcurve", "gbm_mean"]].clip(0, 1)
        P["train_end"] = cutoff
        out.append(P)
        if verbose:
            print(f"  {ms:%Y-%m}: eğitim {tr.sum():5d} saat, test {te.sum():4d} saat")
    return pd.concat(out)


def qcols():
    return [f"q{int(round(q * 100)):02d}" for q in QUANTILES]


def point_metrics(y: pd.Series, P: pd.DataFrame, cols) -> pd.DataFrame:
    rows = []
    for c in cols:
        e = (P[c] - y).dropna()
        rows.append({"model": c, "MAE_%": 100 * e.abs().mean(), "RMSE_%": 100 * np.sqrt((e ** 2).mean()),
                     "Bias_%": 100 * e.mean(), "n": len(e)})
    return pd.DataFrame(rows).set_index("model")


def pinball(y: pd.Series, P: pd.DataFrame) -> float:
    L = []
    for q, c in zip(QUANTILES, qcols()):
        d = y - P[c]
        L.append(np.maximum(q * d, (q - 1) * d).mean())
    return 100 * float(np.mean(L))


def coverage(y: pd.Series, P: pd.DataFrame) -> pd.Series:
    return pd.Series({c: float((y <= P[c]).mean()) for c in qcols()})
