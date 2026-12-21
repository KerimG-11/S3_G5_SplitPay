# Standart Python kütüphaneleri kullanılmıştır (tkinter, sqlite3, abc, datetime, csv).
import os
import sys

ANA_DIZIN = os.path.dirname(os.path.abspath(__file__))
if ANA_DIZIN not in sys.path:
    sys.path.insert(0, ANA_DIZIN)

from veritabani.veritabani_yoneticisi import VeritabaniYoneticisi
from servisler.harcama_servisi import HarcamaServisi


def main():
    vt_yolu = os.environ.get("SPLITPAY_DB", os.path.join(ANA_DIZIN, "splitpay.db"))
    vt = VeritabaniYoneticisi(vt_yolu=vt_yolu)
    vt.ornek_veri_ekle()
    servis = HarcamaServisi(veritabani_yoneticisi=vt)
    eklenen = servis.tekrarlayanlari_isle()   # vadesi gelen tekrarlayan harcamaları ekler

    try:
        from arayuz.ana_pencere import SplitPayUygulamasi
    except ModuleNotFoundError as exc:
        if exc.name and exc.name.startswith("tkinter"):
            sys.exit("Bu Python kurulumunda tkinter yok. Linux'ta 'sudo apt install python3-tk' ile kurun.")
        raise
    app = SplitPayUygulamasi(veritabani_yoneticisi=vt, harcama_servisi=servis)
    if eklenen:
        app.after(500, lambda: app.bildirim_goster(f"{eklenen} tekrarlayan harcama otomatik eklendi", ms=6000))
    app.mainloop()


if __name__ == "__main__":
    main()
