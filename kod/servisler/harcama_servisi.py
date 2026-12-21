import calendar
import sqlite3
from collections import defaultdict
from datetime import date, timedelta

from modeller.varliklar import Kullanici, HarcamaGrubu, HarcamaKaydi, OdemeKaydi
from modeller.para import tutar_ayristir, para_bicimle, PARA_BIRIMLERI
from modeller.borc_hesaplama import BorcHesaplamaMotoru
from modeller.paylasim import dagit, paylari_hesapla


def _sayi(deger):
    """'12,5' / '12.5' / 3 -> float. Yüzde ve pay alanları için."""
    if isinstance(deger, (int, float)):
        sayi = float(deger)
    else:
        metin = (deger or "").strip().replace(",", ".")
        if not metin:
            return 0.0
        try:
            sayi = float(metin)
        except ValueError:
            raise ValueError("Pay/yüzde alanı sayısal olmalıdır.")
    if sayi != sayi or sayi in (float("inf"), float("-inf")):
        raise ValueError("Geçersiz sayı.")
    return sayi


def _kurus(deger):
    """Metin/sayı -> kuruş; boş metin 0 sayılır."""
    if deger is None or (isinstance(deger, str) and not deger.strip()):
        return 0
    return tutar_ayristir(deger)


def tarihi_duzenle(metin) -> str:
    """'15.12.2026', '15/12/2026' veya '2026-12-15' -> ISO. Geçersizse ValueError."""
    if metin is None or not str(metin).strip():
        return date.today().isoformat()
    t = str(metin).strip().replace("/", ".")
    try:
        if "." in t:
            gun, ay, yil = t.split(".")
            return date(int(yil), int(ay), int(gun)).isoformat()
        return date.fromisoformat(t).isoformat()
    except ValueError:
        raise ValueError("Tarih GG.AA.YYYY biçiminde olmalıdır (örn. 15.12.2026).")


def ay_ekle(d: date, n: int, gun: int = None) -> date:
    """d tarihine n ay ekler. Ay kısaysa ayın son gününe iner; `gun` verilirse asıl gün korunur
    (31 Ocak -> 28 Şubat -> 31 Mart; gün 28'e kaymaz)."""
    ay = d.month - 1 + n
    yil, ay = d.year + ay // 12, ay % 12 + 1
    return date(yil, ay, min(gun or d.day, calendar.monthrange(yil, ay)[1]))


def ilerlet(d: date, tekrar: str, gun: int = None) -> date:
    if tekrar == "weekly":
        return d + timedelta(days=7)
    if tekrar == "monthly":
        return ay_ekle(d, 1, gun)
    if tekrar == "yearly":
        return ay_ekle(d, 12, gun)
    raise ValueError("Geçersiz tekrar türü.")


def harcamalari_filtrele(harcamalar, text="", kategori="", uye_kimligi=None, ay=""):
    """Harcama listesini arama/filtre kriterlerine göre süzer (Splitwise arama çubuğu)."""
    text = (text or "").strip().casefold()
    out = []
    for e in harcamalar:
        if text and text not in e["description"].casefold() and text not in (e.get("note") or "").casefold():
            continue
        if kategori and e["category"] != kategori:
            continue
        if uye_kimligi and uye_kimligi not in e["odeyen_tutarlari"] and uye_kimligi not in e["paylar"]:
            continue
        if ay and not e["expense_date"].startswith(ay):
            continue
        out.append(e)
    return out


