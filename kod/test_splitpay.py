import csv
import os
import tempfile
import unittest
from datetime import date

from modeller.varliklar import Kullanici, HarcamaGrubu, HarcamaKaydi, TemelVarlik
from modeller.para import tutar_ayristir, para_bicimle
from modeller.borc_hesaplama import BorcHesaplamaMotoru
from modeller.paylasim import dagit, paylari_hesapla
from veritabani.veritabani_yoneticisi import VeritabaniYoneticisi
from servisler.harcama_servisi import HarcamaServisi, harcamalari_filtrele, ay_ekle
from servisler.disari_aktarma_servisi import DisariAktarmaServisi


class TemelTest(unittest.TestCase):
    def setUp(self):
        self.gecici_dosya = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        self.gecici_dosya.close()
        self.vt = VeritabaniYoneticisi(vt_yolu=self.gecici_dosya.name)
        self.servis = HarcamaServisi(self.vt)

    def tearDown(self):
        os.remove(self.gecici_dosya.name)

    def uc_kisilik_grup(self, **kw):
        self.a = self.servis.kullanici_ekle("Ali", "ali@x.com")
        self.b = self.servis.kullanici_ekle("Berk", "berk@x.com")
        self.c = self.servis.kullanici_ekle("Can", "can@x.com")
        self.g = self.servis.kullanicilarla_grup_olustur("Test", [self.a, self.b, self.c], **kw)
        return self.g


class TestPara(unittest.TestCase):
    def test_ayristirma(self):
        cases = {"12": 1200, "12,5": 1250, "12.5": 1250, "1.234,56": 123456, "1,234.56": 123456,
                 "1.250": 125000, "1.250.000": 125000000, "0,01": 1, "₺ 99": 9900}
        for text, expected in cases.items():
            self.assertEqual(tutar_ayristir(text), expected, text)

    def test_gecersiz_ayristirma(self):
        for bad in ["", "abc", "nan", "inf", "1e5", "--1", None]:
            with self.assertRaises(ValueError, msg=str(bad)):
                tutar_ayristir(bad)

    def test_bicim(self):
        self.assertEqual(para_bicimle(123456), "1.234,56 ₺")
        self.assertEqual(para_bicimle(-5), "-0,05 ₺")
        self.assertEqual(para_bicimle(1000, "USD"), "$10,00")


class TestPaylasim(unittest.TestCase):
    def test_dagitim_toplami_tam(self):
        for toplam in (1, 100, 1000, 9999, 100001):
            for n in (1, 2, 3, 7):
                self.assertEqual(sum(dagit(toplam, {i: 1 for i in range(n)}).values()), toplam)

    def test_esit_bolme_kalani(self):
        self.assertEqual(sorted(paylari_hesapla("equal", 100, [1, 2, 3]).values()), [33, 33, 34])

    def test_yuzde_pay_tam_tutar_ayarlama(self):
        self.assertEqual(paylari_hesapla("percent", 1000, [], {1: 70, 2: 30}), {1: 700, 2: 300})
        self.assertEqual(paylari_hesapla("shares", 900, [], {1: 2, 2: 1}), {1: 600, 2: 300})
        self.assertEqual(paylari_hesapla("exact", 1000, [], {1: 250, 2: 750}), {1: 250, 2: 750})
        # 1000: A +100 fazla; kalan 900 eşit -> A 550, B 450
        self.assertEqual(paylari_hesapla("adjustment", 1000, [1, 2], {1: 100}), {1: 550, 2: 450})

    def test_hatalar(self):
        with self.assertRaises(ValueError): paylari_hesapla("exact", 1000, [], {1: 500})
        with self.assertRaises(ValueError): paylari_hesapla("percent", 1000, [], {1: 50, 2: 40})
        with self.assertRaises(ValueError): paylari_hesapla("equal", 1000, [])
        with self.assertRaises(ValueError): paylari_hesapla("adjustment", 1000, [1, 2], {1: 2000})


