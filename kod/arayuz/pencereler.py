import tkinter as tk
from tkinter import ttk, messagebox
from datetime import date

from arayuz.tema import RENKLER, yazi_tipi
from arayuz.bilesenler import DuzButon, giris_olustur, etiket
from modeller.varliklar import KATEGORILER, GRUP_TURLERI, TEKRAR_SEKILLERI
from modeller.para import PARA_BIRIMLERI, tutar_ayristir, para_bicimle, kurus_girdi_metni
from modeller.paylasim import PAYLASTIRMA_TURLERI, paylari_hesapla, dagit
from servisler.harcama_servisi import sayi_ayristir, kurus_ayristir


def tarih_bicimle(iso):
    try:
        y, m, d = iso[:10].split("-")
        return f"{d}.{m}.{y}"
    except ValueError:
        return iso


class TemelPencere(tk.Toplevel):
    """Ortalanmış, modal, Esc ile kapanan temel pencere."""

    def __init__(self, master, baslik):
        super().__init__(master)
        self.parent = master.winfo_toplevel()
        self.title(baslik)
        self.configure(bg=RENKLER["bg"], padx=22, pady=18)
        self.transient(self.parent)
        self.resizable(False, False)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.body = tk.Frame(self, bg=RENKLER["bg"])
        self.body.pack(fill="both", expand=True)

    def goster(self, focus=None):
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        px, py = self.parent.winfo_rootx(), self.parent.winfo_rooty()
        x = px + max((self.parent.winfo_width() - w) // 2, 0)
        y = py + max((self.parent.winfo_height() - h) // 3, 0)
        self.geometry(f"+{x}+{y}")
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        (focus or self).focus_set()

    def hata_goster(self, exc):
        messagebox.showerror("Hata", str(exc), parent=self)

    def dugmeler(self, parent, kaydet_metni="Kaydet", on_save=None, extra=None):
        bar = tk.Frame(parent, bg=RENKLER["bg"])
        DuzButon(bar, kaydet_metni, on_save, "primary").pack(side="right")
        DuzButon(bar, "Vazgeç", self.destroy, "ghost").pack(side="right", padx=8)
        for text, cmd, tur in extra or []:
            DuzButon(bar, text, cmd, tur).pack(side="left")
        return bar


def alan(parent, row, col, text, widget, colspan=1):
    """Etiketli form alanı (etiket üstte, kontrol altta)."""
    f = tk.Frame(parent, bg=RENKLER["bg"])
    f.grid(row=row, column=col, columnspan=colspan, sticky="ew", padx=(0, 12), pady=(0, 10))
    etiket(f, text, muted=True, size=9).pack(anchor="w")
    widget(f).pack(fill="x", pady=(2, 0))
    return f


def acilir_liste(parent, var, values, width=16, state="readonly"):
    return ttk.Combobox(parent, textvariable=var, values=values, state=state, width=width)


# ----------------------------------------------------------------------------- kişi
class KullaniciPenceresi(TemelPencere):
    def __init__(self, master, servis, kullanici=None, kaydedilince=None):
        super().__init__(master, "Kişiyi Düzenle" if kullanici else "Yeni Kişi")
        self.servis, self.kullanici, self.kaydedilince = servis, kullanici, kaydedilince
        self.ad_var = tk.StringVar(value=kullanici["name"] if kullanici else "")
        self.eposta_var = tk.StringVar(value=kullanici["email"] if kullanici else "")
        self.body.columnconfigure(0, weight=1)
        f1 = alan(self.body, 0, 0, "Ad Soyad", lambda p: giris_olustur(p, self.ad_var, 36))
        alan(self.body, 1, 0, "E-posta (isteğe bağlı)", lambda p: giris_olustur(p, self.eposta_var, 36))
        self.dugmeler(self.body, on_save=self._kaydet).grid(row=2, column=0, sticky="ew", pady=(6, 0))
        self.bind("<Return>", lambda _e: self._kaydet())
        self.goster(f1.winfo_children()[1])

    def _kaydet(self):
        try:
            if self.kullanici:
                self.servis.kullanici_guncelle(self.kullanici["id"], self.ad_var.get(), self.eposta_var.get())
            else:
                self.servis.kullanici_ekle(self.ad_var.get(), self.eposta_var.get())
        except Exception as exc:
            return self.hata_goster(exc)
        self.destroy()
        self.kaydedilince and self.kaydedilince()


class UyeEklemePenceresi(TemelPencere):
    """Gruba kayıtlı bir kişiyi ekler ya da yeni kişi oluşturup ekler."""

    def __init__(self, master, servis, grup_id, kaydedilince=None):
        super().__init__(master, "Gruba Kişi Ekle")
        self.servis, self.grup_no, self.kaydedilince = servis, grup_id, kaydedilince
        current = {m["id"] for m in servis.vt.grup_uyelerini_getir(grup_id)}
        self.adaylar = [u for u in servis.vt.kullanicilari_listele() if u["id"] not in current]
        self.secim = tk.StringVar()
        self.ad_var, self.eposta_var = tk.StringVar(), tk.StringVar()
        if self.adaylar:
            alan(self.body, 0, 0, "Kayıtlı kişilerden seç",
                  lambda p: acilir_liste(p, self.secim, [u["name"] for u in self.adaylar], 34))
            etiket(self.body, "— veya yeni kişi —", muted=True).grid(row=1, column=0, pady=4)
        f = alan(self.body, 2, 0, "Yeni kişi adı", lambda p: giris_olustur(p, self.ad_var, 36))
        alan(self.body, 3, 0, "E-posta (isteğe bağlı)", lambda p: giris_olustur(p, self.eposta_var, 36))
        self.dugmeler(self.body, "Ekle", self._kaydet).grid(row=4, column=0, sticky="ew", pady=(6, 0))
        self.bind("<Return>", lambda _e: self._kaydet())
        self.goster(f.winfo_children()[1])

    def _kaydet(self):
        try:
            if self.ad_var.get().strip():
                kisi_id = self.servis.kullanici_ekle(self.ad_var.get(), self.eposta_var.get())
            else:
                ad = self.secim.get()
                eslesen = [u for u in self.adaylar if u["name"] == ad]
                if not eslesen:
                    raise ValueError("Bir kişi seçiniz veya yeni kişinin adını yazınız.")
                kisi_id = eslesen[0]["id"]
            self.servis.uye_ekle(self.grup_no, kisi_id)
        except Exception as exc:
            return self.hata_goster(exc)
        self.destroy()
        self.kaydedilince and self.kaydedilince()


# ----------------------------------------------------------------------------- grup
class GrupPenceresi(TemelPencere):
    def __init__(self, master, servis, grup=None, kaydedilince=None, ben_id=None):
        super().__init__(master, "Grup Ayarları" if grup else "Yeni Grup")
        self.servis, self.grup, self.kaydedilince = servis, grup, kaydedilince
        self.baslik_var = tk.StringVar(value=grup["title"] if grup else "")
        self.tur_var = tk.StringVar(value=grup["group_type"] if grup else GRUP_TURLERI[0])
        self.pb_var = tk.StringVar(value=grup["currency"] if grup else "TRY")
        self.sadelestir_var = tk.BooleanVar(value=bool(grup["simplify_debts"]) if grup else True)
        self.onay_kutulari = {}
        self.body.columnconfigure((0, 1), weight=1)
        f = alan(self.body, 0, 0, "Grup adı", lambda p: giris_olustur(p, self.baslik_var, 40), colspan=2)
        alan(self.body, 1, 0, "Grup türü", lambda p: acilir_liste(p, self.tur_var, GRUP_TURLERI, 18))
        kilitli = bool(grup and servis.vt.harcamalari_listele(grup["id"]))
        alan(self.body, 1, 1, "Para birimi" + (" (kilitli)" if kilitli else ""),
              lambda p: acilir_liste(p, self.pb_var, list(PARA_BIRIMLERI), 12, "disabled" if kilitli else "readonly"))
        tk.Checkbutton(self.body, text="Borçları sadeleştir (en az sayıda ödeme öner)", variable=self.sadelestir_var,
                       bg=RENKLER["bg"], activebackground=RENKLER["bg"], font=yazi_tipi(10), anchor="w").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(0, 8))
        r = 3
        if not grup:
            etiket(self.body, "Gruba eklenecek kişiler", muted=True, size=9).grid(row=r, column=0, sticky="w")
            self.liste_cercevesi = tk.Frame(self.body, bg=RENKLER["surface"], highlightthickness=1,
                                       highlightbackground=RENKLER["border"], padx=10, pady=6)
            self.liste_cercevesi.grid(row=r + 1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
            for u in servis.vt.kullanicilari_listele():
                self._onay_kutusu_ekle(u, isaretli=(u["id"] == ben_id))
            quick = tk.Frame(self.body, bg=RENKLER["bg"])
            quick.grid(row=r + 2, column=0, columnspan=2, sticky="ew", pady=(0, 8))
            self.yeni_ad = tk.StringVar()
            e = giris_olustur(quick, self.yeni_ad, 26)
            e.pack(side="left", ipady=3)
            e.bind("<Return>", lambda _e: self._hizli_ekle() or "break")
            DuzButon(quick, "+ Yeni kişi ekle", self._hizli_ekle, "secondary", pady=4).pack(side="left", padx=8)
            r += 3
        self.dugmeler(self.body, "Kaydet" if grup else "Grubu Oluştur", self._kaydet).grid(
            row=r, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.goster(f.winfo_children()[1])

    def _onay_kutusu_ekle(self, u, isaretli=False):
        var = tk.BooleanVar(value=isaretli)
        self.onay_kutulari[u["id"]] = var
        tk.Checkbutton(self.liste_cercevesi, text=u["name"], variable=var, bg=RENKLER["surface"], activebackground=RENKLER["surface"],
                       font=yazi_tipi(10), anchor="w").pack(fill="x")

    def _hizli_ekle(self):
        ad = self.yeni_ad.get().strip()
        if not ad:
            return
        try:
            kisi_id = self.servis.kullanici_ekle(ad)
        except Exception as exc:
            return self.hata_goster(exc)
        self._onay_kutusu_ekle({"id": kisi_id, "name": ad}, True)
        self.yeni_ad.set("")

    def _kaydet(self):
        try:
            if self.grup:
                self.servis.grup_guncelle(self.grup["id"], self.baslik_var.get(), self.tur_var.get(),
                                      self.pb_var.get(), self.sadelestir_var.get())
                grup_no = self.grup["id"]
            else:
                kimlikler = [u for u, v in self.onay_kutulari.items() if v.get()]
                grup_no = self.servis.kullanicilarla_grup_olustur(self.baslik_var.get(), kimlikler, self.tur_var.get(),
                                                       self.pb_var.get(), self.sadelestir_var.get())
        except Exception as exc:
            return self.hata_goster(exc)
        self.destroy()
        self.kaydedilince and self.kaydedilince(grup_no)


# ----------------------------------------------------------------------------- ödeme
class OdemePenceresi(TemelPencere):
    def __init__(self, master, servis, grup_id, gonderen_id=None, alan_id=None, tutar_kurus=None, kaydedilince=None):
        super().__init__(master, "Ödeme Kaydet")
        self.servis, self.grup_no, self.kaydedilince = servis, grup_id, kaydedilince
        self.uyeler = servis.vt.grup_uyelerini_getir(grup_id)
        self.cur = servis.vt.grup_getir(grup_id)["currency"]
        isimler = [m["name"] for m in self.uyeler]
        by_id = {m["id"]: m["name"] for m in self.uyeler}
        self.gonderen_var = tk.StringVar(value=by_id.get(gonderen_id, isimler[0] if isimler else ""))
        self.alan_var = tk.StringVar(value=by_id.get(alan_id, isimler[1] if len(isimler) > 1 else ""))
        self.tutar_var = tk.StringVar(value=kurus_girdi_metni(tutar_kurus) if tutar_kurus else "")
        self.tarih_var = tk.StringVar(value=tarih_bicimle(date.today().isoformat()))
        self.not_var = tk.StringVar()
        self.body.columnconfigure((0, 1), weight=1)
        alan(self.body, 0, 0, "Ödemeyi yapan", lambda p: acilir_liste(p, self.gonderen_var, isimler, 22))
        alan(self.body, 0, 1, "Ödemeyi alan", lambda p: acilir_liste(p, self.alan_var, isimler, 22))
        f = alan(self.body, 1, 0, f"Tutar ({PARA_BIRIMLERI[self.cur]})", lambda p: giris_olustur(p, self.tutar_var, 22))
        alan(self.body, 1, 1, "Tarih (GG.AA.YYYY)", lambda p: giris_olustur(p, self.tarih_var, 22))
        alan(self.body, 2, 0, "Not (isteğe bağlı)", lambda p: giris_olustur(p, self.not_var, 50), colspan=2)
        self.dugmeler(self.body, "Ödemeyi Kaydet", self._kaydet).grid(row=3, column=0, columnspan=2, sticky="ew")
        self.bind("<Return>", lambda _e: self._kaydet())
        self.goster(f.winfo_children()[1])

    def _uye_id(self, ad):
        return next((m["id"] for m in self.uyeler if m["name"] == ad), None)

    def _kaydet(self):
        try:
            self.servis.odeme_kaydet(self.grup_no, self._uye_id(self.gonderen_var.get()), self._uye_id(self.alan_var.get()),
                                       self.tutar_var.get(), self.not_var.get(), self.tarih_var.get())
        except Exception as exc:
            return self.hata_goster(exc)
        self.destroy()
        self.kaydedilince and self.kaydedilince()


# ----------------------------------------------------------------------------- harcama
class HarcamaPenceresi(TemelPencere):
    """Splitwise tarzı harcama formu: 5 bölüşüm türü, çoklu ödeyen, kur, tekrar, canlı önizleme."""

    def __init__(self, master, servis, grup_id, harcama=None, kaydedilince=None, varsayilan_odeyen=None, sablon=None):
        super().__init__(master, "Harcamayı Düzenle" if harcama else ("Harcamayı Çoğalt" if sablon else "Harcama Ekle"))
        self.servis, self.grup_no, self.harcama, self.kaydedilince = servis, grup_id, harcama, kaydedilince
        self.grup = servis.vt.grup_getir(grup_id)
        self.uyeler = servis.vt.grup_uyelerini_getir(grup_id)
        self.isimler = {m["id"]: m["name"] for m in self.uyeler}
        self._kuruluyor = True

        g = self.grup["currency"]
        self.aciklama_var = tk.StringVar()
        self.tutar_var = tk.StringVar()
        self.pb_var = tk.StringVar(value=g)
        self.kur_var = tk.StringVar(value="1")
        self.tarih_var = tk.StringVar(value=tarih_bicimle(date.today().isoformat()))
        self.kategori_var = tk.StringVar(value=KATEGORILER[0])
        self.tekrar_var = tk.StringVar(value=TEKRAR_SEKILLERI[""])
        self.odeyen_var = tk.StringVar(value=self.isimler.get(varsayilan_odeyen, self.uyeler[0]["name"] if self.uyeler else ""))
        self.coklu_var = tk.BooleanVar(value=False)
        self.paylasim_var = tk.StringVar(value="equal")
        self.onaylar = {m["id"]: tk.BooleanVar(value=True) for m in self.uyeler}
        self.deger_degiskenleri = {m["id"]: tk.StringVar() for m in self.uyeler}
        self.odeme_degiskenleri = {m["id"]: tk.StringVar() for m in self.uyeler}
        self.pay_etiketleri, self.deger_girisleri, self.odeme_girisleri, self.birim_etiketleri = {}, {}, {}, {}

        self._olustur()
        if harcama or sablon:
            self._onceden_doldur(harcama or sablon)
            if sablon and not harcama:
                self.tarih_var.set(tarih_bicimle(date.today().isoformat()))
                self.aciklama_var.set(sablon["description"] + " (kopya)")
        self._kuruluyor = False
        self._paylasim_turu_degisince(ilk=True)
        for v in (self.tutar_var, self.pb_var, self.kur_var, self.coklu_var, *self.onaylar.values(),
                  *self.deger_degiskenleri.values(), *self.odeme_degiskenleri.values()):
            v.trace_add("write", self._yeniden_hesapla)
        self.pb_var.trace_add("write", self._para_birimi_degisince)
        self.coklu_var.trace_add("write", self._coklu_odeyen_degisince)
        self._para_birimi_degisince()
        self._coklu_odeyen_degisince()
        self._yeniden_hesapla()
        self.bind("<Control-Return>", lambda _e: self._kaydet())
        self.goster(self.aciklama_girisi)

    # ---- arayüz
    def _olustur(self):
        b = self.body
        b.columnconfigure((0, 1, 2), weight=1, uniform="c")
        f = alan(b, 0, 0, "Açıklama", lambda p: giris_olustur(p, self.aciklama_var, 60), colspan=3)
        self.aciklama_girisi = f.winfo_children()[1]
        alan(b, 1, 0, "Tutar", lambda p: giris_olustur(p, self.tutar_var, 18))
        alan(b, 1, 1, "Para birimi", lambda p: acilir_liste(p, self.pb_var, list(PARA_BIRIMLERI), 10))
        self.kur_alani = alan(b, 1, 2, "Kur", lambda p: giris_olustur(p, self.kur_var, 12))
        self.kur_girisi = self.kur_alani.winfo_children()[1]
        alan(b, 2, 0, "Tarih (GG.AA.YYYY)", lambda p: giris_olustur(p, self.tarih_var, 18))
        alan(b, 2, 1, "Kategori", lambda p: acilir_liste(p, self.kategori_var, KATEGORILER, 16))
        alan(b, 2, 2, "Tekrar", lambda p: acilir_liste(p, self.tekrar_var, list(TEKRAR_SEKILLERI.values()), 14))

        # ödeyen
        pf = tk.Frame(b, bg=RENKLER["bg"])
        pf.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(2, 6))
        etiket(pf, "Kim ödedi?", bold=True).pack(side="left")
        acilir_liste(pf, self.odeyen_var, [m["name"] for m in self.uyeler], 22).pack(side="left", padx=10)
        self.coklu_onay = tk.Checkbutton(pf, text="Birden fazla kişi ödedi", variable=self.coklu_var, bg=RENKLER["bg"],
                                        activebackground=RENKLER["bg"], font=yazi_tipi(10))
        self.coklu_onay.pack(side="left")
        self.odeme_cercevesi = tk.Frame(b, bg=RENKLER["surface"], highlightthickness=1, highlightbackground=RENKLER["border"],
                                  padx=10, pady=6)
        self.odeme_cercevesi.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        for m in self.uyeler:
            row = tk.Frame(self.odeme_cercevesi, bg=RENKLER["surface"])
            row.pack(fill="x", pady=1)
            tk.Label(row, text=m["name"], bg=RENKLER["surface"], font=yazi_tipi(10), width=22, anchor="w").pack(side="left")
            e = giris_olustur(row, self.odeme_degiskenleri[m["id"]], 14)
            e.pack(side="left", ipady=2)
            self.odeme_girisleri[m["id"]] = e
        self.odeme_durumu = tk.Label(self.odeme_cercevesi, text="", bg=RENKLER["surface"], font=yazi_tipi(9), anchor="w")
        self.odeme_durumu.pack(fill="x", pady=(4, 0))

        # paylaşım
        etiket(b, "Nasıl paylaşılsın?", bold=True).grid(row=5, column=0, columnspan=3, sticky="w")
        seg = tk.Frame(b, bg=RENKLER["bg"])
        seg.grid(row=6, column=0, columnspan=3, sticky="w", pady=(4, 6))
        for key, text in PAYLASTIRMA_TURLERI.items():
            tk.Radiobutton(seg, text=text, value=key, variable=self.paylasim_var, indicatoron=0, font=yazi_tipi(9, "bold"),
                           bg=RENKLER["surface"], fg=RENKLER["text"], selectcolor=RENKLER["primary_soft"], activebackground=RENKLER["border"],
                           relief="flat", highlightthickness=1, highlightbackground=RENKLER["border"], padx=10, pady=5,
                           command=self._paylasim_turu_degisince).pack(side="left", padx=(0, 4))
        self.table = tk.Frame(b, bg=RENKLER["surface"], highlightthickness=1, highlightbackground=RENKLER["border"],
                              padx=10, pady=6)
        self.table.grid(row=7, column=0, columnspan=3, sticky="ew")
        for m in self.uyeler:
            row = tk.Frame(self.table, bg=RENKLER["surface"])
            row.pack(fill="x", pady=1)
            tk.Checkbutton(row, text=m["name"], variable=self.onaylar[m["id"]], bg=RENKLER["surface"],
                           activebackground=RENKLER["surface"], font=yazi_tipi(10), width=22, anchor="w").pack(side="left")
            e = giris_olustur(row, self.deger_degiskenleri[m["id"]], 12)
            self.deger_girisleri[m["id"]] = e
            e.pack(side="left", ipady=2)
            self.birim_etiketleri[m["id"]] = tk.Label(row, text="", bg=RENKLER["surface"], fg=RENKLER["muted"], font=yazi_tipi(9),
                                              width=8, anchor="w")
            self.birim_etiketleri[m["id"]].pack(side="left")
            self.pay_etiketleri[m["id"]] = tk.Label(row, text="—", bg=RENKLER["surface"], fg=RENKLER["text"], font=yazi_tipi(10, "bold"),
                                               width=16, anchor="e")
            self.pay_etiketleri[m["id"]].pack(side="right")
        self.status = tk.Label(b, text="", font=yazi_tipi(9, "bold"), bg=RENKLER["bg"], anchor="w")
        self.status.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(6, 0))

        alan(b, 9, 0, "Not (isteğe bağlı)", self._not_alani, colspan=3)
        self.dugmeler(b, "Kaydet", self._kaydet).grid(row=10, column=0, columnspan=3, sticky="ew", pady=(4, 0))

    def _not_alani(self, parent):
        self.not_kutusu = tk.Text(parent, height=2, width=60, relief="flat", font=yazi_tipi(10), highlightthickness=1,
                                 highlightbackground=RENKLER["border"], highlightcolor=RENKLER["primary"], wrap="word")
        return self.not_kutusu

    # ---- önceden doldurma (düzenleme)
    def _onceden_doldur(self, e):
        self.aciklama_var.set(e["description"])
        self.tutar_var.set(kurus_girdi_metni(e["amount_cents"]))
        self.pb_var.set(e["currency"])
        self.kur_var.set(str(e["rate"]).replace(".", ",") if e["rate"] != 1 else "1")
        self.tarih_var.set(tarih_bicimle(e["expense_date"]))
        self.kategori_var.set(e["category"] if e["category"] in KATEGORILER else KATEGORILER[0])
        self.tekrar_var.set(TEKRAR_SEKILLERI.get(e["recurrence"], TEKRAR_SEKILLERI[""]))
        self.not_kutusu.insert("1.0", e["note"] or "")
        toplam, tutar = e["total_cents"], e["amount_cents"]
        back = (lambda d: dagit(tutar, d)) if toplam != tutar else (lambda d: d)
        odeme = back(e["odeyen_tutarlari"])
        if len(odeme) == 1:
            self.odeyen_var.set(self.isimler.get(next(iter(odeme)), self.odeyen_var.get()))
        else:
            self.coklu_var.set(True)
            for u, v in odeme.items():
                if u in self.odeme_degiskenleri:
                    self.odeme_degiskenleri[u].set(kurus_girdi_metni(v))
        paylar = back(e["paylar"])
        for u in self.onaylar:
            self.onaylar[u].set(u in paylar)
        st = e["split_type"]
        if st == "equal":
            self.paylasim_var.set("equal")
        elif st == "percent":
            self.paylasim_var.set("percent")
            bp = dagit(10000, paylar)
            for u, v in bp.items():
                self.deger_degiskenleri[u].set(f"{v / 100:.2f}".replace(".", ","))
        else:   # exact / shares / adjustment -> kayıpsız olarak 'tam tutar'
            self.paylasim_var.set("exact")
            for u, v in paylar.items():
                self.deger_degiskenleri[u].set(kurus_girdi_metni(v))
        self._paylasim_dolduruldu = True

    # ---- olaylar
    def _para_birimi_degisince(self, *_):
        ayni_mi = self.pb_var.get() == self.grup["currency"]
        self.kur_girisi.config(state="disabled" if ayni_mi else "normal")
        if ayni_mi:
            self.kur_var.set("1")
        elif self.kur_var.get() in ("", "1"):
            self.kur_var.set("")
        self._yeniden_hesapla()

    def _coklu_odeyen_degisince(self, *_):
        if self.coklu_var.get():
            self.odeme_cercevesi.grid()
        else:
            self.odeme_cercevesi.grid_remove()
        self._yeniden_hesapla()

    def _paylasim_turu_degisince(self, ilk=False):
        st = self.paylasim_var.get()
        hints = {"equal": "", "exact": "tutar", "percent": "%", "shares": "pay", "adjustment": "+/−"}
        for m in self.uyeler:
            e, unit = self.deger_girisleri[m["id"]], self.birim_etiketleri[m["id"]]
            e.pack_forget()
            if st != "equal":
                e.pack(side="left", ipady=2, before=unit)
            unit.config(text=hints[st])
        if not (ilk and getattr(self, "_paylasim_dolduruldu", False)):
            self._varsayilan_degerleri_doldur(st)
        self._yeniden_hesapla()

    def _varsayilan_degerleri_doldur(self, st):
        """Tür değişince mantıklı varsayılanlar: eşit paylar, %100/n, pay=1."""
        self._kuruluyor = True
        kimlikler = [u for u, v in self.onaylar.items() if v.get()] or list(self.onaylar)
        try:
            tutar = tutar_ayristir(self.tutar_var.get())
        except ValueError:
            tutar = 0
        for u in self.deger_degiskenleri:
            self.deger_degiskenleri[u].set("")
        if st == "percent":
            for u, v in dagit(10000, {i: 1 for i in kimlikler}).items():
                self.deger_degiskenleri[u].set(f"{v / 100:.2f}".replace(".", ","))
        elif st == "shares":
            for u in kimlikler:
                self.deger_degiskenleri[u].set("1")
        elif st == "exact" and tutar > 0:
            for u, v in dagit(tutar, {i: 1 for i in kimlikler}).items():
                self.deger_degiskenleri[u].set(kurus_girdi_metni(v))
        self._kuruluyor = False

    def _katilimcilar(self):
        return [m["id"] for m in self.uyeler if self.onaylar[m["id"]].get()]

    def _paylasim_degerleri(self, st):
        kimlikler = self._katilimcilar()
        return {u: self.deger_degiskenleri[u].get() for u in kimlikler}

    def _yeniden_hesapla(self, *_):
        if self._kuruluyor or not hasattr(self, "status"):
            return
        pb = self.pb_var.get()
        st = self.paylasim_var.get()
        msg, ok = "", True
        paylar = {}
        try:
            tutar = tutar_ayristir(self.tutar_var.get())
            if tutar <= 0:
                raise ValueError("Tutar sıfırdan büyük olmalıdır.")
        except ValueError:
            tutar = None
            msg, ok = "Geçerli bir tutar giriniz.", False
        katilimci_listesi = self._katilimcilar()
        if tutar:
            try:
                if not katilimci_listesi:
                    raise ValueError("En az bir kişi seçiniz.")
                if st == "equal":
                    paylar = paylari_hesapla("equal", tutar, katilimci_listesi)
                elif st == "exact":
                    degerler = {u: kurus_ayristir(self.deger_degiskenleri[u].get()) for u in katilimci_listesi}
                    paylar = paylari_hesapla("exact", tutar, katilimci_listesi, degerler)
                elif st == "percent":
                    degerler = {u: sayi_ayristir(self.deger_degiskenleri[u].get()) for u in katilimci_listesi}
                    paylar = paylari_hesapla("percent", tutar, katilimci_listesi, degerler)
                elif st == "shares":
                    degerler = {u: sayi_ayristir(self.deger_degiskenleri[u].get()) for u in katilimci_listesi}
                    paylar = paylari_hesapla("shares", tutar, katilimci_listesi, degerler)
                else:
                    degerler = {u: kurus_ayristir(self.deger_degiskenleri[u].get()) for u in katilimci_listesi}
                    paylar = paylari_hesapla("adjustment", tutar, katilimci_listesi, degerler)
            except ValueError as exc:
                msg, ok = str(exc), False
        for u, lbl in self.pay_etiketleri.items():
            lbl.config(text=para_bicimle(paylar[u], pb) if u in paylar else "—",
                       fg=RENKLER["text"] if u in paylar else RENKLER["faint"])
        if ok and tutar:
            per = f"{len(paylar)} kişi • "
            msg = per + ("herkesin payı eşit" if st == "equal" else "paylar tamam ✓")
        self.status.config(text=("✓ " if ok else "⚠ ") + msg if msg else "", fg=RENKLER["primary_dark"] if ok else RENKLER["danger"])

        # çoklu ödeyen durumu
        if self.coklu_var.get() and tutar:
            try:
                odenen_toplam = sum(kurus_ayristir(self.odeme_degiskenleri[u].get()) for u in self.odeme_degiskenleri)
            except ValueError:
                odenen_toplam = None
            if odenen_toplam is None:
                self.odeme_durumu.config(text="⚠ Tutarlar sayısal olmalı", fg=RENKLER["danger"])
            elif odenen_toplam == tutar:
                self.odeme_durumu.config(text="✓ Ödeyenlerin toplamı tutarla eşleşiyor", fg=RENKLER["primary_dark"])
            else:
                self.odeme_durumu.config(text=f"⚠ Kalan: {para_bicimle(tutar - odenen_toplam, pb)}", fg=RENKLER["danger"])

    # ---- kaydet
    def _kaydet(self):
        st = self.paylasim_var.get()
        if self.coklu_var.get():
            odeyenler = {u: v.get() for u, v in self.odeme_degiskenleri.items() if v.get().strip()}
        else:
            odeyenler = next((m["id"] for m in self.uyeler if m["name"] == self.odeyen_var.get()), None)
        rec = next((k for k, v in TEKRAR_SEKILLERI.items() if v == self.tekrar_var.get()), "")
        kwargs = dict(
            aciklama=self.aciklama_var.get(), tutar=self.tutar_var.get(), odeyenler=odeyenler, paylasim_turu=st,
            paylasim_degerleri=None if st == "equal" else self._paylasim_degerleri(st), katilimcilar=self._katilimcilar(),
            kategori=self.kategori_var.get(), para_birimi=self.pb_var.get(), kur=self.kur_var.get(),
            harcama_tarihi=self.tarih_var.get(), not_metni=self.not_kutusu.get("1.0", "end").strip(), tekrar=rec)
        try:
            if st == "adjustment":
                kwargs["paylasim_degerleri"] = {u: v for u, v in kwargs["paylasim_degerleri"].items() if v.strip()}
            if self.harcama:
                self.servis.harcama_guncelle(self.harcama["id"], **kwargs)
            else:
                self.servis.harcama_ekle(self.grup_no, **kwargs)
        except Exception as exc:
            return self.hata_goster(exc)
        self.destroy()
        self.kaydedilince and self.kaydedilince()


# ----------------------------------------------------------------------------- ayrıntı & yorum
class HarcamaDetayPenceresi(TemelPencere):
    def __init__(self, master, servis, harcama_id, ben_id, duzenlenince, silinince):
        e = servis.vt.harcama_getir(harcama_id)
        super().__init__(master, "Harcama Ayrıntısı")
        self.servis, self.hid, self.ben_id = servis, harcama_id, ben_id
        g = servis.vt.grup_getir(e["group_id"])
        pb, isimler = g["currency"], {u["id"]: u["name"] for u in servis.vt.kullanicilari_listele()}
        b = self.body
        tk.Label(b, text=e["description"], bg=RENKLER["bg"], font=yazi_tipi(16, "bold"), anchor="w").pack(fill="x")
        tutar_metni = para_bicimle(e["total_cents"], pb)
        if e["currency"] != pb:
            tutar_metni += f"   ({para_bicimle(e['amount_cents'], e['currency'])} × {e['rate']})"
        tk.Label(b, text=tutar_metni, bg=RENKLER["bg"], fg=RENKLER["primary_dark"], font=yazi_tipi(14, "bold"), anchor="w").pack(fill="x")
        meta = f"{tarih_bicimle(e['expense_date'])}  •  {e['category']}  •  {PAYLASTIRMA_TURLERI.get(e['split_type'], '')}"
        if e["recurrence"]:
            meta += f"  •  {TEKRAR_SEKILLERI[e['recurrence']]} tekrar"
        tk.Label(b, text=meta, bg=RENKLER["bg"], fg=RENKLER["muted"], font=yazi_tipi(9), anchor="w").pack(fill="x", pady=(2, 8))

        cols = tk.Frame(b, bg=RENKLER["bg"])
        cols.pack(fill="x")
        for baslik, data, col in (("Ödeyenler", e["odeyen_tutarlari"], RENKLER["pos"]), ("Paylar", e["paylar"], RENKLER["text"])):
            box = tk.Frame(cols, bg=RENKLER["surface"], highlightthickness=1, highlightbackground=RENKLER["border"], padx=12, pady=8)
            box.pack(side="left", fill="both", expand=True, padx=(0, 8))
            tk.Label(box, text=baslik.upper(), bg=RENKLER["surface"], fg=RENKLER["muted"], font=yazi_tipi(8, "bold")).pack(anchor="w")
            for u, v in data.items():
                r = tk.Frame(box, bg=RENKLER["surface"]); r.pack(fill="x")
                tk.Label(r, text=isimler.get(u, u), bg=RENKLER["surface"], font=yazi_tipi(10)).pack(side="left", padx=(0, 16))
                tk.Label(r, text=para_bicimle(v, pb), bg=RENKLER["surface"], fg=col, font=yazi_tipi(10, "bold")).pack(side="right")
        if e["note"]:
            tk.Label(b, text="Not: " + e["note"], bg=RENKLER["bg"], fg=RENKLER["muted"], font=yazi_tipi(9), wraplength=440,
                     justify="left", anchor="w").pack(fill="x", pady=(8, 0))
        damga = f"Oluşturulma: {e['created_at']}" + (f"  •  Güncelleme: {e['updated_at']}" if e["updated_at"] else "")
        tk.Label(b, text=damga, bg=RENKLER["bg"], fg=RENKLER["faint"], font=yazi_tipi(8), anchor="w").pack(fill="x", pady=(6, 8))

        etiket(b, "Yorumlar", bold=True).pack(anchor="w")
        self.yorum_kutusu = tk.Text(b, height=6, width=60, relief="flat", font=yazi_tipi(9), state="disabled",
                                highlightthickness=1, highlightbackground=RENKLER["border"], wrap="word")
        self.yorum_kutusu.pack(fill="x", pady=(2, 6))
        row = tk.Frame(b, bg=RENKLER["bg"]); row.pack(fill="x")
        self.yorum_var = tk.StringVar()
        ent = giris_olustur(row, self.yorum_var, 50); ent.pack(side="left", fill="x", expand=True, ipady=3)
        ent.bind("<Return>", lambda _e: self._yorum_gonder() or "break")
        DuzButon(row, "Gönder", self._yorum_gonder, "secondary", pady=4).pack(side="left", padx=(8, 0))
        bar = tk.Frame(b, bg=RENKLER["bg"]); bar.pack(fill="x", pady=(12, 0))
        DuzButon(bar, "Düzenle", lambda: (self.destroy(), duzenlenince(harcama_id)), "primary").pack(side="left")
        DuzButon(bar, "Sil", lambda: (self.destroy(), silinince(harcama_id)), "danger").pack(side="left", padx=8)
        DuzButon(bar, "Kapat", self.destroy, "ghost").pack(side="right")
        self._yukle()
        self.goster(ent)

    def _yukle(self):
        self.yorum_kutusu.config(state="normal")
        self.yorum_kutusu.delete("1.0", "end")
        items = self.servis.vt.yorumlari_listele(self.hid)
        if not items:
            self.yorum_kutusu.insert("end", "Henüz yorum yok.")
        for c in items:
            self.yorum_kutusu.insert("end", f"{c['author']} • {c['created_at'][:16]}\n", "h")
            self.yorum_kutusu.insert("end", c["body"] + "\n\n")
        self.yorum_kutusu.tag_configure("h", foreground=RENKLER["muted"], font=yazi_tipi(8, "bold"))
        self.yorum_kutusu.config(state="disabled")

    def _yorum_gonder(self):
        try:
            self.servis.yorum_ekle(self.hid, self.ben_id, self.yorum_var.get())
        except Exception as exc:
            return self.hata_goster(exc)
        self.yorum_var.set("")
        self._yukle()
