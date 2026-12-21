import re
from abc import ABC, abstractmethod
from datetime import datetime, date

from modeller.para import PARA_BIRIMLERI
from modeller.paylasim import PAYLASTIRMA_TURLERI

EPOSTA_DESENI = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

KATEGORILER = [
    "Genel", "Market", "Yeme-İçme", "Kira", "Faturalar", "Ulaşım",
    "Eğlence", "Seyahat", "Konaklama", "Sağlık", "Alışveriş", "Diğer",
]
GRUP_TURLERI = ["Ev", "Seyahat", "Çift", "Etkinlik", "Diğer"]
TEKRAR_SEKILLERI = {"": "Tekrarlanmaz", "weekly": "Haftalık", "monthly": "Aylık", "yearly": "Yıllık"}


def _simdi():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class TemelVarlik(ABC):
    """Tüm alan varlıkları için ortak temel sınıf (Kalıtım ve Kapsülleme)."""

    def __init__(self, kimlik=None, olusturma_zamani=None):
        self._id = None
        self.id = kimlik
        self._olusturma_zamani = olusturma_zamani or _simdi()

    @property
    def id(self):
        return self._id

    @id.setter
    def id(self, value):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value <= 0):
            raise ValueError("Kimlik değeri pozitif tam sayı olmalıdır.")
        self._id = value

    @property
    def olusturma_zamani(self):
        return self._olusturma_zamani

    @abstractmethod
    def dogrula(self):
        """Alt sınıflar kendi doğrulama kurallarını uygular (True/False)."""

    def __repr__(self):
        return f"<{type(self).__name__} id={self._id}>"


class Kullanici(TemelVarlik):
    """Grup üyesi / kullanıcı modeli. E-posta isteğe bağlıdır (Splitwise'daki gibi)."""

    def __init__(self, ad, eposta="", kimlik=None, olusturma_zamani=None):
        super().__init__(kimlik=kimlik, olusturma_zamani=olusturma_zamani)
        self._ad = ""
        self._eposta = ""
        self.ad = ad
        self.eposta = eposta

    @property
    def ad(self):
        return self._ad

    @ad.setter
    def ad(self, value):
        value = " ".join((value or "").split())
        if not value:
            raise ValueError("Kullanıcı adı boş bırakılamaz.")
        if len(value) > 60:
            raise ValueError("Kullanıcı adı en fazla 60 karakter olabilir.")
        self._ad = value

    @property
    def eposta(self):
        return self._eposta

    @eposta.setter
    def eposta(self, value):
        temiz = (value or "").strip().lower()
        if temiz and not EPOSTA_DESENI.match(temiz):
            raise ValueError("Geçerli bir e-posta adresi giriniz (ya da boş bırakınız).")
        self._eposta = temiz

    def dogrula(self):
        return bool(self._ad) and (not self._eposta or bool(EPOSTA_DESENI.match(self._eposta)))


class HarcamaGrubu(TemelVarlik):
    """Ortak harcama grubu modeli."""

    def __init__(self, baslik, uyeler=None, grup_turu="Diğer", para_birimi="TRY",
                 borclari_sadelestir=True, kimlik=None, olusturma_zamani=None):
        super().__init__(kimlik=kimlik, olusturma_zamani=olusturma_zamani)
        self._baslik = ""
        self._uyeler = []
        self._grup_turu = "Diğer"
        self._para_birimi = "TRY"
        self.baslik = baslik
        self.grup_turu = grup_turu
        self.para_birimi = para_birimi
        self.borclari_sadelestir = bool(borclari_sadelestir)
        for m in uyeler or []:
            self.uye_ekle(m)

    @property
    def baslik(self):
        return self._baslik

    @baslik.setter
    def baslik(self, value):
        value = " ".join((value or "").split())
        if not value:
            raise ValueError("Grup adı boş bırakılamaz.")
        if len(value) > 80:
            raise ValueError("Grup adı en fazla 80 karakter olabilir.")
        self._baslik = value

    @property
    def grup_turu(self):
        return self._grup_turu

    @grup_turu.setter
    def grup_turu(self, value):
        if value not in GRUP_TURLERI:
            raise ValueError("Geçersiz grup türü.")
        self._grup_turu = value

    @property
    def para_birimi(self):
        return self._para_birimi

    @para_birimi.setter
    def para_birimi(self, value):
        if value not in PARA_BIRIMLERI:
            raise ValueError("Desteklenmeyen para birimi.")
        self._para_birimi = value

    @property
    def uyeler(self):
        return list(self._uyeler)

    def uye_ekle(self, kullanici):
        if not isinstance(kullanici, Kullanici):
            raise TypeError("Grup üyesi User nesnesi olmalıdır.")
        if any(self._ayni_kullanici_mi(u, kullanici) for u in self._uyeler):
            return False
        self._uyeler.append(kullanici)
        return True

    @staticmethod
    def _ayni_kullanici_mi(a, b):
        if a.id is not None and b.id is not None:
            return a.id == b.id
        return bool(a.eposta and a.eposta == b.eposta) or a is b

    def dogrula(self):
        return bool(self._baslik)


