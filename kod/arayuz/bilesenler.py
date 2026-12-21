import tkinter as tk
from tkinter import ttk

from arayuz.tema import RENKLER, yazi_tipi, GRAFIK_RENKLERI


class DuzButon(tk.Label):
    """Tüm platformlarda aynı görünen modern hiyerarşili düz buton."""
    TURLER = {
        # (arka plan, yazı rengi, hover arka plan, çerçeve rengi)
        "primary": (RENKLER["primary"], "white", RENKLER["primary_dark"], RENKLER["primary"]),
        "secondary": (RENKLER["surface"], RENKLER["text"], RENKLER["bg"], RENKLER["border"]),
        "outline_primary": (RENKLER["surface"], RENKLER["primary_dark"], RENKLER["primary_soft"], RENKLER["primary"]),
        "danger": (RENKLER["danger_soft"], RENKLER["danger"], RENKLER["danger_hover"], RENKLER["danger_soft"]),
        "ghost": (RENKLER["surface"], RENKLER["muted"], RENKLER["bg"], RENKLER["surface"]),
        "dark": ("#1E293B", "#F8FAFC", "#334155", "#334155"),
    }

    def __init__(self, master, text, command=None, tur="primary", padx=14, pady=7, **kw):
        bg, fg, hover, border = self.TURLER[tur]
        super().__init__(master, text=text, bg=bg, fg=fg, padx=padx, pady=pady, cursor="hand2",
                         font=yazi_tipi(10, "bold"), highlightthickness=1, highlightbackground=border, **kw)
        self._arka_plan, self._yazi_rengi, self._uzerine_gelince, self._komut, self._etkin = bg, fg, hover, command, True
        self.bind("<Enter>", lambda _e: self._etkin and self.config(bg=self._uzerine_gelince))
        self.bind("<Leave>", lambda _e: self.config(bg=self._arka_plan))
        self.bind("<Button-1>", lambda _e: self._etkin and self._komut and self._komut())

    def etkin_ayarla(self, etkin):
        self._etkin = etkin
        if etkin:
            self.config(fg=self._yazi_rengi, bg=self._arka_plan, cursor="hand2")
        else:
            self.config(fg=RENKLER["faint"], bg=RENKLER["bg"], cursor="arrow")


def giris_olustur(master, textvariable=None, width=20, **kw):
    return tk.Entry(master, textvariable=textvariable, width=width, relief="flat", bg="white", fg=RENKLER["text"],
                    insertbackground=RENKLER["text"], font=yazi_tipi(10), highlightthickness=1,
                    highlightbackground=RENKLER["border"], highlightcolor=RENKLER["primary"], **kw)


class AramaKutusu(tk.Frame):
    """Sol ikonlu ve placeholder destekli modern arama kutusu."""

    def __init__(self, master, textvariable, ipucu="Açıklama veya kişi ara...", width=28):
        super().__init__(master, bg="white", highlightthickness=1, highlightbackground=RENKLER["border"])
        self.var = textvariable
        self.ipucu = ipucu
        self._ipucu_gorunuyor = False

        tk.Label(self, text="🔍", bg="white", fg=RENKLER["faint"], font=yazi_tipi(9)).pack(side="left", padx=(10, 4))
        self.entry = tk.Entry(self, width=width, relief="flat", bg="white", fg=RENKLER["text"],
                              insertbackground=RENKLER["text"], font=yazi_tipi(10))
        self.entry.pack(side="left", fill="both", expand=True, ipady=5, padx=(0, 8))

        self.entry.bind("<FocusIn>", self._odaga_girince)
        self.entry.bind("<FocusOut>", self._odaktan_cikinca)
        self.entry.bind("<KeyRelease>", self._degiskeni_esle)
        self._ipucu_goster()

    def _ipucu_goster(self):
        if not self.var.get():
            self._ipucu_gorunuyor = True
            self.entry.delete(0, "end")
            self.entry.insert(0, self.ipucu)
            self.entry.config(fg=RENKLER["faint"])

    def _odaga_girince(self, _e=None):
        self.config(highlightbackground=RENKLER["primary"])
        if self._ipucu_gorunuyor:
            self._ipucu_gorunuyor = False
            self.entry.delete(0, "end")
            self.entry.config(fg=RENKLER["text"])

    def _odaktan_cikinca(self, _e=None):
        self.config(highlightbackground=RENKLER["border"])
        if not self.entry.get().strip():
            self._ipucu_goster()

    def _degiskeni_esle(self, _e=None):
        if not self._ipucu_gorunuyor:
            self.var.set(self.entry.get())

    def temizle(self):
        self.var.set("")
        self.entry.delete(0, "end")
        if self.focus_get() != self.entry:
            self._ipucu_goster()

    def focus_set(self):
        self.entry.focus_set()


