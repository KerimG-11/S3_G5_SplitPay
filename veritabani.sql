-- SplitPay SQLite Veri Tabanı Şeması (sürüm 2), Örnek Veriler ve Temel Sorgular
-- Bu şema kod/veritabani/sema.py ile aynıdır; uygulama ilk açılışta kendisi oluşturur.
PRAGMA foreign_keys = ON;
PRAGMA user_version = 2;

CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL CHECK(length(trim(name)) > 0),
    email       TEXT UNIQUE COLLATE NOCASE,            -- isteğe bağlı
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS expense_groups (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT NOT NULL CHECK(length(trim(title)) > 0),
    group_type      TEXT NOT NULL DEFAULT 'Diğer',
    currency        TEXT NOT NULL DEFAULT 'TRY',
    simplify_debts  INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS group_members (
    group_id  INTEGER NOT NULL,
    user_id   INTEGER NOT NULL,
    PRIMARY KEY (group_id, user_id),
    FOREIGN KEY (group_id) REFERENCES expense_groups(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id)  REFERENCES users(id) ON DELETE CASCADE
);

-- Tutarlar kuruş (INTEGER) olarak tutulur; kayan nokta hatası oluşmaz.
CREATE TABLE IF NOT EXISTS expenses (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id      INTEGER NOT NULL,
    description   TEXT NOT NULL,
    category      TEXT NOT NULL DEFAULT 'Genel',
    split_type    TEXT NOT NULL DEFAULT 'equal',
    amount_cents  INTEGER NOT NULL CHECK(amount_cents > 0),   -- girildiği para biriminde
    currency      TEXT NOT NULL DEFAULT 'TRY',
    rate          REAL NOT NULL DEFAULT 1.0 CHECK(rate > 0),  -- -> grup para birimi
    total_cents   INTEGER NOT NULL CHECK(total_cents > 0),    -- grup para biriminde
    note          TEXT NOT NULL DEFAULT '',
    expense_date  TEXT NOT NULL,
    recurrence    TEXT NOT NULL DEFAULT '',
    next_due      TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT,
    deleted_at    TEXT,                                       -- yumuşak silme (Geri Al)
    FOREIGN KEY (group_id) REFERENCES expense_groups(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS expense_payments (   -- kim ne kadar ödedi (çoklu ödeyen)
    expense_id  INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    paid_cents  INTEGER NOT NULL CHECK(paid_cents >= 0),
    PRIMARY KEY (expense_id, user_id),
    FOREIGN KEY (expense_id) REFERENCES expenses(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id)    REFERENCES users(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS expense_shares (     -- kimin payı ne kadar
    expense_id  INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    owed_cents  INTEGER NOT NULL CHECK(owed_cents >= 0),
    PRIMARY KEY (expense_id, user_id),
    FOREIGN KEY (expense_id) REFERENCES expenses(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id)    REFERENCES users(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS settlements (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id      INTEGER NOT NULL,
    from_user_id  INTEGER NOT NULL,
    to_user_id    INTEGER NOT NULL,
    amount_cents  INTEGER NOT NULL CHECK(amount_cents > 0),
    note          TEXT NOT NULL DEFAULT '',
    payment_date  TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    deleted_at    TEXT,
    CHECK(from_user_id <> to_user_id),
    FOREIGN KEY (group_id)     REFERENCES expense_groups(id) ON DELETE CASCADE,
    FOREIGN KEY (from_user_id) REFERENCES users(id) ON DELETE RESTRICT,
    FOREIGN KEY (to_user_id)   REFERENCES users(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS comments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    expense_id  INTEGER NOT NULL,
    user_id     INTEGER,
    body        TEXT NOT NULL CHECK(length(trim(body)) > 0),
    created_at  TEXT NOT NULL,
    FOREIGN KEY (expense_id) REFERENCES expenses(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id)    REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS activity_log (       -- "Son etkinlikler"
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id    INTEGER,
    message     TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (group_id) REFERENCES expense_groups(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_expenses_group   ON expenses(group_id, deleted_at, expense_date);
CREATE INDEX IF NOT EXISTS idx_payments_exp     ON expense_payments(expense_id);
CREATE INDEX IF NOT EXISTS idx_shares_exp       ON expense_shares(expense_id);
CREATE INDEX IF NOT EXISTS idx_settlements_grp  ON settlements(group_id, deleted_at);
CREATE INDEX IF NOT EXISTS idx_activity_grp     ON activity_log(group_id, id);

-- ---------------------------------------------------------------- Örnek veriler (tutarlar kuruş)
INSERT INTO users (name, email, created_at) VALUES
    ('Naz Yurttaş', 'naz@splitpay.local', '2026-12-01 10:00:00'),
    ('Kerim Göktaşoğlu', 'kerim@splitpay.local', '2026-12-01 10:05:00'),
    ('Sarp Yücel', 'sarp@splitpay.local', '2026-12-01 10:10:00');
INSERT INTO expense_groups (title, group_type, currency, created_at) VALUES ('İzmir Ortak Ev Giderleri', 'Ev', 'TRY', '2026-12-01 10:15:00');
INSERT INTO group_members (group_id, user_id) SELECT 1, id FROM users;
INSERT INTO expenses (group_id, description, category, amount_cents, total_cents, expense_date, created_at) VALUES
    (1, 'Aralık Ev Kirası Katkısı', 'Kira', 240000, 240000, '2026-12-02', '2026-12-02 14:00:00'),
    (1, 'Elektrik ve İnternet Faturası', 'Faturalar', 90000, 90000, '2026-12-05', '2026-12-05 16:30:00');
INSERT INTO expense_payments VALUES (1, 1, 240000), (2, 2, 90000);
INSERT INTO expense_shares VALUES (1,1,80000),(1,2,80000),(1,3,80000),(2,1,30000),(2,2,30000),(2,3,30000);

-- ---------------------------------------------------------------- Temel sorgular
-- Üye net bakiyeleri (kuruş): ödediği - payı + yaptığı ödemeler - aldığı ödemeler
SELECT u.name,
       COALESCE((SELECT SUM(p.paid_cents) FROM expense_payments p JOIN expenses e ON e.id=p.expense_id
                 WHERE e.group_id=:gid AND e.deleted_at IS NULL AND p.user_id=u.id),0)
     - COALESCE((SELECT SUM(s.owed_cents) FROM expense_shares s JOIN expenses e ON e.id=s.expense_id
                 WHERE e.group_id=:gid AND e.deleted_at IS NULL AND s.user_id=u.id),0)
     + COALESCE((SELECT SUM(amount_cents) FROM settlements WHERE group_id=:gid AND deleted_at IS NULL AND from_user_id=u.id),0)
     - COALESCE((SELECT SUM(amount_cents) FROM settlements WHERE group_id=:gid AND deleted_at IS NULL AND to_user_id=u.id),0)
       AS net_cents
FROM users u JOIN group_members gm ON gm.user_id=u.id WHERE gm.group_id=:gid;

-- Kategoriye göre harcama
SELECT category, SUM(total_cents)/100.0 AS toplam FROM expenses WHERE group_id=:gid AND deleted_at IS NULL GROUP BY category ORDER BY toplam DESC;
-- Yumuşak silme / geri alma
UPDATE expenses SET deleted_at = datetime('now') WHERE id = :id;
UPDATE expenses SET deleted_at = NULL WHERE id = :id;