class HarcamaKaydi(TemelVarlik):
    """Harcama kaydı: tutar, çoklu ödeyen ve kişi bazlı paylar.

    amount_cents  : harcamanın girildiği para birimindeki tutar (kuruş)
    rate          : harcama para birimi -> grup para birimi kuru
    payments/shares: {user_id: grup para biriminde kuruş}; ikisinin toplamı da total_cents olmalı.
    """

    def __init__(self, grup_id, aciklama, tutar_kurus, odeyen_tutarlari=None, paylar=None,
                 paylasim_turu="equal", kategori="Genel", para_birimi="TRY", kur=1.0,
                 not_metni="", harcama_tarihi=None, tekrar="", kimlik=None, olusturma_zamani=None):
        super().__init__(kimlik=kimlik, olusturma_zamani=olusturma_zamani)
        self._aciklama = ""
        self._tutar_kurus = 0
        self.grup_id = grup_id
        self.aciklama = aciklama
        self.tutar_kurus = tutar_kurus
        self.para_birimi = para_birimi
        self.kur = kur
        self.odeyen_tutarlari = dict(odeyen_tutarlari or {})
        self.paylar = dict(paylar or {})
        self.paylasim_turu = paylasim_turu
        self.kategori = kategori
        self.not_metni = (not_metni or "").strip()
        self.harcama_tarihi = harcama_tarihi or date.today().isoformat()
        self.tekrar = tekrar or ""

    @property
    def aciklama(self):
        return self._aciklama

    @aciklama.setter
    def aciklama(self, value):
        value = " ".join((value or "").split())
        if not value:
            raise ValueError("Harcama açıklaması boş bırakılamaz.")
        if len(value) > 120:
            raise ValueError("Açıklama en fazla 120 karakter olabilir.")
        self._aciklama = value

    @property
    def tutar_kurus(self):
        return self._tutar_kurus

    @tutar_kurus.setter
    def tutar_kurus(self, value):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Tutar kuruş cinsinden tam sayı olmalıdır.")
        if value <= 0:
            raise ValueError("Harcama tutarı sıfırdan büyük olmalıdır.")
        if value > 10**11:
            raise ValueError("Harcama tutarı çok büyük.")
        self._tutar_kurus = value

    @property
    def toplam_kurus(self):
        """Grup para biriminde toplam."""
        return int(round(self._tutar_kurus * float(self.kur)))

    def denetle(self):
        """Tüm iş kurallarını denetler; ihlalde ValueError fırlatır."""
        if self.para_birimi not in PARA_BIRIMLERI:
            raise ValueError("Desteklenmeyen para birimi.")
        if not (float(self.kur) > 0) or float(self.kur) == float("inf"):
            raise ValueError("Kur sıfırdan büyük bir sayı olmalıdır.")
        if self.paylasim_turu not in PAYLASTIRMA_TURLERI:
            raise ValueError("Geçersiz paylaştırma türü.")
        if self.kategori not in KATEGORILER:
            raise ValueError("Geçersiz kategori.")
        if self.tekrar not in TEKRAR_SEKILLERI:
            raise ValueError("Geçersiz tekrar seçeneği.")
        try:
            date.fromisoformat(self.harcama_tarihi)
        except (TypeError, ValueError):
            raise ValueError("Tarih YYYY-AA-GG biçiminde olmalıdır.")
        if not self.odeyen_tutarlari or sum(self.odeyen_tutarlari.values()) != self.toplam_kurus:
            raise ValueError("Ödeyenlerin toplamı harcama tutarına eşit olmalıdır.")
        if not self.paylar or sum(self.paylar.values()) != self.toplam_kurus:
            raise ValueError("Payların toplamı harcama tutarına eşit olmalıdır.")
        if any(v < 0 for v in self.odeyen_tutarlari.values()) or any(v < 0 for v in self.paylar.values()):
            raise ValueError("Ödeme ve pay tutarları negatif olamaz.")
        return True

    def dogrula(self):
        try:
            return self.denetle()
        except ValueError:
            return False


class OdemeKaydi(TemelVarlik):
    """Üyeler arası ödeme (borç kapatma) kaydı."""

    def __init__(self, grup_id, gonderen_kullanici_id, alan_kullanici_id, tutar_kurus, not_metni="",
                 odeme_tarihi=None, kimlik=None, olusturma_zamani=None):
        super().__init__(kimlik=kimlik, olusturma_zamani=olusturma_zamani)
        self.grup_id = grup_id
        self.gonderen_kullanici_id = gonderen_kullanici_id
        self.alan_kullanici_id = alan_kullanici_id
        self.tutar_kurus = tutar_kurus
        self.not_metni = (not_metni or "").strip()
        self.odeme_tarihi = odeme_tarihi or date.today().isoformat()

    def denetle(self):
        if self.gonderen_kullanici_id == self.alan_kullanici_id:
            raise ValueError("Gönderen ve alan üye aynı kişi olamaz.")
        if isinstance(self.tutar_kurus, bool) or not isinstance(self.tutar_kurus, int) or self.tutar_kurus <= 0:
            raise ValueError("Ödeme tutarı sıfırdan büyük olmalıdır.")
        try:
            date.fromisoformat(self.odeme_tarihi)
        except (TypeError, ValueError):
            raise ValueError("Tarih YYYY-AA-GG biçiminde olmalıdır.")
        return True

    def dogrula(self):
        try:
            return self.denetle()
        except ValueError:
            return False
