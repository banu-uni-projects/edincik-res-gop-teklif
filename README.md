# Edincik RES için GÖP Teklif ve Tahmin Sistemi

**EEM3146 Elektrik Piyasası – Ara Sınav Ödevi (2026-2027 Güz)**
Eren Kurt – 2111506047 · Bandırma Onyedi Eylül Üniversitesi

Bu depo, Bandırma'daki 77 MW'lık **Edincik RES** için gün öncesi piyasasına (GÖP) saatlik
satış teklifi üreten olasılıksal tahmin ve teklif sistemini içerir. Sistem 2025 yılının
8.760 saatinde, her gün yalnızca o gün bilinebilecek bilgiyle (örneklem dışı) sınanmıştır.

## 2025 sonuçları

| Strateji | Net gelir (mn TL) | Dengesizlik maliyeti (mn TL) | Birim maliyet (TL/MWh) | Mükemmel bilgiye oran |
|---|---:|---:|---:|---:|
| S0 Mükemmel bilgi (üst sınır) | 582,17 | 0,06 | 0,3 | %100,0 |
| S1 Naif (D-2 aynı saat) | 519,25 | 62,98 | 279,3 | %89,2 |
| S2 Ampirik güç eğrisi | 548,48 | 33,75 | 149,7 | %94,2 |
| S3 ML nokta tahmini | 555,00 | 27,22 | 120,7 | %95,3 |
| S4 ML medyan | 555,74 | 26,49 | 117,5 | %95,5 |
| **S5 Maliyet kantili (önerilen)** | **555,88** | **26,35** | **116,8** | **%95,5** |
| S6 Gelir-optimal kantil | 555,90 | 26,33 | 116,7 | %95,5 |
| S7 S6 + fiyat eşiği | 555,90 | 26,33 | 116,7 | %95,5 |

Üretim tahmini (GB medyan) ortalama mutlak hatası: kurulu gücün **%11,1**'i (naif: %31,8).

## Etkileşimli teklif paneli

`panel/` klasöründe sistemin web arayüzü vardır. Bir gün ve teklif stratejisi seçilir; panel o günün
24 saatlik olasılıksal tahminini, GÖP teklifini, gerçekleşen üretimi, PTF/SMF'yi ve saatlik uzlaştırmayı
(GÖP geliri, dengesizlik tutarı, ceza) gösterir. Sabit kantil deneyiyle τ değiştirilip 2025 sonucunun nasıl
değiştiği görülebilir; günün teklif tablosu CSV olarak kopyalanabilir.

- `python panel_ac.py` → paneli varsayılan tarayıcıda açar (ya da `panel/Edincik_RES_Panel.html` dosyasına çift tıklayın).
- `panel/index.html` + `panel/panel_data.json` → bir web sunucusunda / GitHub Pages'te çalışan sürüm.
- Veriyi yenilemek: `python src/run_pipeline.py` ardından `python tools/build_panel.py`.

Panelin hesapladığı yıllık değerler Python uzlaştırma sonuçlarıyla birebir aynıdır (S5: 555,88 mn TL net gelir).

## Sistem

```mermaid
flowchart LR
  A[EPİAŞ üretim<br/>D-2 sonuna kadar] --> F[1. Öznitelik üretimi<br/>76 öznitelik]
  W[Open-Meteo, kapanıştan önce<br/>yayımlanmış tahminler<br/>ECMWF · ICON · GFS] --> F
  F --> M[2. Olasılıksal tahmin<br/>19 kantil, GB, aylık yeniden eğitim]
  P[EPİAŞ fiyatlar<br/>PTF, SMF, DF] --> T[3. Kantil seçimi τ<br/>S5 / S6]
  M --> T --> B[4. Teklif<br/>x = F⁻¹ τ · 77 MW]
  B --> G[GÖP · D-1 12:30] --> U[Uzlaştırma<br/>PozDF / NegDF]
  R[Gerçekleşen üretim] --> U
```

**Dengesizlik fiyatları (2025, k = 0,03):**
PozDF = min(PTF, SMF)·(1−k), NegDF = max(PTF, SMF)·(1+k).
Formül EPİAŞ'ın yayımladığı fiyatlarla 2024–2025'in tüm saatlerinde 0,01 TL/MWh içinde örtüşür.

**Optimal teklif (newsvendor):** x\* = F⁻¹(τ\*), τ\* = E[c_u] / (E[c_u] + E[c_o]),
c_u = PTF − PozDF (fazla üretim maliyeti), c_o = NegDF − PTF (eksik üretim maliyeti).

## Klasör yapısı

```
data/raw/          EPİAŞ CSV dışa aktarımları + Open-Meteo geçmiş koşu tahminleri (ham)
data/processed/    birleşik saatlik tablo, örneklem-dışı tahminler, teklifler, uzlaştırma
src/config.py      santral, piyasa ve model ayarları
src/load_data.py   ham verileri okuma, dengesizlik fiyatı doğrulaması
src/features.py    D-1 12:00 bilgi kümesine uygun öznitelikler
src/forecast.py    referans modeller + gradyan artırma kantil regresyonu, walk-forward
src/bidding.py     teklif stratejileri ve uzlaştırma (gelir/dengesizlik) hesabı
src/run_pipeline.py uçtan uca çalıştırma
src/make_figures.py rapor şekilleri
tools/             veri indirme betikleri, panel derleme betiği
panel/             etkileşimli web paneli (panel_ac.py ile açılır)
outputs/tables/    sonuç tabloları (CSV)
outputs/figures/   şekiller (PNG)
```

## Çalıştırma

```bash
pip install -r requirements.txt
python src/run_pipeline.py      # ~10-20 dk (14 ay × 20 model, aylık yeniden eğitim)
python src/make_figures.py
```

Ham veriler depoda hazırdır. Hava tahminlerini yeniden indirmek için `python tools/fetch_openmeteo.py`.
EPİAŞ verileri Şeffaflık Platformu arayüzünden CSV olarak alınmıştır; API ile almak isteyenler
`tools/fetch_epias.py` betiğini kendi kullanıcı bilgileriyle (ortam değişkeni) kullanabilir.

## Veri kaynakları

- EPİAŞ Şeffaflık Platformu – Gerçek Zamanlı Üretim (Edincik RES), PTF, SMF ve SDF Listeleme: <https://seffaflik.epias.com.tr>
- Open-Meteo Previous Runs API: <https://open-meteo.com/en/docs/previous-runs-api>. GÖP kapı kapanışında (D-1 12:30)
  elde olan bilgiyi taklit etmek için yerel saat 00–05'te "previous_day1" (24 saat önceki koşu), 06–23'te
  "previous_day2" (48 saat önceki koşu) kullanılır; böylece hiçbir tahmin kapı kapanışından sonra yayımlanmış değildir.

## Varsayımlar

Santral GÖP'te kendi adına satış yapan, kendi dengesizliğinden sorumlu ve fiyat alıcı bir katılımcıdır.
GİP, KÜPST, YEKDEM ve ikili anlaşmalar kapsam dışıdır. Uzlaştırmada gerçek zamanlı üretim kullanılmıştır.

## Yapay zekâ kullanımı

Kod, analiz ve rapor taslağı Anthropic'in Claude yapay zekâ asistanı (Claude Opus 5.5) ile hazırlanmıştır;
ayrıntılar raporun kaynakça bölümündedir.
