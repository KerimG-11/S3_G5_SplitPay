import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from arayuz.tema import RENKLER, yazi_tipi
from arayuz.bilesenler import (DuzButon, Kart, VeriTablosu, CubukGrafik, AramaKutusu,
                         AltCizgiliSekmeler, etiket)
from arayuz.pencereler import (HarcamaPenceresi, HarcamaDetayPenceresi, OdemePenceresi, GrupPenceresi, UyeEklemePenceresi,
                         KullaniciPenceresi, tarih_bicimle, acilir_liste)
from modeller.varliklar import KATEGORILER
from modeller.para import para_bicimle, PARA_BIRIMLERI
from servisler.harcama_servisi import HarcamaServisi, harcamalari_filtrele
from servisler.disari_aktarma_servisi import DisariAktarmaServisi

TUM_KATEGORILER, TUM_KISILER, TUM_AYLAR = "Tüm kategoriler", "Tüm kişiler", "Tüm aylar"
AYLAR_TR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def ay_etiketi(ym):
    y, m = ym.split("-")
    return f"{AYLAR_TR[int(m) - 1]} {y}"


def coklu_bicimle(d):
    """{'TRY': 100, 'USD': 5} -> '1,00 ₺ • $0,05' """
    return "  •  ".join(para_bicimle(v, c) for c, v in d.items()) if d else para_bicimle(0)


def bakiye_metni(kurus, pb):
    if kurus > 0:
        return f"alacaklı {para_bicimle(kurus, pb)}"
    if kurus < 0:
        return f"borçlu {para_bicimle(-kurus, pb)}"
    return "hesap denk"


