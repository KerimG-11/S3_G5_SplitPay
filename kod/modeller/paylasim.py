"""Paylaştırma (split) algoritmaları — hepsi kuruş (int) üzerinde çalışır.

Splitwise'daki beş bölüşüm yöntemi desteklenir:
equal (eşit), exact (tam tutar), percent (yüzde), shares (pay/oran), adjustment (eşit + ayarlama).
"""

PAYLASTIRMA_TURLERI = {
    "equal": "Eşit",
    "exact": "Tam tutarlar",
    "percent": "Yüzdeler",
    "shares": "Paylar",
    "adjustment": "Eşit + ayarlama",
}


def dagit(toplam_kurus, agirliklar):
    """total_cents'i ağırlıklara göre kuruş hassasiyetinde dağıtır (en büyük kalan yöntemi).

    Toplam her zaman tam olarak total_cents olur. weights: {uid: ağırlık(>=0)}.
    """
    if not agirliklar:
        raise ValueError("Paylaştırma için en az bir kişi seçilmelidir.")
    if any(w < 0 for w in agirliklar.values()):
        raise ValueError("Ağırlıklar negatif olamaz.")
    agirlik_toplami = sum(agirliklar.values())
    if agirlik_toplami <= 0:
        raise ValueError("Toplam pay sıfırdan büyük olmalıdır.")
    sonuc, kalanlar = {}, []
    for kisi_id, w in agirliklar.items():
        raw = toplam_kurus * w / agirlik_toplami
        base = int(raw // 1)
        sonuc[kisi_id] = base
        kalanlar.append((raw - base, kisi_id))
    left = toplam_kurus - sum(sonuc.values())
    # Kalan kuruşlar en büyük kesirli kısımdan başlayarak dağıtılır (deterministik).
    for _, kisi_id in sorted(kalanlar, key=lambda x: (-x[0], list(agirliklar).index(x[1])))[:left]:
        sonuc[kisi_id] += 1
    return sonuc


def esit_bol(toplam_kurus, uye_idleri):
    return dagit(toplam_kurus, {kisi_id: 1 for kisi_id in uye_idleri})


def tam_tutar_bol(toplam_kurus, tutarlar):
    """amounts: {uid: cents}. Toplam, harcama tutarına eşit olmalıdır."""
    tutarlar = {u: int(a) for u, a in tutarlar.items() if int(a) != 0}
    if not tutarlar:
        raise ValueError("En az bir kişiye tutar girilmelidir.")
    if any(a < 0 for a in tutarlar.values()):
        raise ValueError("Tutarlar negatif olamaz.")
    fark = toplam_kurus - sum(tutarlar.values())
    if fark != 0:
        raise ValueError(f"Tutarların toplamı harcama tutarına eşit olmalıdır (fark: {fark / 100:.2f}).")
    return tutarlar


def yuzde_bol(toplam_kurus, yuzdeler):
    """percents: {uid: yüzde (float)}. Toplam %100 olmalıdır."""
    yuzdeler = {u: float(p) for u, p in yuzdeler.items() if float(p) != 0}
    if not yuzdeler:
        raise ValueError("En az bir kişiye yüzde girilmelidir.")
    if any(p < 0 for p in yuzdeler.values()):
        raise ValueError("Yüzdeler negatif olamaz.")
    if abs(sum(yuzdeler.values()) - 100.0) > 0.005:
        raise ValueError(f"Yüzdelerin toplamı 100 olmalıdır (şu an: {sum(yuzdeler.values()):.2f}).")
    return dagit(toplam_kurus, yuzdeler)


def pay_bol(toplam_kurus, paylar):
    """shares: {uid: pay} — örn. {A: 2, B: 1} -> 2/3 ve 1/3."""
    paylar = {u: float(s) for u, s in paylar.items() if float(s) != 0}
    if not paylar:
        raise ValueError("En az bir kişiye pay girilmelidir.")
    return dagit(toplam_kurus, paylar)


def ayarlamali_bol(toplam_kurus, uye_idleri, ayarlamalar):
    """Önce herkesin eklemesi çıkarılır, kalan eşit bölünür, ayarlamalar geri eklenir.

    adjustments: {uid: cents} (örn. +5000 = o kişi 50 TL fazla öder).
    """
    if not uye_idleri:
        raise ValueError("Paylaştırma için en az bir kişi seçilmelidir.")
    ayar = {u: int(ayarlamalar.get(u, 0)) for u in uye_idleri}
    kalan = toplam_kurus - sum(ayar.values())
    if kalan < 0:
        raise ValueError("Ayarlamaların toplamı harcama tutarını aşamaz.")
    base = esit_bol(kalan, uye_idleri)
    return {u: base[u] + ayar[u] for u in uye_idleri if base[u] + ayar[u] != 0}


def paylari_hesapla(paylasim_turu, toplam_kurus, uye_idleri, values=None):
    """Tek giriş noktası. values: yönteme göre {uid: değer}."""
    values = values or {}
    if paylasim_turu == "equal":
        return esit_bol(toplam_kurus, uye_idleri)
    if paylasim_turu == "exact":
        return tam_tutar_bol(toplam_kurus, values)
    if paylasim_turu == "percent":
        return yuzde_bol(toplam_kurus, values)
    if paylasim_turu == "shares":
        return pay_bol(toplam_kurus, values)
    if paylasim_turu == "adjustment":
        return ayarlamali_bol(toplam_kurus, uye_idleri, values)
    raise ValueError(f"Bilinmeyen paylaştırma türü: {paylasim_turu}")