class AltCizgiliSekmeler(tk.Frame):
    """ttk.Notebook yerine modern alt çizgili sekme yöneticisi."""

    def __init__(self, master):
        super().__init__(master, bg=RENKLER["surface"], highlightthickness=1, highlightbackground=RENKLER["border"])
        self.bar = tk.Frame(self, bg=RENKLER["surface"])
        self.bar.pack(fill="x", padx=16, pady=(6, 0))
        tk.Frame(self, bg=RENKLER["border"], height=1).pack(fill="x")

        self.body = tk.Frame(self, bg=RENKLER["surface"])
        self.body.pack(fill="both", expand=True)

        self._sekmeler = {}
        self._gecerli = None

    def add(self, key, text):
        btn_wrap = tk.Frame(self.bar, bg=RENKLER["surface"], cursor="hand2")
        btn_wrap.pack(side="left", padx=(0, 20))

        lbl = tk.Label(btn_wrap, text=text, bg=RENKLER["surface"], fg=RENKLER["muted"], font=yazi_tipi(10, "bold"), pady=10)
        lbl.pack()
        line = tk.Frame(btn_wrap, bg=RENKLER["surface"], height=3)
        line.pack(fill="x")

        content = tk.Frame(self.body, bg=RENKLER["surface"], padx=16, pady=14)
        self._sekmeler[key] = (lbl, line, content)

        for w in (btn_wrap, lbl, line):
            w.bind("<Button-1>", lambda _e, k=key: self.select(k))
            w.bind("<Enter>", lambda _e, k=key: self._uzerine_gelince(k, True))
            w.bind("<Leave>", lambda _e, k=key: self._uzerine_gelince(k, False))

        if self._gecerli is None:
            self.select(key)
        return content

    def _uzerine_gelince(self, key, entering):
        if key == self._gecerli:
            return
        lbl, _, _ = self._sekmeler[key]
        lbl.config(fg=RENKLER["text"] if entering else RENKLER["muted"])

    def select(self, key):
        if self._gecerli and self._gecerli in self._sekmeler:
            old_lbl, old_line, old_frame = self._sekmeler[self._gecerli]
            old_lbl.config(fg=RENKLER["muted"])
            old_line.config(bg=RENKLER["surface"])
            old_frame.pack_forget()

        self._gecerli = key
        lbl, line, frame = self._sekmeler[key]
        lbl.config(fg=RENKLER["primary_dark"])
        line.config(bg=RENKLER["primary"])
        frame.pack(fill="both", expand=True)


def etiket(master, text, muted=False, bold=False, size=10, bg=None, **kw):
    return tk.Label(master, text=text, bg=bg or master.cget("bg"), fg=RENKLER["muted"] if muted else RENKLER["text"],
                    font=yazi_tipi(size, "bold" if bold else "normal"), **kw)


class Kart(tk.Frame):
    """Üst özet kartı: küçük başlık + büyük değer."""

    def __init__(self, master, baslik, value="—", color=None, sub=""):
        super().__init__(master, bg=RENKLER["surface"], highlightthickness=1, highlightbackground=RENKLER["border"],
                         padx=18, pady=14)
        tk.Label(self, text=baslik.upper(), bg=RENKLER["surface"], fg=RENKLER["muted"], font=yazi_tipi(8, "bold")).pack(anchor="w")
        self.value = tk.Label(self, text=value, bg=RENKLER["surface"], fg=color or RENKLER["text"], font=yazi_tipi(18, "bold"))
        self.value.pack(anchor="w", pady=(4, 2))
        self.sub = tk.Label(self, text=sub, bg=RENKLER["surface"], fg=RENKLER["muted"], font=yazi_tipi(9))
        self.sub.pack(anchor="w")

    def set(self, value, color=None, sub=""):
        self.value.config(text=value, fg=color or RENKLER["text"])
        self.sub.config(text=sub)