class SplitPayUygulamasi(tk.Tk):
    """SplitPay masaüstü arayüzü (GUI katmanı)."""

    def __init__(self, veritabani_yoneticisi, harcama_servisi=None):
        super().__init__()
        self.vt = veritabani_yoneticisi
        self.servis = harcama_servisi or HarcamaServisi(veritabani_yoneticisi)
        self.title("SplitPay — Ortak Harcama ve Borç Yönetimi")
        self.geometry("1320x820")
        self.minsize(1080, 680)
        self.configure(bg=RENKLER["bg"])
        self.option_add("*Font", yazi_tipi(10))
        self.report_callback_exception = self._tk_hatasi

        self.gorunum, self.grup_no, self.ozet, self.genel = "dashboard", None, None, None
        self._bildirim_isi = None

        self._stilleri_ayarla()
        self._kenar_cubugunu_olustur()
        self._ana_alani_olustur()
        self.bind("<Control-n>", lambda _e: self.harcama_ekle())
        self.bind("<Control-f>", lambda _e: self.arama_kutusu.focus_set())
        self.bind("<F5>", lambda _e: self.tumunu_yenile())
        self.tumunu_yenile(ilk=True)

    # ------------------------------------------------------------------ stil
    def _stilleri_ayarla(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", font=yazi_tipi(10))
        st.configure("Treeview", rowheight=40, font=yazi_tipi(10), background=RENKLER["surface"], fieldbackground=RENKLER["surface"],
                     foreground=RENKLER["text"], borderwidth=0)
        st.configure("Treeview.Heading", font=yazi_tipi(9, "bold"), background=RENKLER["stripe"], foreground=RENKLER["muted"],
                     relief="flat", padding=(8, 10), borderwidth=0)
        st.map("Treeview.Heading", background=[("active", RENKLER["border"])])
        st.map("Treeview", background=[("selected", RENKLER["primary_soft"])], foreground=[("selected", RENKLER["text"])])
        st.configure("TCombobox", padding=6, fieldbackground="white", bordercolor=RENKLER["border"], arrowcolor=RENKLER["muted"])
        st.configure("Vertical.TScrollbar", background=RENKLER["border"], troughcolor=RENKLER["surface"], borderwidth=0,
                     arrowsize=12)
        st.map("TCombobox", fieldbackground=[("readonly", "white")], background=[("readonly", "white")],
               foreground=[("readonly", RENKLER["text"])], selectbackground=[("readonly", "white")],
               selectforeground=[("readonly", RENKLER["text"])])
        self.option_add("*TCombobox*Listbox.font", yazi_tipi(10))

    def _tk_hatasi(self, exc, deger, tb):
        import traceback
        traceback.print_exception(exc, deger, tb)
        messagebox.showerror("Beklenmeyen Hata", f"{deger}\n\nAyrıntılar konsola yazıldı.", parent=self)

    # ------------------------------------------------------------------ kenar çubuğu
    def _kenar_cubugunu_olustur(self):
        self.sidebar = tk.Frame(self, bg=RENKLER["sidebar"], width=270)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        logo = tk.Frame(self.sidebar, bg=RENKLER["sidebar"], padx=20, pady=20)
        logo.pack(fill="x")
        tk.Label(logo, text="◆", bg=RENKLER["sidebar"], fg=RENKLER["primary"], font=yazi_tipi(20, "bold")).pack(side="left")
        tk.Label(logo, text=" SplitPay", bg=RENKLER["sidebar"], fg="white", font=yazi_tipi(18, "bold")).pack(side="left")

        self.gezinti_genel = self._kenar_satiri(self.sidebar, "▦  Genel Bakış", "", self.genel_bakisi_goster)
        head = tk.Frame(self.sidebar, bg=RENKLER["sidebar"], padx=20, pady=16)
        head.pack(fill="x")
        tk.Label(head, text="GRUPLAR", bg=RENKLER["sidebar"], fg="#64748B", font=yazi_tipi(8, "bold")).pack(side="left")
        plus = tk.Label(head, text="＋ Yeni", bg=RENKLER["sidebar"], fg=RENKLER["primary"], font=yazi_tipi(9, "bold"), cursor="hand2")
        plus.pack(side="right")
        plus.bind("<Button-1>", lambda _e: self.yeni_grup())
        self.gruplar_kutusu = tk.Frame(self.sidebar, bg=RENKLER["sidebar"])
        self.gruplar_kutusu.pack(fill="x")

        bottom = tk.Frame(self.sidebar, bg=RENKLER["sidebar"], padx=16, pady=14)
        bottom.pack(side="bottom", fill="x")
        tk.Label(bottom, text="BEN KİMİM?", bg=RENKLER["sidebar"], fg="#64748B", font=yazi_tipi(8, "bold")).pack(anchor="w")
        self.ben_var = tk.StringVar()
        self.ben_listesi = ttk.Combobox(bottom, textvariable=self.ben_var, state="readonly")
        self.ben_listesi.pack(fill="x", pady=(4, 8))
        self.ben_listesi.bind("<<ComboboxSelected>>", self._ben_secildi)
        DuzButon(bottom, "＋ Yeni Kişi", self.yeni_kisi, "dark").pack(fill="x")

    def _kenar_satiri(self, parent, text, chip, command, chip_color=None):
        row = tk.Frame(parent, bg=RENKLER["sidebar"], padx=20, pady=10, cursor="hand2")
        row.pack(fill="x")
        ad = tk.Label(row, text=text, bg=RENKLER["sidebar"], fg="#E2E8F0", font=yazi_tipi(10, "bold"), anchor="w")
        ad.pack(side="left")
        chip_lbl = tk.Label(row, text=chip, bg=RENKLER["sidebar"], fg=chip_color or "#94A3B8", font=yazi_tipi(9, "bold"))
        chip_lbl.pack(side="right")
        widgets = (row, ad, chip_lbl)

        def paint(bg):
            for w in widgets:
                w.config(bg=bg)

        for w in widgets:
            w.bind("<Button-1>", lambda _e: command())
            w.bind("<Enter>", lambda _e: row._aktif or paint(RENKLER["sidebar_hover"]))
            w.bind("<Leave>", lambda _e: row._aktif or paint(RENKLER["sidebar"]))
        row._aktif, row._boya = False, paint
        return row

    def _aktif_ayarla(self, row, active):
        row._aktif = active
        row._boya(RENKLER["sidebar_active"] if active else RENKLER["sidebar"])

    # ------------------------------------------------------------------ ana alan
    def _ana_alani_olustur(self):
        self.main = tk.Frame(self, bg=RENKLER["bg"], padx=28, pady=22)
        self.main.pack(side="left", fill="both", expand=True)
        self.genel_gorunum = tk.Frame(self.main, bg=RENKLER["bg"])
        self.grup_gorunumu = tk.Frame(self.main, bg=RENKLER["bg"])
        self._genel_bakisi_olustur()
        self._grup_gorunumunu_olustur()
        self.bildirim_cubugu = tk.Frame(self, bg="#0F172A", padx=16, pady=10)
        self.bildirim_etiketi = tk.Label(self.bildirim_cubugu, bg="#0F172A", fg="white", font=yazi_tipi(10))
        self.bildirim_etiketi.pack(side="left")
        self.bildirim_dugmesi = tk.Label(self.bildirim_cubugu, bg="#0F172A", fg=RENKLER["primary"], font=yazi_tipi(10, "bold"), cursor="hand2")
        self.bildirim_dugmesi.pack(side="left", padx=(16, 0))

    def bildirim_goster(self, text, eylem_metni=None, eylem=None, ms=7000):
        self.bildirim_etiketi.config(text=text)
        self.bildirim_dugmesi.config(text=eylem_metni or "")
        self.bildirim_dugmesi.bind("<Button-1>", lambda _e: (self.bildirim_cubugu.place_forget(), eylem and eylem()))
        self.bildirim_cubugu.place(relx=0.55, rely=0.97, anchor="s")
        self.bildirim_cubugu.lift()
        if self._bildirim_isi:
            self.after_cancel(self._bildirim_isi)
        self._bildirim_isi = self.after(ms, self.bildirim_cubugu.place_forget)

    # ---- genel bakış
    def _genel_bakisi_olustur(self):
        d = self.genel_gorunum
        etiket(d, "Genel Bakış", bold=True, size=22).pack(anchor="w")
        self.genel_alt_baslik = etiket(d, "", muted=True)
        self.genel_alt_baslik.pack(anchor="w", pady=(0, 14))
        cards = tk.Frame(d, bg=RENKLER["bg"])
        cards.pack(fill="x", pady=(0, 16))
        self.kart_alacak = Kart(cards, "Toplam alacağın", color=RENKLER["pos"])
        self.kart_borc = Kart(cards, "Toplam borcun", color=RENKLER["neg"])
        self.kart_net = Kart(cards, "Net durum")
        for c in (self.kart_alacak, self.kart_borc, self.kart_net):
            c.pack(side="left", fill="x", expand=True, padx=(0, 12))
        cols = tk.Frame(d, bg=RENKLER["bg"])
        cols.pack(fill="both", expand=True)
        left = tk.Frame(cols, bg=RENKLER["bg"])
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        right = tk.Frame(cols, bg=RENKLER["bg"])
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        etiket(left, "Gruplarım", bold=True, size=12).pack(anchor="w", pady=(0, 6))
        self.genel_gruplar = VeriTablosu(left, [("g", "Grup", 220, "w", True), ("b", "Durumun", 200, "e")], height=7)
        self.genel_gruplar.pack(fill="both", expand=True)
        self.genel_gruplar.acma_bagla(lambda: self.grubu_goster(int(self.genel_gruplar.secili())))
        etiket(right, "Kişiler (tüm gruplar)", bold=True, size=12).pack(anchor="w", pady=(0, 6))
        self.genel_kisiler = VeriTablosu(right, [("p", "Kişi", 200, "w", True), ("b", "Net durum", 200, "e")], height=7)
        self.genel_kisiler.pack(fill="both", expand=True)
        etiket(d, "Son etkinlikler", bold=True, size=12).pack(anchor="w", pady=(14, 6))
        self.genel_etkinlik = VeriTablosu(d, [("t", "Zaman", 150, "w"), ("g", "Grup", 180, "w"),
                                             ("m", "Olay", 500, "w", True)], height=6)
        self.genel_etkinlik.pack(fill="both", expand=True)

    # ---- grup görünümü
    def _grup_gorunumunu_olustur(self):
        g = self.grup_gorunumu
        head = tk.Frame(g, bg=RENKLER["bg"])
        head.pack(fill="x")
        basliklar = tk.Frame(head, bg=RENKLER["bg"])
        basliklar.pack(side="left")
        self.grup_basligi = etiket(basliklar, "", bold=True, size=22)
        self.grup_basligi.pack(anchor="w")
        self.grup_alt_basligi = etiket(basliklar, "", muted=True)
        self.grup_alt_basligi.pack(anchor="w")
        btns = tk.Frame(head, bg=RENKLER["bg"])
        btns.pack(side="right")
        DuzButon(btns, "＋  Harcama Ekle", self.harcama_ekle, "primary", padx=18, pady=9).pack(side="left", padx=4)
        DuzButon(btns, "Ödeme Kaydet", self.odeme_yap, "outline_primary", pady=9).pack(side="left", padx=4)
        DuzButon(btns, "CSV Aktar", self.disa_aktar_menusu, "ghost", pady=9).pack(side="left", padx=4)
        DuzButon(btns, "⚙ Ayarlar", self.grup_duzenle, "ghost", pady=9).pack(side="left", padx=4)

        cards = tk.Frame(g, bg=RENKLER["bg"])
        cards.pack(fill="x", pady=(16, 14))
        self.kart_toplam = Kart(cards, "Grup toplam harcaması")
        self.kart_ben = Kart(cards, "Senin durumun")
        self.kart_sayi = Kart(cards, "Harcama sayısı")
        for c in (self.kart_toplam, self.kart_ben, self.kart_sayi):
            c.pack(side="left", fill="x", expand=True, padx=(0, 12))

        self.sekme_yoneticisi = AltCizgiliSekmeler(g)
        self.sekme_yoneticisi.pack(fill="both", expand=True)
        self.sekmeler = {}
        for key, text in [("exp", "Harcamalar"), ("bal", "Bakiyeler"), ("pay", "Ödemeler"), ("rep", "Raporlar"),
                          ("act", "Etkinlik"), ("mem", "Üyeler"), ("trash", "Silinenler")]:
            self.sekmeler[key] = self.sekme_yoneticisi.add(key, text)

        self._harcamalar_sekmesini_olustur()
        self._bakiyeler_sekmesini_olustur()
        self._odemeler_sekmesini_olustur()
        self._raporlar_sekmesini_olustur()
        self._etkinlik_sekmesini_olustur()
        self._uyeler_sekmesini_olustur()
        self._cop_sekmesini_olustur()

    def _harcamalar_sekmesini_olustur(self):
        t = self.sekmeler["exp"]
        bar = tk.Frame(t, bg=RENKLER["surface"])
        bar.pack(fill="x", pady=(0, 12))
        self.arama_var = tk.StringVar()
        self.arama_kutusu = AramaKutusu(bar, self.arama_var, "Açıklama veya kişi ara...", width=28)
        self.arama_kutusu.pack(side="left")

        self.kategori_var, self.uye_var, self.ay_var = (
            tk.StringVar(value=TUM_KATEGORILER), tk.StringVar(value=TUM_KISILER), tk.StringVar(value=TUM_AYLAR)
        )
        self.kategori_listesi = acilir_liste(bar, self.kategori_var, [TUM_KATEGORILER] + KATEGORILER, 16)
        self.uye_listesi = acilir_liste(bar, self.uye_var, [TUM_KISILER], 16)
        self.ay_listesi = acilir_liste(bar, self.ay_var, [TUM_AYLAR], 14)
        for c in (self.kategori_listesi, self.uye_listesi, self.ay_listesi):
            c.pack(side="left", padx=(8, 0))
            c.bind("<<ComboboxSelected>>", lambda _e: self._harcama_listesini_doldur())
        self.arama_var.trace_add("write", lambda *_: self._harcama_listesini_doldur())
        DuzButon(bar, "Temizle", self._filtreleri_temizle, "secondary", pady=5).pack(side="left", padx=8)

        self.harcama_tablosu = VeriTablosu(t, [
            ("date", "Tarih", 100, "w"), ("desc", "Açıklama", 260, "w", True), ("cat", "Kategori", 110, "w"),
            ("payer", "Ödeyen", 140, "w"), ("amount", "Tutar", 130, "e"), ("effect", "Senin için", 190, "e")
        ], height=12)
        self.harcama_tablosu.pack(fill="both", expand=True)
        self.harcama_tablosu.acma_bagla(self.ayrinti_ac)
        self.harcama_tablosu.secim_bagla(self._harcama_dugmelerini_guncelle)
        self.harcama_tablosu.tree.bind("<Delete>", lambda _e: self.harcama_sil())

        self.menu = tk.Menu(self, tearoff=0)
        for text, cmd in [("Ayrıntı / Yorumlar", self.ayrinti_ac), ("Düzenle", self.harcama_duzenle),
                          ("Çoğalt", self.harcama_cogalt), ("Sil", self.harcama_sil)]:
            self.menu.add_command(label=text, command=cmd)
        self.harcama_tablosu.tree.bind("<Button-3>", self._sag_tik_menusu)
        self.harcama_tablosu.tree.bind("<Button-2>", self._sag_tik_menusu)

        act = tk.Frame(t, bg=RENKLER["surface"])
        act.pack(side="bottom", fill="x", pady=(10, 0))
        self.dugme_ayrinti = DuzButon(act, "Ayrıntı / Yorum", self.ayrinti_ac, "secondary", pady=5)
        self.dugme_duzenle = DuzButon(act, "Düzenle", self.harcama_duzenle, "secondary", pady=5)
        self.dugme_cogalt = DuzButon(act, "Çoğalt", self.harcama_cogalt, "secondary", pady=5)
        self.dugme_sil = DuzButon(act, "Sil", self.harcama_sil, "danger", pady=5)
        for b in (self.dugme_ayrinti, self.dugme_duzenle, self.dugme_cogalt, self.dugme_sil):
            b.pack(side="left", padx=(0, 8))
        self.filtre_toplami = etiket(act, "", muted=True)
        self.filtre_toplami.pack(side="right")
        self._yeniden_paketle(self.harcama_tablosu)

    @staticmethod
    def _yeniden_paketle(widget):
        """Alt eylem çubuğunun görünür kalması için liste, çubuktan sonra yeniden paketlenir."""
        widget.pack_forget()
        widget.pack(fill="both", expand=True)

    def _bakiyeler_sekmesini_olustur(self):
        t = self.sekmeler["bal"]
        left = tk.Frame(t, bg=RENKLER["surface"])
        left.pack(side="left", fill="both", expand=True, padx=(0, 14))
        right = tk.Frame(t, bg=RENKLER["surface"])
        right.pack(side="left", fill="both", expand=True)
        etiket(left, "Üye net bakiyeleri", bold=True, size=12).pack(anchor="w", pady=(0, 6))
        self.bakiye_grafigi = CubukGrafik(left)
        self.bakiye_grafigi.pack(fill="both", expand=True)
        hdr = tk.Frame(right, bg=RENKLER["surface"])
        hdr.pack(fill="x", pady=(0, 6))
        self.oneri_basligi = etiket(hdr, "Önerilen ödemeler", bold=True, size=12)
        self.oneri_basligi.pack(side="left")
        self.sadelestir_var = tk.BooleanVar(value=True)
        tk.Checkbutton(hdr, text="Borçları sadeleştir", variable=self.sadelestir_var, command=self._sadelestirmeyi_degistir,
                       bg=RENKLER["surface"], activebackground=RENKLER["surface"], font=yazi_tipi(9)).pack(side="right")
        self.oneri_tablosu = VeriTablosu(right, [("from", "Borçlu", 140, "w", True), ("to", "Alacaklı", 140, "w", True),
                                               ("amount", "Tutar", 120, "e")], height=9)
        self.oneri_tablosu.pack(fill="both", expand=True)
        self.oneri_tablosu.acma_bagla(self.secili_odemeyi_kaydet)
        DuzButon(right, "Seçili ödemeyi kaydet  →", self.secili_odemeyi_kaydet, "primary", pady=8).pack(fill="x", pady=(10, 0))
        self.hesap_denk_etiketi = etiket(right, "", muted=True)
        self.hesap_denk_etiketi.pack(pady=(8, 0))

    def _odemeler_sekmesini_olustur(self):
        t = self.sekmeler["pay"]
        self.odeme_tablosu = VeriTablosu(t, [("date", "Tarih", 100, "w"), ("from", "Ödeyen", 160, "w"),
                                        ("to", "Alan", 160, "w"), ("amount", "Tutar", 130, "e"),
                                        ("note", "Not", 300, "w", True)], height=12)
        self.odeme_tablosu.pack(fill="both", expand=True)
        act = tk.Frame(t, bg=RENKLER["surface"])
        act.pack(side="bottom", fill="x", pady=(10, 0))
        DuzButon(act, "＋ Yeni ödeme", self.odeme_yap, "primary", pady=5).pack(side="left", padx=(0, 8))
        DuzButon(act, "Seçili ödemeyi sil", self.odeme_kaydini_sil, "danger", pady=5).pack(side="left")
        self._yeniden_paketle(self.odeme_tablosu)

    def _raporlar_sekmesini_olustur(self):
        t = self.sekmeler["rep"]
        top = tk.Frame(t, bg=RENKLER["surface"])
        top.pack(fill="both", expand=True)
        a = tk.Frame(top, bg=RENKLER["surface"])
        a.pack(side="left", fill="both", expand=True, padx=(0, 10))
        b = tk.Frame(top, bg=RENKLER["surface"])
        b.pack(side="left", fill="both", expand=True, padx=(10, 0))
        etiket(a, "Kategoriye göre harcama", bold=True, size=12).pack(anchor="w", pady=(0, 6))
        self.kategori_grafigi = CubukGrafik(a)
        self.kategori_grafigi.pack(fill="both", expand=True)
        etiket(b, "Aylara göre harcama", bold=True, size=12).pack(anchor="w", pady=(0, 6))
        self.ay_grafigi = CubukGrafik(b)
        self.ay_grafigi.pack(fill="both", expand=True)
        etiket(t, "Kişi bazında", bold=True, size=12).pack(anchor="w", pady=(12, 6))
        self.rapor_tablosu = VeriTablosu(t, [("n", "Üye", 200, "w", True), ("paid", "Ödediği", 150, "e"),
                                        ("owed", "Payı", 150, "e"), ("net", "Fark", 150, "e")], height=5)
        self.rapor_tablosu.pack(fill="x")

    def _etkinlik_sekmesini_olustur(self):
        self.etkinlik_tablosu = VeriTablosu(self.sekmeler["act"], [("t", "Zaman", 160, "w"), ("m", "Olay", 700, "w", True)], height=14)
        self.etkinlik_tablosu.pack(fill="both", expand=True)

    def _uyeler_sekmesini_olustur(self):
        t = self.sekmeler["mem"]
        self.uye_tablosu = VeriTablosu(t, [("name", "Ad Soyad", 220, "w", True), ("email", "E-posta", 240, "w"),
                                        ("bal", "Bakiye", 200, "e"), ("me", "", 70, "center")], height=12)
        self.uye_tablosu.pack(fill="both", expand=True)
        act = tk.Frame(t, bg=RENKLER["surface"])
        act.pack(side="bottom", fill="x", pady=(10, 0))
        for text, cmd, tur in [("＋ Gruba kişi ekle", self.uye_ekle, "primary"),
                                ("Düzenle", self.uye_duzenle, "secondary"),
                                ("Ben olarak seç", self.secileni_ben_yap, "secondary"),
                                ("Gruptan çıkar", self.uye_cikar, "danger")]:
            DuzButon(act, text, cmd, tur, pady=5).pack(side="left", padx=(0, 8))
        DuzButon(act, "Grubu sil", self.grup_sil, "ghost", pady=5).pack(side="right")
        self._yeniden_paketle(self.uye_tablosu)

    def _cop_sekmesini_olustur(self):
        t = self.sekmeler["trash"]
        etiket(t, "Silinen harcamalar ve ödemeler burada tutulur; geri alabilir veya kalıcı olarak silebilirsiniz.",
              muted=True).pack(anchor="w", pady=(0, 8))
        self.cop_tablosu = VeriTablosu(t, [("kind", "Tür", 90, "w"), ("date", "Tarih", 100, "w"),
                                          ("desc", "Açıklama", 380, "w", True), ("amount", "Tutar", 130, "e")], height=12)
        self.cop_tablosu.pack(fill="both", expand=True)
        act = tk.Frame(t, bg=RENKLER["surface"])
        act.pack(side="bottom", fill="x", pady=(10, 0))
        DuzButon(act, "↶ Geri al", self.cop_geri_al, "primary", pady=5).pack(side="left", padx=(0, 8))
        DuzButon(act, "Kalıcı sil", self.copu_kalici_sil, "danger", pady=5).pack(side="left")
        self._yeniden_paketle(self.cop_tablosu)

    # ------------------------------------------------------------------ yenileme
    @property
    def ben_id(self):
        return self.servis.ben_id_getir()

    def tumunu_yenile(self, ilk=False):
        kullanicilar = self.vt.kullanicilari_listele()
        self._ben_haritasi = {u["name"]: u["id"] for u in kullanicilar}
        self.ben_listesi["values"] = list(self._ben_haritasi)
        ben = self.ben_id
        self.ben_var.set(next((u["name"] for u in kullanicilar if u["id"] == ben), ""))
        self.genel = self.servis.genel_bakis_getir(ben) if ben else None
        gruplar = self.vt.gruplari_listele()
        for w in self.gruplar_kutusu.winfo_children():
            w.destroy()
        self._grup_satirlari = {}
        grup_bakiyeleri = {g["id"]: g for g in (self.genel["gruplar"] if self.genel else [])}
        for g in gruplar:
            b = grup_bakiyeleri.get(g["id"])
            chip, color = "", None
            if b and b["bakiye"] > 0:
                chip, color = "+" + para_bicimle(b["bakiye"], g["currency"]), RENKLER["primary"]
            elif b and b["bakiye"] < 0:
                chip, color = para_bicimle(b["bakiye"], g["currency"]), "#F87171"
            kisa_baslik = g["title"] if len(g["title"]) <= 17 else g["title"][:16].rstrip() + "…"
            self._grup_satirlari[g["id"]] = self._kenar_satiri(self.gruplar_kutusu, "# " + kisa_baslik, chip,
                                                       lambda grup_no=g["id"]: self.grubu_goster(grup_no), color)
        if not gruplar:
            tk.Label(self.gruplar_kutusu, text="Henüz grup yok.\n“＋ Yeni” ile başlayın.", bg=RENKLER["sidebar"], fg="#64748B",
                     font=yazi_tipi(9), justify="left").pack(anchor="w", padx=20, pady=8)
        if ilk:
            last = self.vt.ayar_getir("last_group", "")
            if last.isdigit() and int(last) in self._grup_satirlari:
                self.grup_no, self.gorunum = int(last), "group"
        if self.gorunum == "group" and self.grup_no not in self._grup_satirlari:
            self.gorunum, self.grup_no = "dashboard", None
        self.gorunumu_yenile()

    def gorunumu_yenile(self):
        self._aktif_ayarla(self.gezinti_genel, self.gorunum == "dashboard")
        for grup_no, row in self._grup_satirlari.items():
            self._aktif_ayarla(row, self.gorunum == "group" and grup_no == self.grup_no)
        if self.gorunum == "dashboard":
            self.grup_gorunumu.pack_forget()
            self.genel_gorunum.pack(fill="both", expand=True)
            self._genel_bakisi_doldur()
        else:
            self.genel_gorunum.pack_forget()
            self.grup_gorunumu.pack(fill="both", expand=True)
            self._grubu_doldur()

    grup_gorunumlerini_yenile = gorunumu_yenile  # eski adla uyumluluk

    def genel_bakisi_goster(self):
        self.gorunum, self.grup_no = "dashboard", None
        self.gorunumu_yenile()

    def grubu_goster(self, grup_no):
        self.gorunum, self.grup_no = "group", grup_no
        self.vt.ayar_kaydet("last_group", grup_no)
        self._filtreleri_temizle(refill=False)
        self.gorunumu_yenile()

    # ---- genel bakış doldur
    def _genel_bakisi_doldur(self):
        ben, d = self.ben_id, self.genel
        isimler = {u["id"]: u["name"] for u in self.vt.kullanicilari_listele()}
        self.genel_alt_baslik.config(text=f"Merhaba {isimler.get(ben, '')}! Tüm gruplardaki durumun aşağıda."
                             if ben else "Soldaki “Ben kimim?” menüsünden kendinizi seçin.")
        if d:
            self.kart_alacak.set(coklu_bicimle(d["alacak"]), RENKLER["pos"])
            self.kart_borc.set(coklu_bicimle(d["borc"]), RENKLER["neg"])
            net_deger = {c: d["alacak"].get(c, 0) - d["borc"].get(c, 0) for c in set(d["alacak"]) | set(d["borc"])}
            self.kart_net.set(coklu_bicimle(net_deger) if net_deger else para_bicimle(0),
                           RENKLER["pos"] if sum(net_deger.values()) > 0 else RENKLER["neg"] if sum(net_deger.values()) < 0 else RENKLER["text"])
        else:
            for c in (self.kart_alacak, self.kart_borc, self.kart_net):
                c.set("—")
        satirlar = []
        for g in (d["gruplar"] if d else []):
            satirlar.append(dict(iid=g["id"], values=(g["title"], bakiye_metni(g["bakiye"], g["currency"])),
                             tags=("pos",) if g["bakiye"] > 0 else ("neg",) if g["bakiye"] < 0 else ("muted",),
                             keys={"b": g["bakiye"]}))
        self.genel_gruplar.satirlari_ayarla(satirlar, "Henüz bir grubun yok.")
        satirlar = []
        for kisi_id, per in (d["kisiler"] if d else {}).items():
            toplam = sum(per.values())
            txt = "  •  ".join(bakiye_metni(v, c) for c, v in per.items())
            satirlar.append(dict(iid=kisi_id, values=(d["isimler"].get(kisi_id, kisi_id), txt),
                             tags=("pos",) if toplam > 0 else ("neg",), keys={"b": toplam}))
        self.genel_kisiler.satirlari_ayarla(satirlar, "Kimseyle borç/alacak durumun yok. 🎉")
        grup_basliklari = {g["id"]: g["title"] for g in self.vt.gruplari_listele()}
        satirlar = [dict(iid=a["id"], values=(a["created_at"][:16], grup_basliklari.get(a["group_id"], "—"), a["message"]))
                for a in self.vt.etkinlikleri_listele(sinir=30)]
        self.genel_etkinlik.satirlari_ayarla(satirlar, "Henüz etkinlik yok.")

    # ---- grup doldur
    def _grubu_doldur(self):
        s = self.ozet = self.servis.grup_ozeti_getir(self.grup_no)
        g, pb, ben = s["grup"], s["currency"], self.ben_id
        self.grup_basligi.config(text=g["title"])
        self.grup_alt_basligi.config(text=f"{g['group_type']}  •  {len(s['uyeler'])} üye  •  {pb} ({PARA_BIRIMLERI[pb]})"
                               f"  •  {'Sadeleştirilmiş' if g['simplify_debts'] else 'Ayrıntılı'} borçlar")
        self.kart_toplam.set(para_bicimle(s["toplam_harcama"], pb))
        benim_bakiyem = s["bakiyeler"].get(ben) if ben in [m["id"] for m in s["uyeler"]] else None
        if benim_bakiyem is None:
            self.kart_ben.set("—", sub="Bu grubun üyesi değilsin" if ben else "‘Ben kimim?’ seçin")
        else:
            self.kart_ben.set(para_bicimle(abs(benim_bakiyem), pb),
                             RENKLER["pos"] if benim_bakiyem > 0 else RENKLER["neg"] if benim_bakiyem < 0 else RENKLER["text"],
                             "alacaklısın" if benim_bakiyem > 0 else "borçlusun" if benim_bakiyem < 0 else "hesabın denk")
        n = len(s["harcamalar"])
        self.kart_sayi.set(str(n), sub=f"ortalama {para_bicimle(s['toplam_harcama'] // n, pb)}" if n else "")

        # filtre seçenekleri
        self.uye_listesi["values"] = [TUM_KISILER] + [m["name"] for m in s["uyeler"]]
        aylar = sorted({e["expense_date"][:7] for e in s["harcamalar"]}, reverse=True)
        self.ay_listesi["values"] = [TUM_AYLAR] + [ay_etiketi(m) for m in aylar]
        self._ay_haritasi = {ay_etiketi(m): m for m in aylar}
        self._harcama_listesini_doldur()
        self._bakiyeleri_doldur()
        self._odemeleri_doldur()
        self._raporlari_doldur()
        self._etkinligi_doldur()
        self._uyeleri_doldur()
        self._copu_doldur()
        self.sadelestir_var.set(bool(g["simplify_debts"]))

    def _filtreleri_temizle(self, refill=True):
        self.arama_kutusu.temizle()
        self.kategori_var.set(TUM_KATEGORILER)
        self.uye_var.set(TUM_KISILER)
        self.ay_var.set(TUM_AYLAR)
        if refill and self.ozet:
            self._harcama_listesini_doldur()

    def _harcama_listesini_doldur(self):
        s = self.ozet
        if not s:
            return
        ben, pb = self.ben_id, s["currency"]
        uye = next((m["id"] for m in s["uyeler"] if m["name"] == self.uye_var.get()), None)
        gosterilen = harcamalari_filtrele(
            s["harcamalar"], self.arama_var.get(),
            "" if self.kategori_var.get() == TUM_KATEGORILER else self.kategori_var.get(), uye,
            getattr(self, "_ay_haritasi", {}).get(self.ay_var.get(), ""))
        satirlar = []
        for e in gosterilen:
            net_deger = e["odeyen_tutarlari"].get(ben, 0) - e["paylar"].get(ben, 0)
            dahil = ben in e["odeyen_tutarlari"] or ben in e["paylar"]
            if not dahil:
                etki, tag = "dahil değilsin", ("muted",)
            elif net_deger > 0:
                etki, tag = f"▲ alacağın {para_bicimle(net_deger, pb)}", ("pos",)
            elif net_deger < 0:
                etki, tag = f"▼ borcun {para_bicimle(-net_deger, pb)}", ("neg",)
            else:
                etki, tag = "net 0", ("muted",)
            tutar_metni = para_bicimle(e["total_cents"], pb)
            if e["currency"] != pb:
                tutar_metni += f" ({para_bicimle(e['amount_cents'], e['currency'])})"
            aciklama_metni = ("↻ " if e["recurrence"] else "") + e["description"]
            satirlar.append(dict(iid=e["id"], values=(tarih_bicimle(e["expense_date"]), aciklama_metni, e["category"],
                                                  e["odeyen_etiketi"], tutar_metni, etki), tags=tag,
                             keys={"date": e["expense_date"], "amount": e["total_cents"], "effect": net_deger}))
        bos = "Eşleşen harcama yok." if s["harcamalar"] else "Henüz harcama yok. “＋ Harcama Ekle” ile başlayın."
        self.harcama_tablosu.satirlari_ayarla(satirlar, bos)
        self.filtre_toplami.config(text=f"{len(gosterilen)} harcama  •  {para_bicimle(sum(e['total_cents'] for e in gosterilen), pb)}")
        self._harcama_dugmelerini_guncelle()

    def _harcama_dugmelerini_guncelle(self):
        on = self.harcama_tablosu.secili() is not None
        for b in (self.dugme_ayrinti, self.dugme_duzenle, self.dugme_cogalt, self.dugme_sil):
            b.etkin_ayarla(on)

    def _bakiyeleri_doldur(self):
        s = self.ozet
        pb, isimler = s["currency"], s["isimler"]
        items = sorted(((isimler.get(u, u), b) for u, b in s["bakiyeler"].items()), key=lambda x: -x[1])
        self.bakiye_grafigi.ciz(items, lambda v: para_bicimle(v, pb, isaretli_goster=True), iki_yonlu=True, bos="Üye yok.")
        simple = bool(s["grup"]["simplify_debts"])
        self.oneri_basligi.config(text="Önerilen ödemeler" if simple else "Kim kime borçlu")
        satirlar = [dict(iid=f"{t['from_user_id']}:{t['to_user_id']}:{t['amount_cents']}",
                     values=(t["from_name"], t["to_name"], para_bicimle(t["amount_cents"], pb)),
                     keys={"amount": t["amount_cents"]}) for t in s["transferler"]]
        self.oneri_tablosu.satirlari_ayarla(satirlar, "Açık borç yok.")
        self.hesap_denk_etiketi.config(text="" if satirlar else "✓ Herkesin hesabı denk")

    def _odemeleri_doldur(self):
        s = self.ozet
        satirlar = [dict(iid=p["id"], values=(tarih_bicimle(p["payment_date"]), p["from_name"], p["to_name"],
                                           para_bicimle(p["amount_cents"], s["currency"]), p["note"]),
                     keys={"date": p["payment_date"], "amount": p["amount_cents"]}) for p in s["odemeler"]]
        self.odeme_tablosu.satirlari_ayarla(satirlar, "Henüz ödeme kaydedilmedi.")

    def _raporlari_doldur(self):
        r = self.servis.raporlari_getir(self.grup_no)
        pb, isimler = r["currency"], r["isimler"]
        fmt = lambda v: para_bicimle(v, pb)
        self.kategori_grafigi.ciz(list(r["kategoriye_gore"].items()), fmt)
        self.ay_grafigi.ciz([(ay_etiketi(m), v) for m, v in r["aya_gore"].items()], fmt)
        satirlar = []
        for u in {*r["odenen"], *r["pay_tutari"]}:
            p, o = r["odenen"].get(u, 0), r["pay_tutari"].get(u, 0)
            satirlar.append(dict(iid=u, values=(isimler.get(u, u), fmt(p), fmt(o), para_bicimle(p - o, pb, isaretli_goster=True)),
                             tags=("pos",) if p > o else ("neg",) if p < o else (),
                             keys={"paid": p, "owed": o, "net": p - o}))
        self.rapor_tablosu.satirlari_ayarla(satirlar, "Veri yok.")

    def _etkinligi_doldur(self):
        satirlar = [dict(iid=a["id"], values=(a["created_at"][:16], a["message"])) for a in self.vt.etkinlikleri_listele(self.grup_no)]
        self.etkinlik_tablosu.satirlari_ayarla(satirlar, "Henüz etkinlik yok.")

    def _uyeleri_doldur(self):
        s, ben = self.ozet, self.ben_id
        satirlar = []
        for m in s["uyeler"]:
            b = s["bakiyeler"].get(m["id"], 0)
            satirlar.append(dict(iid=m["id"], values=(m["name"], m["email"] or "—", bakiye_metni(b, s["currency"]),
                                                  "● ben" if m["id"] == ben else ""),
                             tags=("pos",) if b > 0 else ("neg",) if b < 0 else (), keys={"bal": b}))
        self.uye_tablosu.satirlari_ayarla(satirlar, "Grupta üye yok.")

    def _copu_doldur(self):
        pb = self.ozet["currency"]
        satirlar = []
        for e in self.vt.harcamalari_listele(self.grup_no, silindi=True):
            satirlar.append(dict(iid=f"e{e['id']}", values=("Harcama", tarih_bicimle(e["expense_date"]), e["description"],
                                                         para_bicimle(e["total_cents"], pb)), tags=("muted",)))
        for p in self.vt.odemeleri_listele(self.grup_no, silindi=True):
            satirlar.append(dict(iid=f"p{p['id']}", values=("Ödeme", tarih_bicimle(p["payment_date"]),
                                                         f"{p['from_name']} → {p['to_name']}",
                                                         para_bicimle(p["amount_cents"], pb)), tags=("muted",)))
        self.cop_tablosu.satirlari_ayarla(satirlar, "Çöp kutusu boş.")

    # ------------------------------------------------------------------ eylemler: harcama
    def _uye_gerekli_mi(self):
        if not self.ozet["uyeler"]:
            messagebox.showinfo("Üye gerekli", "Önce gruba en az bir üye ekleyin (Üyeler sekmesi).", parent=self)
            return False
        return True

    def harcama_ekle(self):
        if self.gorunum != "group" or not self._uye_gerekli_mi():
            return
        HarcamaPenceresi(self, self.servis, self.grup_no, kaydedilince=lambda: self._degisiklik_sonrasi("Harcama eklendi"),
                         varsayilan_odeyen=self.ben_id)

    def _secili_harcama(self):
        sel = self.harcama_tablosu.secili()
        if not sel:
            messagebox.showwarning("Uyarı", "Lütfen listeden bir harcama seçin.", parent=self)
            return None
        return int(sel)

    def harcama_duzenle(self, hid=None):
        hid = hid or self._secili_harcama()
        if hid:
            e = self.vt.harcama_getir(hid)
            HarcamaPenceresi(self, self.servis, e["group_id"], harcama=e,
                             kaydedilince=lambda: self._degisiklik_sonrasi("Harcama güncellendi"))

    def harcama_cogalt(self):
        hid = self._secili_harcama()
        if hid:
            HarcamaPenceresi(self, self.servis, self.grup_no, sablon=self.vt.harcama_getir(hid),
                             kaydedilince=lambda: self._degisiklik_sonrasi("Harcama eklendi"))

    def ayrinti_ac(self):
        hid = self._secili_harcama()
        if hid:
            HarcamaDetayPenceresi(self, self.servis, hid, self.ben_id, self.harcama_duzenle, self.harcama_sil)

    def harcama_sil(self, hid=None):
        hid = hid if isinstance(hid, int) else self._secili_harcama()
        if not hid:
            return
        e = self.vt.harcama_getir(hid)
        if not messagebox.askyesno("Harcamayı sil", f"“{e['description']}” silinsin mi?\n(Silinenler sekmesinden geri alabilirsiniz.)",
                                   parent=self):
            return
        try:
            self.servis.harcama_sil(hid)
        except Exception as exc:
            return messagebox.showerror("Hata", str(exc), parent=self)
        self.tumunu_yenile()
        self.bildirim_goster("Harcama silindi", "Geri al", lambda: (self.servis.harcama_geri_al(hid), self.tumunu_yenile()))

    def _sag_tik_menusu(self, event):
        row = self.harcama_tablosu.tree.identify_row(event.y)
        if row:
            self.harcama_tablosu.tree.selection_set(row)
            self.menu.tk_popup(event.x_root, event.y_root)

    # ---- ödeme
    def odeme_yap(self, gonderen_id=None, alan_id=None, tutar=None):
        if self.gorunum != "group" or not self._uye_gerekli_mi():
            return
        if len(self.ozet["uyeler"]) < 2:
            return messagebox.showinfo("Üye gerekli", "Ödeme için grupta en az iki üye olmalı.", parent=self)
        OdemePenceresi(self, self.servis, self.grup_no, gonderen_id, alan_id, tutar,
                       kaydedilince=lambda: self._degisiklik_sonrasi("Ödeme kaydedildi"))

    def secili_odemeyi_kaydet(self):
        sel = self.oneri_tablosu.secili()
        if not sel:
            return messagebox.showwarning("Uyarı", "Kaydetmek için bir satır seçin.", parent=self)
        f, t, a = (int(x) for x in sel.split(":"))
        self.odeme_yap(f, t, a)

    def odeme_kaydini_sil(self):
        sel = self.odeme_tablosu.secili()
        if not sel:
            return messagebox.showwarning("Uyarı", "Silmek için bir ödeme seçin.", parent=self)
        if messagebox.askyesno("Ödemeyi sil", "Bu ödeme kaydı silinsin mi? (Geri alınabilir)", parent=self):
            odeme_no = int(sel)
            self.servis.odeme_sil(odeme_no, self.grup_no)
            self.tumunu_yenile()
            self.bildirim_goster("Ödeme silindi", "Geri al", lambda: (self.servis.odeme_geri_al(odeme_no, self.grup_no), self.tumunu_yenile()))

    def _sadelestirmeyi_degistir(self):
        g = self.ozet["grup"]
        try:
            self.servis.grup_guncelle(g["id"], g["title"], g["group_type"], g["currency"], self.sadelestir_var.get())
        except Exception as exc:
            return messagebox.showerror("Hata", str(exc), parent=self)
        self.tumunu_yenile()

    # ---- grup & üye
    def yeni_grup(self):
        GrupPenceresi(self, self.servis, kaydedilince=lambda grup_no: (self.tumunu_yenile(), self.grubu_goster(grup_no)), ben_id=self.ben_id)

    def grup_duzenle(self):
        if self.gorunum == "group":
            GrupPenceresi(self, self.servis, grup=self.ozet["grup"], kaydedilince=lambda _g: self._degisiklik_sonrasi("Grup güncellendi"))

    def grup_sil(self):
        g = self.ozet["grup"]
        if messagebox.askyesno("Grubu sil", f"“{g['title']}” grubu ve içindeki TÜM harcama/ödemeler kalıcı olarak silinsin mi?\n"
                                            "Bu işlem geri alınamaz.", icon="warning", parent=self):
            self.servis.grup_sil(g["id"])
            self.gorunum, self.grup_no = "dashboard", None
            self.tumunu_yenile()

    def yeni_kisi(self):
        KullaniciPenceresi(self, self.servis, kaydedilince=self.tumunu_yenile)

    def uye_ekle(self):
        UyeEklemePenceresi(self, self.servis, self.grup_no, kaydedilince=lambda: self._degisiklik_sonrasi("Üye eklendi"))

    def _secili_uye(self):
        sel = self.uye_tablosu.secili()
        if not sel:
            messagebox.showwarning("Uyarı", "Önce listeden bir üye seçin.", parent=self)
            return None
        return int(sel)

    def uye_duzenle(self):
        kisi_id = self._secili_uye()
        if kisi_id:
            KullaniciPenceresi(self, self.servis, kullanici=self.vt.kullanici_getir(kisi_id), kaydedilince=self.tumunu_yenile)

    def uye_cikar(self):
        kisi_id = self._secili_uye()
        if not kisi_id:
            return
        ad = self.ozet["isimler"].get(kisi_id, kisi_id)
        if not messagebox.askyesno("Gruptan çıkar", f"{ad} gruptan çıkarılsın mı?", parent=self):
            return
        try:
            self.servis.uye_cikar(self.grup_no, kisi_id)
        except Exception as exc:
            return messagebox.showerror("Çıkarılamadı", str(exc), parent=self)
        self.tumunu_yenile()

    def secileni_ben_yap(self):
        kisi_id = self._secili_uye()
        if kisi_id:
            self.servis.beni_ayarla(kisi_id)
            self.tumunu_yenile()

    def _ben_secildi(self, _e=None):
        self.servis.beni_ayarla(self._ben_haritasi.get(self.ben_var.get()))
        self.tumunu_yenile()

    # ---- çöp kutusu
    def cop_geri_al(self):
        sel = self.cop_tablosu.secili()
        if not sel:
            return messagebox.showwarning("Uyarı", "Geri almak için bir kayıt seçin.", parent=self)
        (self.servis.harcama_geri_al if sel[0] == "e" else
         lambda i: self.servis.odeme_geri_al(i, self.grup_no))(int(sel[1:]))
        self.tumunu_yenile()

    def copu_kalici_sil(self):
        sel = self.cop_tablosu.secili()
        if not sel:
            return messagebox.showwarning("Uyarı", "Silmek için bir kayıt seçin.", parent=self)
        if not messagebox.askyesno("Kalıcı sil", "Bu kayıt kalıcı olarak silinecek. Emin misiniz?", icon="warning", parent=self):
            return
        if sel[0] == "e":
            self.servis.harcamayi_kalici_sil(int(sel[1:]))
        else:
            self.servis.odemeyi_kalici_sil(int(sel[1:]), self.grup_no)
        self.tumunu_yenile()

    # ---- dışa aktarma
    def disa_aktar_menusu(self):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Harcamaları CSV olarak kaydet…", command=lambda: self._disa_aktar("expenses"))
        m.add_command(label="Bakiyeleri CSV olarak kaydet…", command=lambda: self._disa_aktar("balances"))
        x, y = self.winfo_pointerxy()
        m.tk_popup(x, y)

    def _disa_aktar(self, what):
        baslik = re.sub(r'[\\/:*?"<>|]+', "-", self.ozet["grup"]["title"])
        yol = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            initialfile=f"{baslik}-{'harcamalar' if what == 'expenses' else 'bakiyeler'}.csv")
        if not yol:
            return
        try:
            (DisariAktarmaServisi.harcamalari_disa_aktar if what == "expenses" else DisariAktarmaServisi.bakiyeleri_disa_aktar)(self.ozet, yol)
        except OSError as exc:
            return messagebox.showerror("Kaydedilemedi", str(exc), parent=self)
        self.bildirim_goster(f"Kaydedildi: {yol}")

    def _degisiklik_sonrasi(self, mesaj=None):
        self.tumunu_yenile()
        if mesaj:
            self.bildirim_goster(mesaj, ms=3500)