class TestVarliklar(unittest.TestCase):
    def test_kullanici(self):
        self.assertTrue(Kullanici("Deneme", "deneme@splitpay.local").dogrula())
        self.assertTrue(Kullanici("Eposta Yok").dogrula())
        with self.assertRaises(ValueError): Kullanici("", "a@b.co")
        with self.assertRaises(ValueError): Kullanici("X", "gecersiz")

    def test_kimlik_dogrulama(self):
        with self.assertRaises(ValueError): Kullanici("X", kimlik=0)
        with self.assertRaises(ValueError): Kullanici("X", kimlik=True)

    def test_grupta_tekrar_uye_olmaz(self):
        g = HarcamaGrubu("G")
        u = Kullanici("A", "a@b.co", kimlik=1)
        self.assertTrue(g.uye_ekle(u))
        self.assertFalse(g.uye_ekle(Kullanici("A", "a@b.co", kimlik=1)))
        self.assertTrue(g.uye_ekle(Kullanici("B", "b@b.co", kimlik=2)))
        self.assertEqual(len(g.uyeler), 2)

    def test_soyut_sinif(self):
        with self.assertRaises(TypeError): TemelVarlik()

    def test_harcama_kurallari(self):
        with self.assertRaises(ValueError): HarcamaKaydi(1, "x", -50)
        with self.assertRaises(ValueError): HarcamaKaydi(1, "  ", 50)
        with self.assertRaises(ValueError): HarcamaKaydi(1, "x", 5.5)
        kayit = HarcamaKaydi(1, "x", 100, odeyen_tutarlari={1: 100}, paylar={1: 60, 2: 40})
        self.assertTrue(kayit.dogrula())
        kayit.paylar = {1: 60, 2: 30}
        self.assertFalse(kayit.dogrula())


class TestMotor(unittest.TestCase):
    def test_bakiyeler_kayitli_paylari_kullanir(self):
        harcama_kaydi = [{"odeyen_tutarlari": {1: 3000}, "paylar": {1: 1000, 2: 1000, 3: 1000}}]
        bakiye = BorcHesaplamaMotoru.net_bakiyeleri_hesapla([1, 2, 3], harcama_kaydi, [])
        self.assertEqual(bakiye, {1: 2000, 2: -1000, 3: -1000})
        self.assertEqual(sum(bakiye.values()), 0)

    def test_sadelestirme_en_kisa_zincir(self):
        # A->B 10, B->C 10 zinciri tek transfere (A->C) iner
        harcama_kaydi = [{"odeyen_tutarlari": {2: 1000}, "paylar": {1: 1000}}, {"odeyen_tutarlari": {3: 1000}, "paylar": {2: 1000}}]
        bakiye = BorcHesaplamaMotoru.net_bakiyeleri_hesapla([1, 2, 3], harcama_kaydi, [])
        tr = BorcHesaplamaMotoru.borclari_sadelestir(bakiye, {})
        self.assertEqual(len(tr), 1)
        self.assertEqual((tr[0]["from_user_id"], tr[0]["to_user_id"], tr[0]["amount_cents"]), (1, 3, 1000))
        pw = BorcHesaplamaMotoru.ikili_borclar(harcama_kaydi, [], {})
        self.assertEqual(len(pw), 2)

    def test_odeme_bakiyeyi_sifirlar(self):
        harcama_kaydi = [{"odeyen_tutarlari": {1: 1000}, "paylar": {1: 500, 2: 500}}]
        odeme_kayitlari = [{"from_user_id": 2, "to_user_id": 1, "amount_cents": 500}]
        self.assertTrue(all(v == 0 for v in BorcHesaplamaMotoru.net_bakiyeleri_hesapla([1, 2], harcama_kaydi, odeme_kayitlari).values()))