class VeriTablosu(tk.Frame):
    """Kaydırma çubuklu, başlığa tıklayınca sıralanan, ferah satırlı Treeview."""

    def __init__(self, master, columns, height=10, **kw):
        super().__init__(master, bg=RENKLER["surface"], highlightthickness=1, highlightbackground=RENKLER["border"])
        self.columns = columns
        self.tree = ttk.Treeview(self, columns=[c[0] for c in columns], show="headings", height=height,
                                 selectmode=kw.get("selectmode", "browse"))
        sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._anahtarlar, self._siralama_sutunu, self._siralama_ters = {}, None, False
        for cid, text, width, anchor, *kalan in columns:
            self.tree.heading(cid, text=text, anchor=anchor, command=lambda c=cid: self._sirala(c))
            self.tree.column(cid, width=width, anchor=anchor, stretch=bool(kalan[0]) if kalan else False, minwidth=50)
        self.tree.tag_configure("odd", background=RENKLER["stripe"])
        self.tree.tag_configure("pos", foreground=RENKLER["pos"])
        self.tree.tag_configure("neg", foreground=RENKLER["neg"])
        self.tree.tag_configure("muted", foreground=RENKLER["muted"])
        self.empty = tk.Label(self, text="", bg=RENKLER["surface"], fg=RENKLER["faint"], font=yazi_tipi(10))

    def satirlari_ayarla(self, satirlar, bos_metin="Kayıt yok."):
        sel = self.secili()
        self.tree.delete(*self.tree.get_children())
        self._anahtarlar = {}
        for i, r in enumerate(satirlar):
            tags = tuple(r.get("tags", ())) + (("odd",) if i % 2 else ())
            self.tree.insert("", "end", iid=str(r["iid"]), values=r["values"], tags=tags)
            self._anahtarlar[str(r["iid"])] = r.get("keys", {})
        if sel and self.tree.exists(sel):
            self.tree.selection_set(sel)
        if satirlar:
            self.empty.place_forget()
        else:
            self.empty.config(text=bos_metin)
            self.empty.place(relx=0.5, rely=0.45, anchor="center")
        if self._siralama_sutunu:
            self._siralamayi_uygula()

    def _sirala(self, col):
        self._siralama_ters = (not self._siralama_ters) if self._siralama_sutunu == col else False
        self._siralama_sutunu = col
        self._siralamayi_uygula()

    def _siralamayi_uygula(self):
        col = self._siralama_sutunu
        def key(iid):
            k = self._anahtarlar.get(iid, {}).get(col)
            return k if k is not None else str(self.tree.set(iid, col)).casefold()
        items = sorted(self.tree.get_children(), key=key, reverse=self._siralama_ters)
        for i, iid in enumerate(items):
            self.tree.move(iid, "", i)
            tags = [t for t in self.tree.item(iid, "tags") if t != "odd"]
            if i % 2:
                tags.append("odd")
            self.tree.item(iid, tags=tags)
        for cid, text, *_ in self.columns:
            arrow = (" ▼" if self._siralama_ters else " ▲") if cid == col else ""
            self.tree.heading(cid, text=text + arrow)

    def secili(self):
        s = self.tree.selection()
        return s[0] if s else None

    def secim_bagla(self, fn):
        self.tree.bind("<<TreeviewSelect>>", lambda _e: fn())

    def acma_bagla(self, fn):
        self.tree.bind("<Double-1>", lambda e: fn() if self.tree.identify_row(e.y) else None)
        self.tree.bind("<Return>", lambda _e: fn())


class CubukGrafik(tk.Canvas):
    """Yatay çubuk grafiği; negatif değerler için iki yönlü (diverging) çalışır."""

    def __init__(self, master, height=220, **kw):
        super().__init__(master, height=height, bg=RENKLER["surface"], highlightthickness=1,
                         highlightbackground=RENKLER["border"], **kw)
        self._veri = None
        self.bind("<Configure>", lambda _e: self._yeniden_ciz())

    def ciz(self, items, bicimleyici, iki_yonlu=False, bos="Veri yok."):
        self._veri = (items, bicimleyici, iki_yonlu, bos)
        self._yeniden_ciz()

    def _yeniden_ciz(self):
        if not self._veri:
            return
        items, fmt, iki_yonlu, bos = self._veri
        self.delete("all")
        w = max(self.winfo_width(), 300)
        if not items:
            self.create_text(w / 2, 60, text=bos, fill=RENKLER["faint"], font=yazi_tipi(10))
            return
        row_h, top, label_w, right_pad = 32, 14, 130, 110
        self.config(height=max(120, top * 2 + row_h * len(items)))
        vmax = max(abs(v) for _, v in items) or 1
        if iki_yonlu:
            span = max((w - label_w - 2 * 100) / 2, 40)
            zero = label_w + 100 + span
            self.create_line(zero, top - 6, zero, top + row_h * len(items), fill=RENKLER["border"])
        else:
            zero, span = label_w, w - label_w - right_pad
        for i, (ad, deger) in enumerate(items):
            y = top + i * row_h
            self.create_text(label_w - 10, y + row_h / 2 - 2, text=ad[:18], anchor="e", fill=RENKLER["text"], font=yazi_tipi(9))
            length = abs(deger) / vmax * span
            color = (RENKLER["pos"] if deger >= 0 else RENKLER["neg"]) if iki_yonlu else GRAFIK_RENKLERI[i % len(GRAFIK_RENKLERI)]
            x0, x1 = (zero, zero + length) if deger >= 0 else (zero - length, zero)
            if length > 0:
                self.create_rectangle(x0, y + 5, x1, y + row_h - 9, fill=color, outline="")
            metin_x = x1 + 6 if deger >= 0 else x0 - 6
            self.create_text(metin_x, y + row_h / 2 - 2, text=fmt(deger), anchor="w" if deger >= 0 else "e",
                             fill=RENKLER["muted"], font=yazi_tipi(9))