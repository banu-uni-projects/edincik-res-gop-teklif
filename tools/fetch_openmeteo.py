"""Open-Meteo Previous Runs API'den geçmiş model koşularının tahminlerini indirir.

Kullanım:  python tools/fetch_openmeteo.py
Çıktı:     data/raw/openmeteo_prevday{1,2}_<nokta>.csv

"previous_day1" = geçerlilik zamanından 24 saat önceki koşunun tahmini,
"previous_day2" = 48 saat önceki koşunun tahmini.
src/load_data.py, GÖP kapı kapanışında (D-1 12:30) gerçekten elde olan bilgiyi
taklit etmek için yerel saat 00-05'te day1, diğer saatlerde day2 serisini kullanır.
"""
import json
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
POINTS = {"edincik": (40.3366, 27.8448), "bandirma_borusan": (40.3673, 28.1475)}
VARS = ["wind_speed_10m", "wind_speed_100m", "wind_direction_100m",
        "wind_gusts_10m", "temperature_2m", "surface_pressure"]
MODELS = ["ecmwf_ifs025", "icon_seamless", "gfs_seamless"]


def fetch(name, lat, lon, day, start="2024-03-01", end="2025-12-31"):
    suf = f"_previous_day{day}"
    hourly = ",".join(v + suf for v in VARS)
    url = ("https://previous-runs-api.open-meteo.com/v1/forecast"
           f"?latitude={lat}&longitude={lon}&hourly={hourly}&start_date={start}&end_date={end}"
           f"&timezone=Europe%2FIstanbul&wind_speed_unit=ms&models={','.join(MODELS)}")
    j = json.load(urllib.request.urlopen(url, timeout=120))
    keys = [k for k in j["hourly"] if k != "time"]
    lines = [f"#LOC {name} grid={j['latitude']},{j['longitude']} elev={j['elevation']} previous_day{day}",
             "time," + ",".join(k.replace(suf, "") for k in keys)]
    for i, t in enumerate(j["hourly"]["time"]):
        vals = []
        for k in keys:
            v = j["hourly"][k][i]
            vals.append("" if v is None else str(round(v, 2)))
        lines.append(t + "," + ",".join(vals))
    out = RAW / f"openmeteo_prevday{day}_{name}.csv"
    out.write_text("\n".join(lines) + "\n")
    print(out, len(lines) - 2, "saat")


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    for n, (la, lo) in POINTS.items():
        for day in (1, 2):
            fetch(n, la, lo, day)
