"""Proje genel ayarları.

EEM3146 Elektrik Piyasası – Ara Sınav Ödevi
RES için Gün Öncesi Piyasası (GÖP) tahmin ve teklif sistemi.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
OUT = ROOT / "outputs"
FIG = OUT / "figures"
TAB = OUT / "tables"
for _p in (PROC, FIG, TAB):
    _p.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- santral
PLANT = {
    "ad": "EDİNCİK RES",
    "il_ilce": "Balıkesir / Bandırma (Edincik)",
    "enlem": 40.3366,
    "boylam": 27.8448,
    "hava_noktasi": "edincik",    # data/raw/openmeteo_prevday1_<nokta>.csv
    "kurulu_guc_mw": 77.0,        # 30 + 26 + 21 MW (3 faz); veride gözlenen maks. 77,25 MWh/h
}

# ---------------------------------------------------------------- piyasa
# 2025 dengesizlik fiyatlandırması (Dengeleme ve Uzlaştırma Yönetmeliği):
#   Pozitif dengesizlik fiyatı = min(PTF, SMF) * (1 - k)
#   Negatif dengesizlik fiyatı = max(PTF, SMF) * (1 + k)
# k = 0.03; EPİAŞ günlük bülten değerleriyle doğrulandı (25.07.2025).
K_IMB = 0.03
PRICE_CAP_2025 = 3400.0      # TL/MWh, 2025 azami uzlaştırma fiyat limiti
LOT_MWH = 0.1                # GÖP teklif miktar adımı (1 lot = 0.1 MWh)

# ---------------------------------------------------------------- zaman
TZ = "Europe/Istanbul"
DATA_START = "2024-03-01"    # D-1 NWP tahminlerinin başladığı tarih
TEST_START = "2025-01-01"
TEST_END = "2025-12-31 23:00"

# Tahmin kantilleri (olasılıksal tahmin)
QUANTILES = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50,
             0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95]

RANDOM_STATE = 2111506047 % (2**31 - 1)