class HarcamaServisi:
    """GUI ile veri tabanı ve model katmanları arasında iş kurallarını yönetir."""

    def __init__(self, veritabani_yoneticisi):
        self.vt = veritabani_yoneticisi

    # ------------------------------------------------------------------ kullanıcılar
    def kullanici_ekle(self, ad: str, eposta: str = "") -> int:
        kullanici = Kullanici(ad=ad, eposta=eposta)
        try:
            return self.vt.kullanici_olustur(kullanici)
        except sqlite3.IntegrityError:
            raise ValueError("Bu e-posta adresi başka bir kullanıcıya ait.")

    def kullanici_guncelle(self, kullanici_id: int, ad: str, eposta: str = "") -> None:
        u = Kullanici(ad=ad, eposta=eposta)
        try:
            self.vt.kullanici_guncelle(kullanici_id, u.ad, u.eposta)
        except sqlite3.IntegrityError:
            raise ValueError("Bu e-posta adresi başka bir kullanıcıya ait.")

    def kullanici_sil(self, kullanici_id: int) -> None:
        if self.vt.kullanici_kullanimda_mi(kullanici_id):
            raise ValueError("Bu kişinin harcama/ödeme kaydı var; silinemez. Önce ilgili kayıtlar kalıcı silinmelidir.")
        if self.ben_id_getir() == kullanici_id:
            self.vt.ayar_kaydet("me", "")
        self.vt.kullanici_sil(kullanici_id)

    def ben_id_getir(self):
        v = self.vt.ayar_getir("me", "")
        return int(v) if str(v).isdigit() else None

    def beni_ayarla(self, kullanici_id) -> None:
        self.vt.ayar_kaydet("me", kullanici_id or "")

    # ------------------------------------------------------------------ gruplar
    def kullanicilarla_grup_olustur(self, baslik: str, kullanici_idleri=None, grup_turu="Diğer",
                                para_birimi="TRY", borclari_sadelestir=True) -> int:
        grup = HarcamaGrubu(baslik=baslik, grup_turu=grup_turu, para_birimi=para_birimi, borclari_sadelestir=borclari_sadelestir)
        grup_no = self.vt.grup_olustur(grup)
        for kisi_id in kullanici_idleri or []:
            self.vt.gruba_uye_ekle(grup_no, kisi_id)
        self.vt.etkinlik_kaydet(grup_no, f"Grup oluşturuldu: “{grup.baslik}”")
        return grup_no

    def grup_guncelle(self, grup_id, baslik, grup_turu, para_birimi, borclari_sadelestir) -> None:
        g = HarcamaGrubu(baslik=baslik, grup_turu=grup_turu, para_birimi=para_birimi)
        eski = self.vt.grup_getir(grup_id)
        if eski and eski["currency"] != g.para_birimi and self.vt.harcamalari_listele(grup_id):
            raise ValueError("İçinde harcama olan grubun para birimi değiştirilemez.")
        self.vt.grup_guncelle(grup_id, g.baslik, g.grup_turu, g.para_birimi, borclari_sadelestir)
        self.vt.etkinlik_kaydet(grup_id, "Grup ayarları güncellendi.")

    def grup_sil(self, grup_id) -> None:
        if not self.vt.grup_getir(grup_id):
            raise ValueError("Grup bulunamadı.")
        self.vt.grup_sil(grup_id)

    def uye_ekle(self, grup_id: int, kullanici_id: int) -> None:
        if not self.vt.grup_getir(grup_id):
            raise ValueError("Grup bulunamadı.")
        if not self.vt.kullanici_getir(kullanici_id):
            raise ValueError("Kullanıcı bulunamadı.")
        self.vt.gruba_uye_ekle(grup_id, kullanici_id)
        self.vt.etkinlik_kaydet(grup_id, f"{self.vt.kullanici_getir(kullanici_id)['name']} gruba eklendi.")

    def uye_cikar(self, grup_id: int, kullanici_id: int) -> None:
        """Splitwise gibi: bakiyesi sıfır olmayan üye gruptan çıkarılamaz."""
        ozet = self.grup_ozeti_getir(grup_id)
        if ozet["bakiyeler"].get(kullanici_id, 0) != 0:
            raise ValueError("Bakiyesi sıfır olmayan üye gruptan çıkarılamaz. Önce borçlar kapatılmalıdır.")
        kullanici = self.vt.kullanici_getir(kullanici_id)
        self.vt.gruptan_uye_cikar(grup_id, kullanici_id)
        self.vt.etkinlik_kaydet(grup_id, f"{kullanici['name'] if kullanici else kullanici_id} gruptan çıkarıldı.")

    # ------------------------------------------------------------------ harcamalar
    @staticmethod
    def _katilimcilari_belirle(katilimcilar, uye_idleri):
        """None -> grubun tüm üyeleri. Boş liste ise hatadır (kimse seçilmemiş)."""
        if katilimcilar is None:
            return list(uye_idleri)
        if not katilimcilar:
            raise ValueError("Paylaştırma için en az bir kişi seçilmelidir.")
        return list(katilimcilar)

    def _harcama_kaydi_olustur(self, grup_id, aciklama, tutar, odeyenler, paylasim_turu, paylasim_degerleri,
                           katilimcilar, kategori, para_birimi, kur, harcama_tarihi, not_metni, tekrar):
        grup = self.vt.grup_getir(grup_id)
        if not grup:
            raise ValueError("Geçerli bir grup seçilmelidir.")
        uye_idleri = [m["id"] for m in self.vt.grup_uyelerini_getir(grup_id)]
        if not uye_idleri:
            raise ValueError("Grupta hiç üye yok. Önce üye ekleyiniz.")
        para_birimi = para_birimi or grup["currency"]
        if para_birimi not in PARA_BIRIMLERI:
            raise ValueError("Desteklenmeyen para birimi.")
        kur = 1.0 if para_birimi == grup["currency"] else _sayi(kur)
        if kur <= 0:
            raise ValueError("Kur sıfırdan büyük olmalıdır.")

        tutar_kurus = tutar_ayristir(tutar)
        if tutar_kurus <= 0:
            raise ValueError("Harcama tutarı sıfırdan büyük olmalıdır.")
        toplam = int(round(tutar_kurus * kur))
        if toplam <= 0:
            raise ValueError("Harcama tutarı (kurla çarpıldığında) sıfırdan büyük olmalıdır.")

        # --- ödeyenler
        if not odeyenler:
            raise ValueError("Ödeyen üye seçilmelidir.")
        if isinstance(odeyenler, int) and not isinstance(odeyenler, bool):
            odeyen_girdisi = {odeyenler: tutar_kurus}          # tek ödeyen: tutarın tamamı
        else:
            odeyen_girdisi = {int(u): _kurus(v) for u, v in odeyenler.items()}
            odeyen_girdisi = {u: v for u, v in odeyen_girdisi.items() if v}
        if any(v < 0 for v in odeyen_girdisi.values()):
            raise ValueError("Ödeme tutarları negatif olamaz.")
        if sum(odeyen_girdisi.values()) != tutar_kurus:
            fark = (tutar_kurus - sum(odeyen_girdisi.values())) / 100
            raise ValueError(f"Ödeyenlerin toplamı harcama tutarına eşit olmalıdır (fark: {fark:.2f}).")
        for u in odeyen_girdisi:
            if u not in uye_idleri:
                raise ValueError("Ödeyen kişi seçili grubun üyesi olmalıdır.")

        # --- paylar (önce harcama para biriminde hesaplanır)
        values = dict(paylasim_degerleri or {})
        if paylasim_turu == "equal":
            katilimci_listesi = self._katilimcilari_belirle(katilimcilar, uye_idleri)
            if len(set(katilimci_listesi)) != len(katilimci_listesi):
                raise ValueError("Katılımcı listesinde tekrar eden kişi var.")
            degerler = {u: 1 for u in katilimci_listesi}
            girdi_paylari = paylari_hesapla("equal", tutar_kurus, katilimci_listesi)
        elif paylasim_turu == "exact":
            degerler = {int(u): _kurus(v) for u, v in values.items()}
            girdi_paylari = paylari_hesapla("exact", tutar_kurus, list(degerler), degerler)
        elif paylasim_turu in ("percent", "shares"):
            degerler = {int(u): _sayi(v) for u, v in values.items()}
            girdi_paylari = paylari_hesapla(paylasim_turu, tutar_kurus, list(degerler), degerler)
        elif paylasim_turu == "adjustment":
            katilimci_listesi = self._katilimcilari_belirle(katilimcilar, uye_idleri)
            degerler = {int(u): _kurus(v) for u, v in values.items()}
            girdi_paylari = paylari_hesapla("adjustment", tutar_kurus, katilimci_listesi, degerler)
        else:
            raise ValueError("Geçersiz paylaştırma türü.")
        for u in girdi_paylari:
            if u not in uye_idleri:
                raise ValueError("Paylaştırmadaki tüm kişiler grup üyesi olmalıdır.")

        # --- grup para birimine çevir (toplamlar tam tutuyor)
        if toplam == tutar_kurus:
            odeyen_tutarlari, paylar = odeyen_girdisi, girdi_paylari
        else:
            odeyen_tutarlari, paylar = dagit(toplam, odeyen_girdisi), dagit(toplam, girdi_paylari)

        kayit = HarcamaKaydi(grup_id, aciklama, tutar_kurus, odeyen_tutarlari=odeyen_tutarlari, paylar=paylar,
                         paylasim_turu=paylasim_turu, kategori=kategori or "Genel", para_birimi=para_birimi, kur=kur,
                         not_metni=not_metni, harcama_tarihi=tarihi_duzenle(harcama_tarihi),
                         tekrar=tekrar)
        kayit.denetle()
        return kayit

    def harcama_ekle(self, grup_id, aciklama, tutar, odeyenler, paylasim_turu="equal", paylasim_degerleri=None,
                    katilimcilar=None, kategori="Genel", para_birimi=None, kur=1.0, harcama_tarihi=None,
                    not_metni="", tekrar="") -> int:
        kayit = self._harcama_kaydi_olustur(grup_id, aciklama, tutar, odeyenler, paylasim_turu, paylasim_degerleri,
                                     katilimcilar, kategori, para_birimi, kur, harcama_tarihi, not_metni, tekrar)
        sonraki_vade = ilerlet(date.fromisoformat(kayit.harcama_tarihi), kayit.tekrar).isoformat() if kayit.tekrar else None
        hid = self.vt.harcama_olustur(kayit, sonraki_vade)
        self.vt.etkinlik_kaydet(grup_id, f"Harcama eklendi: “{kayit.aciklama}” — "
                                       f"{para_bicimle(kayit.toplam_kurus, self.vt.grup_getir(grup_id)['currency'])}")
        return hid

    def harcama_guncelle(self, harcama_id, aciklama, tutar, odeyenler, paylasim_turu="equal", paylasim_degerleri=None,
                       katilimcilar=None, kategori="Genel", para_birimi=None, kur=1.0, harcama_tarihi=None,
                       not_metni="", tekrar="") -> None:
        eski = self.vt.harcama_getir(harcama_id)
        if not eski:
            raise ValueError("Güncellenecek harcama bulunamadı.")
        kayit = self._harcama_kaydi_olustur(eski["group_id"], aciklama, tutar, odeyenler, paylasim_turu, paylasim_degerleri,
                                     katilimcilar, kategori, para_birimi, kur, harcama_tarihi, not_metni, tekrar)
        sonraki_vade = ilerlet(date.fromisoformat(kayit.harcama_tarihi), kayit.tekrar).isoformat() if kayit.tekrar else None
        self.vt.harcama_guncelle(harcama_id, kayit, sonraki_vade)
        self.vt.etkinlik_kaydet(eski["group_id"], f"Harcama güncellendi: “{kayit.aciklama}”")

    def harcama_sil(self, harcama_id: int) -> None:
        """Yumuşak silme: 'Silinenler' sekmesinden geri alınabilir."""
        e = self.vt.harcama_getir(harcama_id)
        if not e:
            raise ValueError("Silinecek harcama bulunamadı.")
        self.vt.harcama_silindi_ayarla(harcama_id, True)
        self.vt.etkinlik_kaydet(e["group_id"], f"Harcama silindi: “{e['description']}”")

    def harcama_geri_al(self, harcama_id: int) -> None:
        e = self.vt.harcama_getir(harcama_id)
        if not e:
            raise ValueError("Harcama bulunamadı.")
        self.vt.harcama_silindi_ayarla(harcama_id, False)
        self.vt.etkinlik_kaydet(e["group_id"], f"Harcama geri alındı: “{e['description']}”")

    def harcamayi_kalici_sil(self, harcama_id: int) -> None:
        e = self.vt.harcama_getir(harcama_id)
        if e:
            self.vt.harcamayi_kalici_sil(harcama_id)
            self.vt.etkinlik_kaydet(e["group_id"], f"Harcama kalıcı silindi: “{e['description']}”")

    def yorum_ekle(self, harcama_id, kullanici_id, body):
        body = (body or "").strip()
        if not body:
            raise ValueError("Yorum boş bırakılamaz.")
        self.vt.yorum_ekle(harcama_id, kullanici_id, body)

    def tekrarlayanlari_isle(self, bugun=None) -> int:
        """Vadesi gelen tekrarlayan harcamaların kopyalarını oluşturur (uygulama açılışında çalışır)."""
        bugun = bugun or date.today()
        eklenen = 0
        for sablon_kaydi in self.vt.vadesi_gelen_tekrarlayanlari_listele(bugun.isoformat()):
            vade = date.fromisoformat(sablon_kaydi["next_due"])
            asil_gun = date.fromisoformat(sablon_kaydi["expense_date"]).day   # ay sonu kaymasın
            koruma = 0
            while vade <= bugun and koruma < 60:
                kayit = HarcamaKaydi(sablon_kaydi["group_id"], sablon_kaydi["description"], sablon_kaydi["amount_cents"],
                                 odeyen_tutarlari=sablon_kaydi["odeyen_tutarlari"], paylar=sablon_kaydi["paylar"], paylasim_turu=sablon_kaydi["split_type"],
                                 kategori=sablon_kaydi["category"], para_birimi=sablon_kaydi["currency"], kur=sablon_kaydi["rate"],
                                 not_metni=sablon_kaydi["note"], harcama_tarihi=vade.isoformat(), tekrar="")
                self.vt.harcama_olustur(kayit)
                self.vt.etkinlik_kaydet(sablon_kaydi["group_id"], f"Tekrarlayan harcama eklendi: “{sablon_kaydi['description']}”")
                eklenen += 1
                vade = ilerlet(vade, sablon_kaydi["recurrence"], asil_gun)
                koruma += 1
            self.vt.sonraki_vadeyi_ayarla(sablon_kaydi["id"], vade.isoformat())
        return eklenen

    # ------------------------------------------------------------------ ödemeler
    def odeme_kaydet(self, grup_id: int, gonderen_kullanici_id: int, alan_kullanici_id: int, tutar,
                          not_metni: str = "", odeme_tarihi: str = None) -> int:
        uye_idleri = [m["id"] for m in self.vt.grup_uyelerini_getir(grup_id)]
        if gonderen_kullanici_id not in uye_idleri or alan_kullanici_id not in uye_idleri:
            raise ValueError("Ödemeyi yapan ve alan kişiler grubun üyesi olmalıdır.")
        odeme = OdemeKaydi(grup_id, gonderen_kullanici_id, alan_kullanici_id, tutar_ayristir(tutar), not_metni,
                      tarihi_duzenle(odeme_tarihi))
        odeme.denetle()
        odeme_no = self.vt.odeme_kaydet(odeme)
        g = self.vt.grup_getir(grup_id)
        a, b = self.vt.kullanici_getir(gonderen_kullanici_id), self.vt.kullanici_getir(alan_kullanici_id)
        self.vt.etkinlik_kaydet(grup_id, f"Ödeme kaydedildi: {a['name']} → {b['name']} "
                                       f"{para_bicimle(odeme.tutar_kurus, g['currency'])}")
        return odeme_no

    def odeme_sil(self, odeme_id: int, grup_id: int = None) -> None:
        self.vt.odeme_silindi_ayarla(odeme_id, True)
        if grup_id:
            self.vt.etkinlik_kaydet(grup_id, "Bir ödeme kaydı silindi.")

    def odemeyi_kalici_sil(self, odeme_id: int, grup_id: int = None) -> None:
        self.vt.odemeyi_kalici_sil(odeme_id)
        if grup_id:
            self.vt.etkinlik_kaydet(grup_id, "Bir ödeme kaydı kalıcı olarak silindi.")

    def odeme_geri_al(self, odeme_id: int, grup_id: int = None) -> None:
        self.vt.odeme_silindi_ayarla(odeme_id, False)
        if grup_id:
            self.vt.etkinlik_kaydet(grup_id, "Bir ödeme kaydı geri alındı.")

    # ------------------------------------------------------------------ özetler
    def grup_ozeti_getir(self, grup_id: int) -> dict:
        grup = self.vt.grup_getir(grup_id) or {}
        uyeler = self.vt.grup_uyelerini_getir(grup_id)
        harcamalar = self.vt.harcamalari_listele(grup_id)
        odemeler = self.vt.odemeleri_listele(grup_id)

        uye_idleri = [m["id"] for m in uyeler]
        id_ad = {u["id"]: u["name"] for u in self.vt.kullanicilari_listele()}
        bakiyeler = BorcHesaplamaMotoru.net_bakiyeleri_hesapla(uye_idleri, harcamalar, odemeler)
        # Gruptan ayrılmış ve bakiyesi 0 olanlar listeden çıkarılır
        bakiyeler = {u: b for u, b in bakiyeler.items() if u in uye_idleri or b != 0}
        if grup.get("simplify_debts", 1):
            transfers = BorcHesaplamaMotoru.borclari_sadelestir(bakiyeler, id_ad)
        else:
            transfers = BorcHesaplamaMotoru.ikili_borclar(harcamalar, odemeler, id_ad)
        return {
            "grup": grup, "currency": grup.get("currency", "TRY"),
            "uyeler": uyeler, "isimler": id_ad,
            "harcamalar": harcamalar, "odemeler": odemeler,
            "bakiyeler": bakiyeler, "transferler": transfers,
            "toplam_harcama": sum(e["total_cents"] for e in harcamalar),
        }

    def genel_bakis_getir(self, ben_id: int) -> dict:
        """Tüm gruplar üzerinden 'ben' için toplam durum ve kişi bazlı net bakiyeler (para birimi ayrı)."""
        alacak, borc = defaultdict(int), defaultdict(int)
        kisiler = defaultdict(lambda: defaultdict(int))   # uid -> cur -> +alacak / -borç
        gruplar = []
        isimler = {u["id"]: u["name"] for u in self.vt.kullanicilari_listele()}
        for g in self.vt.gruplari_listele():
            uyeler = [m["id"] for m in self.vt.grup_uyelerini_getir(g["id"])]
            if ben_id not in uyeler:
                continue
            harcama_listesi = self.vt.harcamalari_listele(g["id"])
            odeme_kayitlari = self.vt.odemeleri_listele(g["id"])
            bakiye = BorcHesaplamaMotoru.net_bakiyeleri_hesapla(uyeler, harcama_listesi, odeme_kayitlari).get(ben_id, 0)
            gruplar.append({"id": g["id"], "title": g["title"], "currency": g["currency"], "bakiye": bakiye})
            if bakiye > 0:
                alacak[g["currency"]] += bakiye
            elif bakiye < 0:
                borc[g["currency"]] += -bakiye
            for t in BorcHesaplamaMotoru.ikili_borclar(harcama_listesi, odeme_kayitlari, isimler):
                if t["to_user_id"] == ben_id:
                    kisiler[t["from_user_id"]][g["currency"]] += t["amount_cents"]
                elif t["from_user_id"] == ben_id:
                    kisiler[t["to_user_id"]][g["currency"]] -= t["amount_cents"]
        return {"alacak": dict(alacak), "borc": dict(borc), "gruplar": gruplar,
                "kisiler": {u: {c: v for c, v in d.items() if v} for u, d in kisiler.items()
                            if any(d.values())},
                "isimler": isimler}

    def raporlari_getir(self, grup_id: int) -> dict:
        s = self.grup_ozeti_getir(grup_id)
        by_cat, by_month = defaultdict(int), defaultdict(int)
        odenen, pay_tutari = defaultdict(int), defaultdict(int)
        for e in s["harcamalar"]:
            by_cat[e["category"]] += e["total_cents"]
            by_month[e["expense_date"][:7]] += e["total_cents"]
            for u, v in e["odeyen_tutarlari"].items():
                odenen[u] += v
            for u, v in e["paylar"].items():
                pay_tutari[u] += v
        return {"kategoriye_gore": dict(sorted(by_cat.items(), key=lambda x: -x[1])),
                "aya_gore": dict(sorted(by_month.items())),
                "odenen": dict(odenen), "pay_tutari": dict(pay_tutari),
                "toplam": s["toplam_harcama"], "adet": len(s["harcamalar"]),
                "isimler": s["isimler"], "currency": s["currency"]}


# GUI katmanının kullandığı genel adlar
sayi_ayristir = _sayi
kurus_ayristir = _kurus
