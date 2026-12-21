import csv

from modeller.para import kurus_girdi_metni
from modeller.paylasim import PAYLASTIRMA_TURLERI


class DisariAktarmaServisi:
    """CSV dışa aktarım (Excel için ';' ayraçlı, UTF-8 BOM)."""

    def __init__(self):
        """Durumsuz sınıf: tüm metotlar statiktir, örnek özelliği tutulmaz."""

    @staticmethod
    def harcamalari_disa_aktar(ozet, yol):
        isimler = ozet["isimler"]
        with open(yol, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Tarih", "Açıklama", "Kategori", "Tutar", "Para Birimi", "Kur",
                        f"Tutar ({ozet['currency']})", "Ödeyen(ler)", "Paylaşım", "Paylar", "Not"])
            for e in ozet["harcamalar"]:
                w.writerow([
                    e["expense_date"], e["description"], e["category"],
                    kurus_girdi_metni(e["amount_cents"]), e["currency"], e["rate"],
                    kurus_girdi_metni(e["total_cents"]),
                    ", ".join(f"{isimler.get(u, u)}: {kurus_girdi_metni(v)}" for u, v in e["odeyen_tutarlari"].items()),
                    PAYLASTIRMA_TURLERI.get(e["split_type"], e["split_type"]),
                    ", ".join(f"{isimler.get(u, u)}: {kurus_girdi_metni(v)}" for u, v in e["paylar"].items()),
                    e["note"],
                ])
        return len(ozet["harcamalar"])

    @staticmethod
    def bakiyeleri_disa_aktar(ozet, yol):
        isimler = ozet["isimler"]
        with open(yol, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Üye", f"Net Bakiye ({ozet['currency']})"])
            for u, b in ozet["bakiyeler"].items():
                w.writerow([isimler.get(u, u), kurus_girdi_metni(b)])
            w.writerow([])
            w.writerow(["Borçlu", "Alacaklı", f"Tutar ({ozet['currency']})"])
            for t in ozet["transferler"]:
                w.writerow([t["from_name"], t["to_name"], kurus_girdi_metni(t["amount_cents"])])
