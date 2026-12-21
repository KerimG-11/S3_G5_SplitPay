from collections import defaultdict
from modeller.paylasim import dagit


class BorcHesaplamaMotoru:
    """Net bakiye hesaplama ve borç sadeleştirme motoru (kuruş / tam sayı)."""

    def __init__(self):
        """Durumsuz sınıf: tüm metotlar statiktir, örnek özelliği tutulmaz."""

    @staticmethod
    def net_bakiyeleri_hesapla(uye_idleri, harcamalar, odemeler):
        """Her kişi için (ödediği - payı) + yaptığı ödemeler - aldığı ödemeler.

        Pozitif = alacaklı, negatif = borçlu. Bakiyeler *harcamaya kaydedilen paylardan*
        hesaplanır; sonradan gruba üye eklemek/çıkarmak geçmiş borçları değiştirmez.
        Gruptan ayrılmış kişiler de (kayıtlarda geçtiği sürece) sonuçta görünür.
        """
        bakiyeler = defaultdict(int)
        for kisi_id in uye_idleri:
            bakiyeler[kisi_id] += 0
        for harcama_kaydi in harcamalar:
            for kisi_id, paid in harcama_kaydi["odeyen_tutarlari"].items():
                bakiyeler[kisi_id] += paid
            for kisi_id, owed in harcama_kaydi["paylar"].items():
                bakiyeler[kisi_id] -= owed
        for odeme_kayitlari in odemeler:
            bakiyeler[odeme_kayitlari["from_user_id"]] += odeme_kayitlari["amount_cents"]
            bakiyeler[odeme_kayitlari["to_user_id"]] -= odeme_kayitlari["amount_cents"]
        return dict(bakiyeler)

    @staticmethod
    def borclari_sadelestir(bakiyeler, kullanici_adlari):
        """Açgözlü (greedy) sadeleştirme: en büyük borçlu -> en büyük alacaklı."""
        borclular = sorted(([u, -b] for u, b in bakiyeler.items() if b < 0), key=lambda x: (-x[1], x[0]))
        alacaklilar = sorted(([u, b] for u, b in bakiyeler.items() if b > 0), key=lambda x: (-x[1], x[0]))
        transfers = []
        while borclular and alacaklilar:
            borclular.sort(key=lambda x: (-x[1], x[0]))
            alacaklilar.sort(key=lambda x: (-x[1], x[0]))
            d, c = borclular[0], alacaklilar[0]
            odeme = min(d[1], c[1])
            transfers.append(BorcHesaplamaMotoru._transfer_olustur(d[0], c[0], odeme, kullanici_adlari))
            d[1] -= odeme
            c[1] -= odeme
            if d[1] == 0:
                borclular.pop(0)
            if c[1] == 0:
                alacaklilar.pop(0)
        return transfers

    @staticmethod
    def ikili_borclar(harcamalar, odemeler, kullanici_adlari):
        """Sadeleştirme KAPALI iken: kim kime ne kadar borçlu (ikili net borçlar)."""
        owe = defaultdict(int)  # (borçlu, alacaklı) -> kuruş
        for harcama_kaydi in harcamalar:
            net_deger = defaultdict(int)
            for kisi_id, paid in harcama_kaydi["odeyen_tutarlari"].items():
                net_deger[kisi_id] += paid
            for kisi_id, owed in harcama_kaydi["paylar"].items():
                net_deger[kisi_id] -= owed
            alacaklilar = {u: n for u, n in net_deger.items() if n > 0}
            for borclu, n in net_deger.items():
                if n >= 0 or not alacaklilar:
                    continue
                parcalar = dagit(-n, alacaklilar)
                for alacakli, tutar_metni in parcalar.items():
                    owe[(borclu, alacakli)] += tutar_metni
        for s in odemeler:
            owe[(s["from_user_id"], s["to_user_id"])] -= s["amount_cents"]
        transfers, seen = [], set()
        for (a, b), tutar_metni in list(owe.items()):
            if (a, b) in seen:
                continue
            seen.add((a, b)); seen.add((b, a))
            net_deger = tutar_metni - owe.get((b, a), 0)
            if net_deger > 0:
                transfers.append(BorcHesaplamaMotoru._transfer_olustur(a, b, net_deger, kullanici_adlari))
            elif net_deger < 0:
                transfers.append(BorcHesaplamaMotoru._transfer_olustur(b, a, -net_deger, kullanici_adlari))
        transfers.sort(key=lambda t: (-t["amount_cents"], t["from_user_id"]))
        return transfers

    @staticmethod
    def _transfer_olustur(kimden, to, tutar, isimler):
        return {
            "from_user_id": kimden, "to_user_id": to,
            "from_name": isimler.get(kimden, f"Üye #{kimden}"),
            "to_name": isimler.get(to, f"Üye #{to}"),
            "amount_cents": tutar,
        }
