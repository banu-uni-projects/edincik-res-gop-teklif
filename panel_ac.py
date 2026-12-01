"""Edincik RES GÖP Teklif Paneli'ni varsayılan tarayıcıda açar.

Kullanım:  python panel_ac.py
Panel tek bir HTML dosyasıdır (panel/Edincik_RES_Panel.html); veriler içine gömülüdür.
Grafik kütüphanesi ve yazı tipleri için internet bağlantısı gerekir.
Veriyi yenilemek için önce `python src/run_pipeline.py`, sonra `python tools/build_panel.py`.
"""
import sys
import webbrowser
from pathlib import Path

PANEL = Path(__file__).resolve().parent / "panel" / "Edincik_RES_Panel.html"

if __name__ == "__main__":
    if not PANEL.exists():
        sys.exit("Panel dosyası yok. Önce çalıştırın: python tools/build_panel.py")
    webbrowser.open(PANEL.as_uri())
    print("Panel tarayıcıda açıldı:", PANEL)
