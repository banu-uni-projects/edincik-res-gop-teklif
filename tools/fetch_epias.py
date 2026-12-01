"""(İsteğe bağlı) EPİAŞ Şeffaflık API'sinden verileri doğrudan çeker.

Bu çalışmadaki EPİAŞ verileri Şeffaflık Platformu arayüzünden CSV olarak dışa
aktarılmıştır (data/raw/epias_*.csv). Bu betik aynı verileri API ile almak
isteyenler içindir. Kimlik bilgileri koda yazılmaz; ortam değişkenlerinden okunur:

    set EPIAS_USER=eposta@ornek.com      (Windows)   export EPIAS_USER=...  (Linux/macOS)
    set EPIAS_PASS=********
    python tools/fetch_epias.py --santral-id <powerPlantId>

Santral kimliği için: GET /v1/generation/data/powerplant-list
"""
import argparse
import json
import os
import urllib.parse
import urllib.request

BASE = "https://seffaflik.epias.com.tr/electricity-service"


def tgt():
    data = urllib.parse.urlencode({"username": os.environ["EPIAS_USER"],
                                   "password": os.environ["EPIAS_PASS"]}).encode()
    req = urllib.request.Request("https://giris.epias.com.tr/cas/v1/tickets", data=data,
                                 headers={"Content-Type": "application/x-www-form-urlencoded",
                                          "Accept": "text/plain"})
    return urllib.request.urlopen(req, timeout=60).read().decode().strip()


def post(path, body, ticket):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json",
                                          "TGT": ticket})
    return json.load(urllib.request.urlopen(req, timeout=120))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--santral-id", type=int, required=True)
    ap.add_argument("--yil", type=int, default=2025)
    a = ap.parse_args()
    t = tgt()
    s, e = f"{a.yil}-01-01T00:00:00+03:00", f"{a.yil}-12-31T23:00:00+03:00"
    out = {
        "ptf": post("/v1/markets/dam/data/mcp", {"startDate": s, "endDate": e}, t),
        "smf": post("/v1/markets/bpm/data/system-marginal-price", {"startDate": s, "endDate": e}, t),
        "uretim": post("/v1/generation/data/realtime-generation",
                       {"startDate": s, "endDate": e, "powerPlantId": a.santral_id}, t),
    }
    for k, v in out.items():
        with open(f"data/raw/api_{k}_{a.yil}.json", "w", encoding="utf-8") as f:
            json.dump(v, f, ensure_ascii=False)
        print(k, "kaydedildi")


if __name__ == "__main__":
    main()
