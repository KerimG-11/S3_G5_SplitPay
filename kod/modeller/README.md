# SplitPay — Ortak Harcama Paylaşımı ve Borç Yönetimi Uygulaması

## 1. Grup Üyeleri ve Görev Dağılımı
| Ad Soyad         | GitHub Kullanıcı Adı | Sorumluluk Alanı |
|:-----------------|:---------------------| :--- |
| Naz Yurttaş      | `nazyurttass`        | `TemelVarlik`, `Kullanici`, `HarcamaGrubu` sınıfları ve grup/üye akışı |
| Kerim Göktaşoğlu | `kerimG-11`          | `HarcamaKaydi`, `OdemeKaydi`, `BorcHesaplamaMotoru` ve borç sadeleştirme mantığı |
| Esra Kamalak     | `lilblackmarry`      | `VeritabaniYoneticisi` (SQLite şema & CRUD) ve `SplitPayUygulamasi` (Tkinter GUI) |

## 2. Projenin Amacı
SplitPay; ev arkadaşları, seyahat grupları ve ortak ekiplerin ortak harcamalarını kaydetmelerini, giderleri üyeler arasında esnek biçimlerde paylaştırmalarını, net borç-alacak durumlarını hesaplamalarını ve ödeme geçmişlerini takip etmelerini sağlayan katmanlı masaüstü uygulamasıdır (Splitwise'ın çevrimdışı, gizlilik odaklı karşılığı).

## 3. Kurulum ve Çalıştırma
1. `pip install -r kod/requirements.txt` (ek paket gerekmez; yalnızca standart kütüphane: `tkinter`, `sqlite3`, `csv`).
   Linux'ta tkinter yoksa: `sudo apt install python3-tk`.
2. `python kod/main.py` — ilk açılışta `kod/splitpay.db` ve örnek veriler oluşturulur. Başka dosya için `SPLITPAY_DB=/yol/db.db` ortam değişkeni kullanılabilir.
3. Testler: `cd kod && python -m unittest test_splitpay -v` (39 test; GUI gerektirmez).
4. Eski sürümün `splitpay.db` dosyası varsa ilk açılışta otomatik olarak yeni şemaya taşınır (veri kaybı olmaz).

## 4. Özellikler
**Harcama:** 5 bölüşüm türü (eşit, tam tutar, yüzde, pay/oran, eşit+ayarlama) • çoklu ödeyen • kategori • tarih • not • çoklu para birimi + kur • tekrarlayan harcama (haftalık/aylık/yıllık, açılışta otomatik eklenir) • canlı pay önizlemesi • çoğaltma • yorumlar.
**Borç yönetimi:** kuruş hassasiyetli bakiye • borç sadeleştirme açık/kapalı (Splitwise "Simplify debts") • önerilen ödemeler • ödeme kaydı/silme • gruptan çıkarma kuralı (bakiye 0 olmalı).
**Arayüz:** Genel Bakış panosu (tüm gruplardaki alacak/borç, kişi bazında net durum) • arama/kategori/kişi/ay filtreleri • sıralanabilir tablolar • bakiye ve kategori/aylık grafikleri • etkinlik akışı • "Silinenler" (geri al / kalıcı sil) ve anlık "Geri al" bildirimi • sağ tık menüsü ve kısayollar (Ctrl+N, Ctrl+F, Del, F5) • CSV dışa aktarma (Excel uyumlu).

### Splitwise karşılaştırması
| Splitwise özelliği | SplitPay |
| :--- | :---: |
| Gruplar (tür, para birimi) | ✔ |
| Eşit / tam tutar / yüzde / pay / ayarlama bölüşümü | ✔ |
| Birden fazla ödeyen | ✔ |
| Borç sadeleştirme (aç/kapa) | ✔ |
| Ödeme kaydı (settle up) | ✔ |
| Kategoriler, not, tarih | ✔ |
| Çoklu para birimi | ✔ (elle kur) |
| Tekrarlayan harcamalar | ✔ |
| Harcama yorumları | ✔ |
| Etkinlik akışı | ✔ |
| Silinen harcamayı geri alma | ✔ |
| Genel bakış (toplam alacak/borç, arkadaş bakiyeleri) | ✔ |
| Arama ve filtreleme | ✔ |
| Grafikler / raporlar | ✔ |
| CSV dışa aktarma | ✔ |
| Bulut senkronizasyonu, mobil uygulama, hesap/e-posta daveti, bildirimler, fiş fotoğrafı/OCR, canlı kur, ödeme entegrasyonları | ✘ (yerel masaüstü uygulaması kapsamı dışında) |

## 5. Düzeltilen Hatalar (eski sürüme göre)
- Gruba sonradan üye eklemek/çıkarmak **geçmiş borçları değiştiriyordu**; artık paylar harcama anında kaydedilir (`expense_shares`).
- Tutarlar `float` idi (kuruş sapmaları); artık tam sayı kuruş. `nan`/`inf` ve `1.250,50` gibi girdiler doğru işlenir.
- `HarcamaGrubu.uye_ekle` mantık hatası (aynı kişi tekrar eklenebiliyordu) ve `split_type` kaydedilip hiç kullanılmıyordu.
- `harcama_guncelle` sahte `HarcamaKaydi(group_id=1, payer_id=1)` kullanıyordu; ödeyen/paylar güncellenemiyordu.
- Yeni grup oluştururken **tüm kullanıcılar** otomatik ekleniyordu; artık üyeler seçilir.
- Ödeme kaydında üyelik kontrolü yoktu; silme onayı yoktu; e-posta çakışması ham SQLite hatası veriyordu.
- Her sorguda veri tabanı bağlantısı kapanmadan sızıyordu; artık işlem + kapatma garantili.
- Hiç üye seçilmeyen harcama sessizce herkese bölünüyordu; artık hata veriyor.
- Tekrarlayan aylık harcama 31'inde başlıyorsa şubattan sonra 28'e kayıyordu; asıl gün korunuyor.
- Arayüz, ödemeyi kalıcı silmek için doğrudan SQL çalıştırıyordu; artık servis katmanından geçiyor (etkinlik kaydıyla).
- Olmayan gruba üye eklenmeye çalışılınca ham veri tabanı hatası çıkıyordu.
- Kod Türkçeleştirildi: klasör/dosya, fonksiyon, sınıf ve değişken adları. SQLite tablo/sütun adları (ve sözlük anahtarları `amount_cents`, `group_id` vb.) mevcut `splitpay.db` bozulmasın diye İngilizce bırakıldı.
- Testler 2 taneydi; şimdi 39 (bölüşüm algoritmaları, doğrulama, göç, tekrarlayan harcama, rapor, CSV vb.).

## 6. Kullanılan Teknolojiler ve GitHub Deposu
- **GUI:** `tkinter` / `ttk` (özel bileşenler: `arayuz/bilesenler.py`, `arayuz/pencereler.py`, `arayuz/tema.py`)
- **Veri Tabanı:** `SQLite` (şema sürüm 2, `veritabani.sql`)
- **Katmanlar:** `modeller/` (varliklar, para, paylasim, borc_hesaplama) → `servisler/` (iş kuralları, CSV) → `veritabani/` → `arayuz/`
- **GitHub:** `https://github.com/KerimG-11/S3_G5_SplitPay`

## 7. Yapay Zekâ Kullanım Beyanı
Dersin öğretim elemanı yapay zekâ kullanımını serbest bırakmıştır. Kullanımın kapsamı:
- **Arayüz (`kod/arayuz/*`):** Yerleşim, tema, bileşenler ve yeniden tasarım yapay zekâ desteğiyle hazırlanmıştır.
- **İş mantığı (`kod/modeller/`, `kod/servisler/`):** İlk sürüm (v1) ekip tarafından yazılmıştır. Sürüm 2 geliştirmeleri (hata düzeltmeleri, bölüşüm algoritmaları, Türkçe adlandırma, testler) yapay zekâ desteğiyle yapılmıştır.
- **Veri tabanı (`kod/veritabani/`, `veritabani.sql`):** Şema sürüm 2, göç mantığı ve SQL düzenlemeleri yapay zekâ desteğiyle yapılmıştır.
- **Dokümantasyon (`README.md`, sınıf diyagramı, rapor, sunum):** Taslak ve güncellemeler yapay zekâ desteğiyle hazırlanmıştır.
- Kullanılan araç: Claude (Anthropic).
