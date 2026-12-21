"""Para birimi yardımcıları.

Tüm tutarlar veri tabanında ve iş mantığında *kuruş* (tam sayı) olarak tutulur.
Böylece 0.1 + 0.2 gibi kayan nokta hataları ve bakiyelerde 1 kuruşluk sapmalar oluşmaz.
"""
import math
import re

PARA_BIRIMLERI = {
    "TRY": "₺", "USD": "$", "EUR": "€", "GBP": "£", "CHF": "CHF", "JPY": "¥",
}


def tutar_ayristir(text):
    """Kullanıcı girdisini (1.234,56 / 1234.56 / 1234,5 / 12) kuruşa çevirir.

    Geçersiz, sonsuz, NaN veya negatif değerlerde ValueError fırlatır.
    """
    if isinstance(text, (int, float)):
        deger = float(text)
        if math.isnan(deger) or math.isinf(deger):
            raise ValueError("Tutar geçerli bir sayı olmalıdır.")
        return int(round(deger * 100))
    s = (text or "").strip().replace(" ", "").replace("₺", "").replace("TL", "").replace("tl", "")
    if not s:
        raise ValueError("Tutar boş bırakılamaz.")
    sign = 1
    if s.startswith("-"):
        sign, s = -1, s[1:]
    if not re.fullmatch(r"[0-9.,]+", s):
        raise ValueError("Tutar sayısal bir değer olmalıdır.")
    if "," in s and "." in s:
        # Son görülen ayraç ondalıktır.
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        if s.count(",") > 1:
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    elif "." in s:
        if s.count(".") > 1 or re.fullmatch(r"[1-9][0-9]{0,2}\.[0-9]{3}", s):
            s = s.replace(".", "")   # 1.250 -> 1250 (Türkçe binlik ayracı)
    try:
        value = float(s) * sign
    except ValueError:
        raise ValueError("Tutar sayısal bir değer olmalıdır.")
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Tutar geçerli bir sayı olmalıdır.")
    return int(round(value * 100))


def para_bicimle(kurus, para_birimi="TRY", isaretli_goster=False):
    """1234567 -> '12.345,67 ₺' (Türkçe biçim)."""
    kurus = int(kurus)
    negatif = kurus < 0
    whole, frac = divmod(abs(kurus), 100)
    txt = f"{whole:,}".replace(",", ".") + f",{frac:02d}"
    sym = PARA_BIRIMLERI.get(para_birimi, para_birimi)
    out = f"{txt} {sym}" if sym == "₺" or len(sym) > 1 else f"{sym}{txt}"
    if negatif:
        return "-" + out
    return ("+" + out) if isaretli_goster and kurus > 0 else out


def kurus_girdi_metni(kurus):
    """Giriş kutuları için sade biçim: 123456 -> '1234,56'."""
    whole, frac = divmod(abs(int(kurus)), 100)
    return f"{'-' if kurus < 0 else ''}{whole},{frac:02d}"
