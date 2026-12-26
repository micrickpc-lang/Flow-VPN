import os
from datetime import datetime, timezone
import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
 telegram_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT, language TEXT NOT NULL DEFAULT 'ru',
 referrer_id INTEGER, referral_rewarded INTEGER NOT NULL DEFAULT 0, trial_used INTEGER NOT NULL DEFAULT 0,
 remna_uuid TEXT, subscription_url TEXT, expires_at TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS admins(telegram_id INTEGER PRIMARY KEY, added_by INTEGER, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS payments(
 id INTEGER PRIMARY KEY AUTOINCREMENT, provider_id TEXT UNIQUE, telegram_id INTEGER NOT NULL,
 months INTEGER NOT NULL, amount INTEGER NOT NULL, base_amount INTEGER NOT NULL, promo_code TEXT,
 status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL, paid_at TEXT
);
CREATE TABLE IF NOT EXISTS promo_codes(
 code TEXT PRIMARY KEY COLLATE NOCASE, valid_until TEXT NOT NULL, max_activations INTEGER NOT NULL,
 activations INTEGER NOT NULL DEFAULT 0, discount_percent INTEGER NOT NULL, created_by INTEGER NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS promo_uses(code TEXT COLLATE NOCASE, telegram_id INTEGER, payment_id INTEGER, UNIQUE(code, telegram_id));
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);
"""


def now_iso():
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: str, owner_ids):
        self.path = path
        self.owner_ids = (
            (owner_ids,) if isinstance(owner_ids, int) else tuple(owner_ids)
        )

    async def connect(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self.db = await aiosqlite.connect(self.path)
        self.db.row_factory = aiosqlite.Row
        await self.db.executescript(SCHEMA)
        for owner_id in self.owner_ids:
            await self.db.execute(
                "INSERT OR IGNORE INTO admins VALUES(?,?,?)",
                (owner_id, owner_id, now_iso()),
            )
        await self.db.commit()

    async def close(self):
        await self.db.close()

    async def execute(self, sql, args=()):
        cur = await self.db.execute(sql, args)
        await self.db.commit()
        return cur

    async def one(self, sql, args=()):
        async with self.db.execute(sql, args) as c:
            return await c.fetchone()

    async def all(self, sql, args=()):
        async with self.db.execute(sql, args) as c:
            return await c.fetchall()

    async def register(self, tg_id, username, name, referrer=None):
        exists = await self.one("SELECT 1 FROM users WHERE telegram_id=?", (tg_id,))
        if not exists:
            await self.execute(
                "INSERT INTO users(telegram_id,username,full_name,referrer_id,created_at) VALUES(?,?,?,?,?)",
                (
                    tg_id,
                    username,
                    name,
                    referrer if referrer != tg_id else None,
                    now_iso(),
                ),
            )
            return True
        await self.execute(
            "UPDATE users SET username=?,full_name=? WHERE telegram_id=?",
            (username, name, tg_id),
        )
        return False

    async def is_admin(self, tg_id):
        return bool(
            await self.one("SELECT 1 FROM admins WHERE telegram_id=?", (tg_id,))
        )