class TestServis(TemelTest):
    def test_ornek_veri_ve_bakiyeler(self):
        self.vt.ornek_veri_ekle()
        s = self.servis.grup_ozeti_getir(1)
        # 2400 + 900 = 3300 -> kişi başı 1100
        kimlikler = [m["id"] for m in s["uyeler"]]
        self.assertEqual([s["bakiyeler"][i] for i in kimlikler], [130000, -20000, -110000])
        self.assertEqual(len(s["transferler"]), 2)
        self.servis.odeme_kaydet(1, kimlikler[2], kimlikler[0], "1100")
        s = self.servis.grup_ozeti_getir(1)
        self.assertEqual(s["bakiyeler"][kimlikler[2]], 0)
        self.assertEqual(s["bakiyeler"][kimlikler[0]], 20000)
        self.vt.ornek_veri_ekle()  # ikinci kez eklememeli
        self.assertEqual(len(self.vt.gruplari_listele()), 1)

    def test_yeni_uye_gecmisi_degistirmez(self):
        self.uc_kisilik_grup()
        self.servis.harcama_ekle(self.g, "Market", "300", self.a)
        d = self.servis.kullanici_ekle("Deniz", "d@x.com")
        self.servis.uye_ekle(self.g, d)
        s = self.servis.grup_ozeti_getir(self.g)
        self.assertEqual(s["bakiyeler"][d], 0)            # eski harcamaya sonradan paylanmaz
        self.assertEqual(s["bakiyeler"][self.a], 20000)

    def test_coklu_odeyen_ve_yuzde(self):
        self.uc_kisilik_grup()
        self.servis.harcama_ekle(self.g, "Akşam yemeği", "1000", {self.a: "600", self.b: "400"},
                             "percent", {self.a: 50, self.b: 30, self.c: 20})
        s = self.servis.grup_ozeti_getir(self.g)
        self.assertEqual(s["bakiyeler"], {self.a: 10000, self.b: 10000, self.c: -20000})

    def test_tum_paylasim_turleri_servis_uzerinden(self):
        self.uc_kisilik_grup()
        e1 = self.servis.harcama_ekle(self.g, "Exact", "100", self.a, "exact", {self.a: "40", self.b: "60"})
        e2 = self.servis.harcama_ekle(self.g, "Shares", "90", self.a, "shares", {self.a: 1, self.b: 2})
        e3 = self.servis.harcama_ekle(self.g, "Adj", "100", self.a, "adjustment", {self.b: "10"})
        e4 = self.servis.harcama_ekle(self.g, "Subset", "10", self.a, "equal", katilimcilar=[self.a, self.b])
        for hid in (e1, e2, e3, e4):
            e = self.vt.harcama_getir(hid)
            self.assertEqual(sum(e["paylar"].values()), e["total_cents"])
            self.assertEqual(sum(e["odeyen_tutarlari"].values()), e["total_cents"])

    def test_dogrulama_hatalari(self):
        self.uc_kisilik_grup()
        out = self.servis.kullanici_ekle("Dışarıdaki", "out@x.com")
        bad = [
            dict(tutar="0", odeyenler=self.a), dict(tutar="-5", odeyenler=self.a), dict(tutar="nan", odeyenler=self.a),
            dict(tutar="abc", odeyenler=self.a), dict(tutar="10", odeyenler=None), dict(tutar="10", odeyenler=out),
            dict(tutar="10", odeyenler={self.a: "5"}),
            dict(tutar="10", odeyenler=self.a, paylasim_turu="exact", paylasim_degerleri={self.a: "3"}),
            dict(tutar="10", odeyenler=self.a, paylasim_turu="exact", paylasim_degerleri={out: "10"}),
            dict(tutar="10", odeyenler=self.a, kategori="Yok"),
            dict(tutar="10", odeyenler=self.a, harcama_tarihi="31-12-2026"),
            dict(tutar="10", odeyenler=self.a, para_birimi="USD", kur="0"),
        ]
        for kw in bad:
            with self.assertRaises(ValueError, msg=str(kw)):
                self.servis.harcama_ekle(self.g, kw.pop("aciklama", "Test"), kw.pop("tutar"), kw.pop("odeyenler"), **kw)
        with self.assertRaises(ValueError): self.servis.harcama_ekle(self.g, "", "10", self.a)
        with self.assertRaises(ValueError): self.servis.harcama_ekle(9999, "x", "10", self.a)
        self.assertEqual(self.vt.harcamalari_listele(self.g), [])

    def test_yabanci_para_birimi(self):
        self.uc_kisilik_grup()
        hid = self.servis.harcama_ekle(self.g, "Otel", "100", self.a, para_birimi="EUR", kur="35,5")
        e = self.vt.harcama_getir(hid)
        self.assertEqual(e["amount_cents"], 10000)
        self.assertEqual(e["total_cents"], 355000)
        self.assertEqual(sum(e["paylar"].values()), 355000)

    def test_guncelleme_odeyen_ve_paylasimi_degistirir(self):
        self.uc_kisilik_grup()
        hid = self.servis.harcama_ekle(self.g, "Market", "300", self.a)
        self.servis.harcama_guncelle(hid, "Market (düzeltildi)", "600", self.b, "exact", {self.a: "100", self.c: "500"})
        e = self.vt.harcama_getir(hid)
        self.assertEqual(e["odeyen_tutarlari"], {self.b: 60000})
        self.assertEqual(e["paylar"], {self.a: 10000, self.c: 50000})
        self.assertIsNotNone(e["updated_at"])

    def test_yumusak_silme_ve_geri_alma(self):
        self.uc_kisilik_grup()
        hid = self.servis.harcama_ekle(self.g, "Market", "300", self.a)
        self.servis.harcama_sil(hid)
        self.assertEqual(self.servis.grup_ozeti_getir(self.g)["toplam_harcama"], 0)
        self.assertEqual(len(self.vt.harcamalari_listele(self.g, silindi=True)), 1)
        self.servis.harcama_geri_al(hid)
        self.assertEqual(self.servis.grup_ozeti_getir(self.g)["toplam_harcama"], 30000)
        self.servis.harcamayi_kalici_sil(hid)
        self.assertIsNone(self.vt.harcama_getir(hid))

    def test_odeme_kurallari(self):
        self.uc_kisilik_grup()
        out = self.servis.kullanici_ekle("Dış", "o@x.com")
        for args in [(self.a, self.a, "5"), (self.a, self.b, "0"), (self.a, self.b, "-1"), (self.a, out, "5"),
                     (self.a, self.b, "x")]:
            with self.assertRaises(ValueError, msg=str(args)):
                self.servis.odeme_kaydet(self.g, *args)
        odeme_no = self.servis.odeme_kaydet(self.g, self.b, self.a, "50,25", "Nakit")
        self.assertEqual(self.servis.grup_ozeti_getir(self.g)["bakiyeler"][self.b], 5025)
        self.servis.odeme_sil(odeme_no, self.g)
        self.assertEqual(self.servis.grup_ozeti_getir(self.g)["bakiyeler"][self.b], 0)
        self.servis.odeme_geri_al(odeme_no, self.g)
        self.assertEqual(self.servis.grup_ozeti_getir(self.g)["bakiyeler"][self.b], 5025)

    def test_uye_cikarma_kurallari(self):
        self.uc_kisilik_grup()
        self.servis.harcama_ekle(self.g, "Market", "300", self.a)
        with self.assertRaises(ValueError):
            self.servis.uye_cikar(self.g, self.b)
        self.servis.odeme_kaydet(self.g, self.b, self.a, "100")
        self.servis.uye_cikar(self.g, self.b)
        s = self.servis.grup_ozeti_getir(self.g)
        self.assertNotIn(self.b, s["bakiyeler"])
        self.assertEqual(sum(s["bakiyeler"].values()), 0)

    def test_kullanici_silme_ve_tekrar_eposta(self):
        self.uc_kisilik_grup()
        with self.assertRaises(ValueError): self.servis.kullanici_ekle("Kopya", "ALI@x.com")
        self.servis.harcama_ekle(self.g, "Market", "30", self.a)
        with self.assertRaises(ValueError): self.servis.kullanici_sil(self.a)
        free = self.servis.kullanici_ekle("Boşta")
        self.servis.kullanici_sil(free)
        self.assertIsNone(self.vt.kullanici_getir(free))
        self.servis.kullanici_ekle("Eposta Yok 1"); self.servis.kullanici_ekle("Eposta Yok 2")   # NULL e-postalar çakışmaz

    def test_sadelestirmesiz_mod(self):
        self.uc_kisilik_grup(borclari_sadelestir=False)
        self.servis.harcama_ekle(self.g, "Ab", "100", self.b, "exact", {self.a: "100"})
        self.servis.harcama_ekle(self.g, "Bc", "100", self.c, "exact", {self.b: "100"})
        tr = self.servis.grup_ozeti_getir(self.g)["transferler"]
        self.assertEqual(len(tr), 2)
        self.servis.grup_guncelle(self.g, "Test", "Diğer", "TRY", True)
        self.assertEqual(len(self.servis.grup_ozeti_getir(self.g)["transferler"]), 1)

    def test_grup_para_birimi_kilitli(self):
        self.uc_kisilik_grup()
        self.servis.harcama_ekle(self.g, "x", "10", self.a)
        with self.assertRaises(ValueError):
            self.servis.grup_guncelle(self.g, "Test", "Diğer", "USD", True)

    def test_tekrarlayan(self):
        self.uc_kisilik_grup()
        self.servis.harcama_ekle(self.g, "Kira", "1000", self.a, harcama_tarihi="2026-09-15", tekrar="monthly")
        n = self.servis.tekrarlayanlari_isle(date(2026, 12, 20))
        self.assertEqual(n, 3)        # Eki, Kas, Ara
        self.assertEqual(self.servis.tekrarlayanlari_isle(date(2026, 12, 20)), 0)
        self.assertEqual(len(self.vt.harcamalari_listele(self.g)), 4)

    def test_tekrarlayan_ay_sonu_gunu_korunur(self):
        # 31 Ocak -> 28 Şubat -> 31 Mart: gün 28'e kaymamalı
        self.assertEqual(ay_ekle(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(ay_ekle(date(2026, 2, 28), 1, 31), date(2026, 3, 31))
        self.uc_kisilik_grup()
        self.servis.harcama_ekle(self.g, "Aidat", "500", self.a, harcama_tarihi="2026-01-31", tekrar="monthly")
        self.assertEqual(self.servis.tekrarlayanlari_isle(date(2026, 4, 30)), 3)
        tarihler = sorted(h["expense_date"] for h in self.vt.harcamalari_listele(self.g))
        self.assertEqual(tarihler, ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"])

    def test_katilimci_listesi_bos_olamaz(self):
        self.uc_kisilik_grup()
        with self.assertRaises(ValueError):          # kimse seçilmemiş: eskiden sessizce herkese bölünüyordu
            self.servis.harcama_ekle(self.g, "Market", "90", self.a, katilimcilar=[])
        self.assertEqual(self.vt.harcamalari_listele(self.g), [])
        self.servis.harcama_ekle(self.g, "Market", "90", self.a, katilimcilar=None)    # None = herkes
        self.assertEqual(len(self.vt.harcamalari_listele(self.g)), 1)

    def test_odemeyi_kalici_silme_ve_olmayan_gruba_uye(self):
        self.uc_kisilik_grup()
        odeme_no = self.servis.odeme_kaydet(self.g, self.b, self.a, "10")
        self.servis.odeme_sil(odeme_no, self.g)
        self.servis.odemeyi_kalici_sil(odeme_no, self.g)
        self.assertEqual(self.vt.odemeleri_listele(self.g, silindi=True), [])
        with self.assertRaises(ValueError):
            self.servis.uye_ekle(9999, self.a)

    def test_genel_bakis_ve_raporlar(self):
        self.uc_kisilik_grup()
        self.servis.harcama_ekle(self.g, "Market", "300", self.a, kategori="Market")
        self.servis.harcama_ekle(self.g, "Taksi", "60", self.b, kategori="Ulaşım")
        d = self.servis.genel_bakis_getir(self.a)
        self.assertEqual(d["alacak"]["TRY"], 18000)
        self.assertEqual(d["kisiler"][self.b]["TRY"], 8000)    # B bana 100-20=80 borçlu
        self.assertEqual(d["kisiler"][self.c]["TRY"], 10000)
        r = self.servis.raporlari_getir(self.g)
        self.assertEqual(r["kategoriye_gore"], {"Market": 30000, "Ulaşım": 6000})
        self.assertEqual(r["toplam"], 36000)

    def test_yorum_ve_etkinlik(self):
        self.uc_kisilik_grup()
        hid = self.servis.harcama_ekle(self.g, "Market", "30", self.a)
        self.servis.yorum_ekle(hid, self.b, "Fişi ben aldım")
        self.assertEqual(self.vt.yorumlari_listele(hid)[0]["author"], "Berk")
        with self.assertRaises(ValueError): self.servis.yorum_ekle(hid, self.b, "  ")
        self.assertTrue(any("Harcama eklendi" in a["message"] for a in self.vt.etkinlikleri_listele(self.g)))

    def test_filtre_ve_disa_aktarma(self):
        self.uc_kisilik_grup()
        self.servis.harcama_ekle(self.g, "Migros alışveriş", "300", self.a, kategori="Market", harcama_tarihi="2026-11-03")
        self.servis.harcama_ekle(self.g, "Taksi", "60", self.b, kategori="Ulaşım", harcama_tarihi="2026-12-03")
        s = self.servis.grup_ozeti_getir(self.g)
        self.assertEqual(len(harcamalari_filtrele(s["harcamalar"], text="MIGROS".lower())), 1)
        self.assertEqual(len(harcamalari_filtrele(s["harcamalar"], kategori="Ulaşım")), 1)
        self.assertEqual(len(harcamalari_filtrele(s["harcamalar"], ay="2026-12")), 1)
        self.assertEqual(len(harcamalari_filtrele(s["harcamalar"], uye_kimligi=self.c)), 2)
        yol = self.gecici_dosya.name + ".csv"
        try:
            self.assertEqual(DisariAktarmaServisi.harcamalari_disa_aktar(s, yol), 2)
            with open(yol, encoding="utf-8-sig") as f:
                satirlar = list(csv.reader(f, delimiter=";"))
            self.assertEqual(len(satirlar), 3)
        finally:
            os.remove(yol)

    def test_grup_silinince_kayitlar_silinir(self):
        self.uc_kisilik_grup()
        self.servis.harcama_ekle(self.g, "x", "10", self.a)
        self.servis.grup_sil(self.g)
        self.assertEqual(self.vt.gruplari_listele(), [])

    def test_tarih_bicimleri(self):
        from servisler.harcama_servisi import tarihi_duzenle
        self.assertEqual(tarihi_duzenle("15.12.2026"), "2026-12-15")
        self.assertEqual(tarihi_duzenle("5/1/2026"), "2026-01-05")
        self.assertEqual(tarihi_duzenle("2026-12-15"), "2026-12-15")
        for bad in ("31.02.2026", "abc", "2026-13-01"):
            with self.assertRaises(ValueError): tarihi_duzenle(bad)

    def test_ay_ekleme(self):
        self.assertEqual(ay_ekle(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(ay_ekle(date(2026, 12, 15), 1), date(2027, 1, 15))


class TestGoc(unittest.TestCase):
    def test_v1_den_v2_ye(self):
        import sqlite3
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db"); tmp.close()
        try:
            c = sqlite3.connect(tmp.name)
            c.executescript("""
            CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
            CREATE TABLE expense_groups (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE group_members (group_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY (group_id, user_id));
            CREATE TABLE expenses (id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER NOT NULL, payer_id INTEGER NOT NULL,
                amount REAL NOT NULL, description TEXT NOT NULL, split_type TEXT NOT NULL DEFAULT 'equal', created_at TEXT NOT NULL);
            CREATE TABLE settlements (id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER NOT NULL, from_user_id INTEGER NOT NULL,
                to_user_id INTEGER NOT NULL, amount REAL NOT NULL, created_at TEXT NOT NULL);
            INSERT INTO users VALUES (1,'A','a@x.com','t'),(2,'B','b@x.com','t');
            INSERT INTO expense_groups VALUES (1,'G','2026-12-01 10:00:00');
            INSERT INTO group_members VALUES (1,1),(1,2);
            INSERT INTO expenses VALUES (1,1,1,100.5,'Eski harcama','equal','2026-12-02 10:00:00');
            INSERT INTO settlements VALUES (1,1,2,1,20.25,'2026-12-03 10:00:00');
            """)
            c.commit(); c.close()
            vt = VeritabaniYoneticisi(tmp.name)
            servis = HarcamaServisi(vt)
            s = servis.grup_ozeti_getir(1)
            self.assertEqual(s["toplam_harcama"], 10050)
            self.assertEqual(sum(s["bakiyeler"].values()), 0)
            self.assertEqual(s["bakiyeler"][2], -5025 + 2025)
        finally:
            os.remove(tmp.name)


if __name__ == "__main__":
    unittest.main()
