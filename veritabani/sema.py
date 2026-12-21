"""SQLite şeması (sürüm 2). veritabani.sql bu dosyadan üretilir."""

SEMA_SURUMU = 2

SEMA_SQL = """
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
"""
