import sqlite3
from contextlib import contextmanager
from datetime import datetime

from veritabani.sema import SEMA_SQL, SEMA_SURUMU


def _simdi():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class VeritabaniYoneticisi:
    """Tüm SQLite veri tabanı işlemlerini yöneten tek sorumlu erişim sınıfı."""

    def __init__(self, vt_yolu="splitpay.db"):
        self.vt_yolu = vt_yolu
        self.sema_olustur()

    # ------------------------------------------------------------------ altyapı
    @contextmanager
    def _baglan(self):
        """İşlem (transaction) + bağlantı kapatma garantisi. (Eski sürümde bağlantılar sızıyordu.)"""
        baglanti = sqlite3.connect(self.vt_yolu, timeout=10)
        baglanti.row_factory = sqlite3.Row
        baglanti.execute("PRAGMA foreign_keys = ON;")
        try:
            yield baglanti
            baglanti.commit()
        except Exception:
            baglanti.rollback()
            raise
        finally:
            baglanti.close()

    def sema_olustur(self):
        baglanti = sqlite3.connect(self.vt_yolu, timeout=10)
        try:
            surum = baglanti.execute("PRAGMA user_version").fetchone()[0]
            eski_var_mi = baglanti.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='expenses'").fetchone()
            if surum < 2 and eski_var_mi:
                self._v1den_v2ye_tasi(baglanti)
            else:
                baglanti.executescript(SEMA_SQL)
            baglanti.execute(f"PRAGMA user_version = {SEMA_SURUMU}")
            baglanti.commit()
        finally:
            baglanti.close()

    def _v1den_v2ye_tasi(self, baglanti):
        """Eski (REAL tutarlı, tek ödeyenli) veri tabanını yeni şemaya taşır."""
        from modeller.paylasim import dagit
        baglanti.row_factory = sqlite3.Row
        baglanti.execute("PRAGMA foreign_keys = OFF")
        baglanti.execute("PRAGMA legacy_alter_table = ON")
        for t in ("settlements", "expenses", "group_members", "expense_groups", "users"):
            baglanti.execute(f"ALTER TABLE {t} RENAME TO {t}_v1")
        baglanti.executescript(SEMA_SQL)
        baglanti.execute("""INSERT INTO users (id, name, email, created_at)
                        SELECT id, name, NULLIF(email, ''), created_at FROM users_v1""")
        baglanti.execute("""INSERT INTO expense_groups (id, title, created_at)
                        SELECT id, title, created_at FROM expense_groups_v1""")
        baglanti.execute("INSERT INTO group_members SELECT group_id, user_id FROM group_members_v1")
        for e in baglanti.execute("SELECT * FROM expenses_v1").fetchall():
            kurus = int(round(e["amount"] * 100))
            gun = e["created_at"][:10]
            baglanti.execute(
                """INSERT INTO expenses (id, group_id, description, split_type, amount_cents, total_cents,
                                         expense_date, created_at)
                   VALUES (?, ?, ?, 'equal', ?, ?, ?, ?)""",
                (e["id"], e["group_id"], e["description"], kurus, kurus, gun, e["created_at"]))
            uyeler = [r[0] for r in baglanti.execute(
                "SELECT user_id FROM group_members_v1 WHERE group_id=? ORDER BY user_id", (e["group_id"],))]
            if e["payer_id"] not in uyeler:
                uyeler.append(e["payer_id"])
            baglanti.execute("INSERT INTO expense_payments VALUES (?, ?, ?)", (e["id"], e["payer_id"], kurus))
            for kisi_id, owed in dagit(kurus, {m: 1 for m in uyeler}).items():
                baglanti.execute("INSERT INTO expense_shares VALUES (?, ?, ?)", (e["id"], kisi_id, owed))
        for s in baglanti.execute("SELECT * FROM settlements_v1").fetchall():
            baglanti.execute(
                """INSERT INTO settlements (id, group_id, from_user_id, to_user_id, amount_cents,
                                            payment_date, created_at) VALUES (?,?,?,?,?,?,?)""",
                (s["id"], s["group_id"], s["from_user_id"], s["to_user_id"],
                 int(round(s["amount"] * 100)), s["created_at"][:10], s["created_at"]))
        for t in ("settlements", "expenses", "group_members", "expense_groups", "users"):
            baglanti.execute(f"DROP TABLE {t}_v1")
        baglanti.execute("PRAGMA legacy_alter_table = OFF")
        baglanti.execute("PRAGMA foreign_keys = ON")

    # ------------------------------------------------------------------ ayarlar
    def ayar_getir(self, key, varsayilan=None):
        with self._baglan() as baglanti:
            row = baglanti.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return row["value"] if row else varsayilan

    def ayar_kaydet(self, key, value):
        with self._baglan() as baglanti:
            baglanti.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))

    # ------------------------------------------------------------------ kullanıcılar
    def kullanici_olustur(self, kullanici):
        with self._baglan() as baglanti:
            pb = baglanti.execute(
                "INSERT INTO users (name, email, created_at) VALUES (?, ?, ?)",
                (kullanici.ad, kullanici.eposta or None, kullanici.olusturma_zamani))
            return pb.lastrowid

    def kullanicilari_listele(self):
        with self._baglan() as baglanti:
            satirlar = baglanti.execute(
                "SELECT id, name, COALESCE(email, '') AS email, created_at FROM users ORDER BY name COLLATE NOCASE, id")
            return [dict(r) for r in satirlar]

    def kullanici_getir(self, kullanici_id):
        with self._baglan() as baglanti:
            r = baglanti.execute("SELECT id, name, COALESCE(email,'') AS email, created_at FROM users WHERE id=?",
                             (kullanici_id,)).fetchone()
            return dict(r) if r else None

    def kullanici_guncelle(self, kullanici_id, ad, eposta):
        with self._baglan() as baglanti:
            baglanti.execute("UPDATE users SET name=?, email=? WHERE id=?", (ad, eposta or None, kullanici_id))

    def kullanici_sil(self, kullanici_id):
        with self._baglan() as baglanti:
            baglanti.execute("DELETE FROM users WHERE id=?", (kullanici_id,))

    def kullanici_kullanimda_mi(self, kullanici_id):
        with self._baglan() as baglanti:
            for sql in ("SELECT 1 FROM expense_payments WHERE user_id=?", "SELECT 1 FROM expense_shares WHERE user_id=?",
                        "SELECT 1 FROM settlements WHERE from_user_id=? OR to_user_id=?"):
                n = sql.count("?")
                if baglanti.execute(sql, (kullanici_id,) * n).fetchone():
                    return True
            return False

    # ------------------------------------------------------------------ gruplar
    def grup_olustur(self, grup):
        with self._baglan() as baglanti:
            pb = baglanti.execute(
                """INSERT INTO expense_groups (title, group_type, currency, simplify_debts, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (grup.baslik, grup.grup_turu, grup.para_birimi, int(grup.borclari_sadelestir), grup.olusturma_zamani))
            grup_no = pb.lastrowid
            for m in grup.uyeler:
                if m.id:
                    baglanti.execute("INSERT OR IGNORE INTO group_members VALUES (?, ?)", (grup_no, m.id))
            return grup_no

    def gruplari_listele(self):
        with self._baglan() as baglanti:
            satirlar = baglanti.execute("SELECT * FROM expense_groups ORDER BY id").fetchall()
            return [dict(r) for r in satirlar]

    def grup_getir(self, grup_id):
        with self._baglan() as baglanti:
            r = baglanti.execute("SELECT * FROM expense_groups WHERE id=?", (grup_id,)).fetchone()
            return dict(r) if r else None

    def grup_guncelle(self, grup_id, baslik, grup_turu, para_birimi, borclari_sadelestir):
        with self._baglan() as baglanti:
            baglanti.execute(
                "UPDATE expense_groups SET title=?, group_type=?, currency=?, simplify_debts=? WHERE id=?",
                (baslik, grup_turu, para_birimi, int(borclari_sadelestir), grup_id))

    def grup_sil(self, grup_id):
        with self._baglan() as baglanti:
            baglanti.execute("DELETE FROM expense_groups WHERE id=?", (grup_id,))

    def gruba_uye_ekle(self, grup_id, kullanici_id):
        with self._baglan() as baglanti:
            baglanti.execute("INSERT OR IGNORE INTO group_members VALUES (?, ?)", (grup_id, kullanici_id))

    def gruptan_uye_cikar(self, grup_id, kullanici_id):
        with self._baglan() as baglanti:
            baglanti.execute("DELETE FROM group_members WHERE group_id=? AND user_id=?", (grup_id, kullanici_id))

    def grup_uyelerini_getir(self, grup_id):
        with self._baglan() as baglanti:
            satirlar = baglanti.execute(
                """SELECT u.id, u.name, COALESCE(u.email,'') AS email
                   FROM users u JOIN group_members gm ON u.id = gm.user_id
                   WHERE gm.group_id = ? ORDER BY u.id""", (grup_id,)).fetchall()
            return [dict(r) for r in satirlar]

    # ------------------------------------------------------------------ harcamalar
    def _harcama_alt_kayitlarini_yaz(self, baglanti, harcama_id, kayit):
        baglanti.execute("DELETE FROM expense_payments WHERE expense_id=?", (harcama_id,))
        baglanti.execute("DELETE FROM expense_shares WHERE expense_id=?", (harcama_id,))
        for kisi_id, paid in kayit.odeyen_tutarlari.items():
            if paid:
                baglanti.execute("INSERT INTO expense_payments VALUES (?, ?, ?)", (harcama_id, kisi_id, paid))
        for kisi_id, owed in kayit.paylar.items():
            if owed:
                baglanti.execute("INSERT INTO expense_shares VALUES (?, ?, ?)", (harcama_id, kisi_id, owed))

    def harcama_olustur(self, kayit, sonraki_vade=None):
        with self._baglan() as baglanti:
            pb = baglanti.execute(
                """INSERT INTO expenses (group_id, description, category, split_type, amount_cents, currency,
                                         rate, total_cents, note, expense_date, recurrence, next_due, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (kayit.grup_id, kayit.aciklama, kayit.kategori, kayit.paylasim_turu, kayit.tutar_kurus, kayit.para_birimi,
                 kayit.kur, kayit.toplam_kurus, kayit.not_metni, kayit.harcama_tarihi, kayit.tekrar, sonraki_vade, kayit.olusturma_zamani))
            hid = pb.lastrowid
            self._harcama_alt_kayitlarini_yaz(baglanti, hid, kayit)
            return hid

    def harcama_guncelle(self, harcama_id, kayit, sonraki_vade=None):
        with self._baglan() as baglanti:
            baglanti.execute(
                """UPDATE expenses SET description=?, category=?, split_type=?, amount_cents=?, currency=?,
                          rate=?, total_cents=?, note=?, expense_date=?, recurrence=?, next_due=?, updated_at=?
                   WHERE id=?""",
                (kayit.aciklama, kayit.kategori, kayit.paylasim_turu, kayit.tutar_kurus, kayit.para_birimi, kayit.kur,
                 kayit.toplam_kurus, kayit.not_metni, kayit.harcama_tarihi, kayit.tekrar, sonraki_vade, _simdi(), harcama_id))
            self._harcama_alt_kayitlarini_yaz(baglanti, harcama_id, kayit)

    def harcama_silindi_ayarla(self, harcama_id, silindi):
        with self._baglan() as baglanti:
            baglanti.execute("UPDATE expenses SET deleted_at=? WHERE id=?",
                         (_simdi() if silindi else None, harcama_id))

    def harcamayi_kalici_sil(self, harcama_id):
        with self._baglan() as baglanti:
            baglanti.execute("DELETE FROM expenses WHERE id=?", (harcama_id,))

    def _harcamalari_doldur(self, baglanti, satirlar):
        out = [dict(r) for r in satirlar]
        if not out:
            return out
        by_id = {e["id"]: e for e in out}
        for e in out:
            e["odeyen_tutarlari"], e["paylar"], e["odeyen_adlari"] = {}, {}, {}
        isaretler = ",".join("?" * len(out))
        kimlikler = list(by_id)
        for r in baglanti.execute(
                f"""SELECT p.expense_id, p.user_id, p.paid_cents, u.name FROM expense_payments p
                    JOIN users u ON u.id = p.user_id WHERE p.expense_id IN ({isaretler}) ORDER BY p.rowid""", kimlikler):
            by_id[r["expense_id"]]["odeyen_tutarlari"][r["user_id"]] = r["paid_cents"]
            by_id[r["expense_id"]]["odeyen_adlari"][r["user_id"]] = r["name"]
        for r in baglanti.execute(
                f"SELECT expense_id, user_id, owed_cents FROM expense_shares WHERE expense_id IN ({isaretler}) ORDER BY rowid", kimlikler):
            by_id[r["expense_id"]]["paylar"][r["user_id"]] = r["owed_cents"]
        for e in out:
            isimler = list(e["odeyen_adlari"].values())
            e["odeyen_etiketi"] = (isimler[0] if len(isimler) == 1 else
                                f"{isimler[0]} +{len(isimler) - 1}" if isimler else "—")
        return out

    def harcamalari_listele(self, grup_id, silindi=False):
        with self._baglan() as baglanti:
            satirlar = baglanti.execute(
                f"""SELECT * FROM expenses WHERE group_id=? AND deleted_at IS {'NOT' if silindi else ''} NULL
                    ORDER BY expense_date DESC, id DESC""", (grup_id,)).fetchall()
            return self._harcamalari_doldur(baglanti, satirlar)

    def harcama_getir(self, harcama_id):
        with self._baglan() as baglanti:
            satirlar = baglanti.execute("SELECT * FROM expenses WHERE id=?", (harcama_id,)).fetchall()
            sonuc_listesi = self._harcamalari_doldur(baglanti, satirlar)
            return sonuc_listesi[0] if sonuc_listesi else None

    def vadesi_gelen_tekrarlayanlari_listele(self, bugun):
        with self._baglan() as baglanti:
            satirlar = baglanti.execute(
                "SELECT * FROM expenses WHERE recurrence <> '' AND next_due IS NOT NULL AND next_due <= ? "
                "AND deleted_at IS NULL", (bugun,)).fetchall()
            return self._harcamalari_doldur(baglanti, satirlar)

    def sonraki_vadeyi_ayarla(self, harcama_id, sonraki_vade):
        with self._baglan() as baglanti:
            baglanti.execute("UPDATE expenses SET next_due=? WHERE id=?", (sonraki_vade, harcama_id))

    # ------------------------------------------------------------------ ödemeler
    def odeme_kaydet(self, odeme, olusturma_zamani=None):
        with self._baglan() as baglanti:
            pb = baglanti.execute(
                """INSERT INTO settlements (group_id, from_user_id, to_user_id, amount_cents, note,
                                            payment_date, created_at) VALUES (?,?,?,?,?,?,?)""",
                (odeme.grup_id, odeme.gonderen_kullanici_id, odeme.alan_kullanici_id, odeme.tutar_kurus, odeme.not_metni,
                 odeme.odeme_tarihi, olusturma_zamani or odeme.olusturma_zamani))
            return pb.lastrowid

    def odemeleri_listele(self, grup_id, silindi=False):
        with self._baglan() as baglanti:
            satirlar = baglanti.execute(
                f"""SELECT s.*, u1.name AS from_name, u2.name AS to_name FROM settlements s
                    JOIN users u1 ON s.from_user_id = u1.id JOIN users u2 ON s.to_user_id = u2.id
                    WHERE s.group_id = ? AND s.deleted_at IS {'NOT' if silindi else ''} NULL
                    ORDER BY s.payment_date DESC, s.id DESC""", (grup_id,)).fetchall()
            return [dict(r) for r in satirlar]

    def odemeyi_kalici_sil(self, odeme_id):
        with self._baglan() as baglanti:
            baglanti.execute("DELETE FROM settlements WHERE id=?", (odeme_id,))

    def odeme_silindi_ayarla(self, odeme_id, silindi):
        with self._baglan() as baglanti:
            baglanti.execute("UPDATE settlements SET deleted_at=? WHERE id=?",
                         (_simdi() if silindi else None, odeme_id))

    # ------------------------------------------------------------------ yorum & etkinlik
    def yorum_ekle(self, harcama_id, kullanici_id, body):
        with self._baglan() as baglanti:
            baglanti.execute("INSERT INTO comments (expense_id, user_id, body, created_at) VALUES (?,?,?,?)",
                         (harcama_id, kullanici_id, body, _simdi()))

    def yorumlari_listele(self, harcama_id):
        with self._baglan() as baglanti:
            satirlar = baglanti.execute(
                """SELECT c.id, c.body, c.created_at, COALESCE(u.name, 'Silinmiş kullanıcı') AS author
                   FROM comments c LEFT JOIN users u ON u.id = c.user_id
                   WHERE c.expense_id=? ORDER BY c.id""", (harcama_id,)).fetchall()
            return [dict(r) for r in satirlar]

    def etkinlik_kaydet(self, grup_id, mesaj):
        with self._baglan() as baglanti:
            baglanti.execute("INSERT INTO activity_log (group_id, message, created_at) VALUES (?,?,?)",
                         (grup_id, mesaj, _simdi()))

    def etkinlikleri_listele(self, grup_id=None, sinir=200):
        with self._baglan() as baglanti:
            if grup_id is None:
                satirlar = baglanti.execute("SELECT * FROM activity_log ORDER BY id DESC LIMIT ?", (sinir,))
            else:
                satirlar = baglanti.execute("SELECT * FROM activity_log WHERE group_id=? ORDER BY id DESC LIMIT ?",
                                    (grup_id, sinir))
            return [dict(r) for r in satirlar]

    # ------------------------------------------------------------------ demo veri
    def ornek_veri_ekle(self):
        """Yalnızca veri tabanı tamamen boşsa örnek kayıtları ekler."""
        from modeller.varliklar import Kullanici, HarcamaGrubu, HarcamaKaydi
        from modeller.paylasim import esit_bol
        with self._baglan() as baglanti:
            if baglanti.execute("SELECT COUNT(*) FROM expense_groups").fetchone()[0] or \
               baglanti.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
                return
        kisi_idleri = [self.kullanici_olustur(Kullanici(n, e)) for n, e in [
            ("Naz Yurttaş", "naz@splitpay.local"), ("Kerim Göktaşoğlu", "kerim@splitpay.local"),
            ("Sarp Yücel", "sarp@splitpay.local")]]
        self.ayar_kaydet("me", kisi_idleri[0])
        grup_no = self.grup_olustur(HarcamaGrubu("İzmir Ortak Ev Giderleri", grup_turu="Ev"))
        for u in kisi_idleri:
            self.gruba_uye_ekle(grup_no, u)
        for odeyen, tutar, aciklama_metni, kategori_adi, gun in [
            (kisi_idleri[0], 240000, "Aralık Ev Kirası Katkısı", "Kira", "2026-12-02"),
            (kisi_idleri[1], 90000, "Elektrik ve İnternet Faturası", "Faturalar", "2026-12-05"),
        ]:
            kayit = HarcamaKaydi(grup_no, aciklama_metni, tutar, odeyen_tutarlari={odeyen: tutar}, paylar=esit_bol(tutar, kisi_idleri),
                             kategori=kategori_adi, harcama_tarihi=gun)
            self.harcama_olustur(kayit)
        self.etkinlik_kaydet(grup_no, "Örnek grup ve harcamalar oluşturuldu.")
