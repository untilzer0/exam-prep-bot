"""Асинхронный слой базы данных.

Два бэкенда:
- локальный SQLite (aiosqlite) — по умолчанию;
- облачный Turso (HTTP) — если заданы TURSO_DB_URL и TURSO_AUTH_TOKEN.

Оба используют одинаковый интерфейс через _execute / _execute_one / _execute_write.
"""
import datetime
import os
import time

import aiosqlite

import config
from services.turso_client import TursoClient


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    selected_exam TEXT,
    selected_subject TEXT,
    created_at INTEGER
);

CREATE TABLE IF NOT EXISTS subscriptions (
    user_id INTEGER PRIMARY KEY,
    plan_id TEXT,
    starts_at INTEGER,
    expires_at INTEGER
);

CREATE TABLE IF NOT EXISTS daily_usage (
    user_id INTEGER,
    day TEXT,
    lessons INTEGER DEFAULT 0,
    tests INTEGER DEFAULT 0,
    ai_messages INTEGER DEFAULT 0,
    PRIMARY KEY (user_id, day)
);

CREATE TABLE IF NOT EXISTS user_difficulty (
    user_id INTEGER,
    exam_id TEXT,
    subject_id TEXT,
    difficulty INTEGER DEFAULT 1,
    PRIMARY KEY (user_id, exam_id, subject_id)
);

CREATE TABLE IF NOT EXISTS lessons_done (
    user_id INTEGER,
    exam_id TEXT,
    subject_id TEXT,
    lesson_id TEXT,
    done_at INTEGER,
    PRIMARY KEY (user_id, exam_id, subject_id, lesson_id)
);

CREATE TABLE IF NOT EXISTS test_stats (
    user_id INTEGER,
    exam_id TEXT,
    subject_id TEXT,
    tests_taken INTEGER DEFAULT 0,
    correct INTEGER DEFAULT 0,
    total_answered INTEGER DEFAULT 0,
    PRIMARY KEY (user_id, exam_id, subject_id)
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    plan_id TEXT,
    stars INTEGER,
    tg_charge_id TEXT,
    paid_at INTEGER
);

CREATE TABLE IF NOT EXISTS user_meta (
    user_id INTEGER PRIMARY KEY,
    xp INTEGER DEFAULT 0,
    streak INTEGER DEFAULT 0,
    last_active_day TEXT
);
"""


def _today() -> str:
    return time.strftime("%Y-%m-%d", time.localtime())


def _day_offset(days: int) -> str:
    return (datetime.date.today() - datetime.timedelta(days=days)).strftime("%Y-%m-%d")


class Database:
    def __init__(self, path: str = config.DB_PATH):
        self.path = path
        self._conn: aiosqlite.Connection | None = None
        self._turso: TursoClient | None = None

    @property
    def remote(self) -> bool:
        return self._turso is not None

    async def connect(self):
        if config.TURSO_DB_URL and config.TURSO_AUTH_TOKEN:
            self._turso = TursoClient(config.TURSO_DB_URL, config.TURSO_AUTH_TOKEN)
            await self._exec_schema(SCHEMA)
        else:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self._conn = await aiosqlite.connect(self.path)
            self._conn.row_factory = aiosqlite.Row
            await self._conn.executescript(SCHEMA)
            await self._conn.commit()

    async def close(self):
        if self._conn:
            await self._conn.close()

    async def _exec_schema(self, schema: str):
        for stmt in schema.split(";"):
            stmt = stmt.strip()
            if stmt:
                await self._turso.execute(stmt)

    async def _execute(self, sql: str, params=()) -> list[dict]:
        """SELECT: вернуть список строк-словарей."""
        if self._turso:
            cols, rows = await self._turso.execute(sql, params)
            return [dict(zip(cols, r)) for r in rows]
        cur = await self._conn.execute(sql, params)
        rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def _execute_one(self, sql: str, params=()):
        rows = await self._execute(sql, params)
        return rows[0] if rows else None

    async def _execute_write(self, sql: str, params=()):
        """INSERT/UPDATE/DELETE."""
        if self._turso:
            await self._turso.execute(sql, params)
        else:
            await self._conn.execute(sql, params)
            await self._conn.commit()

    # ---------- users ----------
    async def upsert_user(self, user_id: int, username: str, first_name: str):
        await self._execute_write(
            """
            INSERT INTO users (user_id, username, first_name, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name
            """,
            (user_id, username, first_name, int(time.time())),
        )

    async def get_user(self, user_id: int):
        return await self._execute_one(
            "SELECT * FROM users WHERE user_id = ?", (user_id,))

    async def set_exam(self, user_id: int, exam_id: str, subject_id: str):
        await self._execute_write(
            "UPDATE users SET selected_exam = ?, selected_subject = ? WHERE user_id = ?",
            (exam_id, subject_id, user_id),
        )

    # ---------- subscription ----------
    async def get_subscription(self, user_id: int):
        sub = await self._execute_one(
            "SELECT * FROM subscriptions WHERE user_id = ?", (user_id,))
        if sub:
            sub["active"] = sub["expires_at"] > int(time.time())
        return sub

    async def set_subscription(self, user_id: int, plan_id: str, days: int):
        now = int(time.time())
        row = await self._execute_one(
            "SELECT expires_at FROM subscriptions WHERE user_id = ?", (user_id,))
        start = now
        if row and row["expires_at"] > now:
            start = row["expires_at"]
        expires = start + days * 86400
        await self._execute_write(
            """
            INSERT INTO subscriptions (user_id, plan_id, starts_at, expires_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                plan_id = excluded.plan_id,
                starts_at = excluded.starts_at,
                expires_at = excluded.expires_at
            """,
            (user_id, plan_id, start, expires),
        )
        return expires

    def is_subscribed(self, sub: dict | None) -> bool:
        return bool(sub and sub.get("active"))

    # ---------- daily usage / limits ----------
    async def usage_today(self, user_id: int):
        row = await self._execute_one(
            "SELECT * FROM daily_usage WHERE user_id = ? AND day = ?",
            (user_id, _today()),
        )
        return row or {"lessons": 0, "tests": 0, "ai_messages": 0}

    async def increment_usage(self, user_id: int, field: str):
        day = _today()
        await self._execute_write(
            f"""
            INSERT INTO daily_usage (user_id, day, {field})
            VALUES (?, ?, 1)
            ON CONFLICT(user_id, day) DO UPDATE SET {field} = {field} + 1
            """,
            (user_id, day),
        )

    # ---------- difficulty ----------
    async def get_difficulty(self, user_id: int, exam_id: str, subject_id: str) -> int:
        row = await self._execute_one(
            "SELECT difficulty FROM user_difficulty WHERE user_id=? AND exam_id=? AND subject_id=?",
            (user_id, exam_id, subject_id),
        )
        return row["difficulty"] if row else config.MIN_DIFFICULTY

    async def set_difficulty(self, user_id: int, exam_id: str, subject_id: str, d: int):
        d = max(config.MIN_DIFFICULTY, min(config.MAX_DIFFICULTY, d))
        await self._execute_write(
            """
            INSERT INTO user_difficulty (user_id, exam_id, subject_id, difficulty)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, exam_id, subject_id) DO UPDATE SET difficulty = excluded.difficulty
            """,
            (user_id, exam_id, subject_id, d),
        )

    # ---------- lessons ----------
    async def mark_lesson_done(self, user_id: int, exam_id: str, subject_id: str, lesson_id: str):
        await self._execute_write(
            """
            INSERT OR IGNORE INTO lessons_done (user_id, exam_id, subject_id, lesson_id, done_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, exam_id, subject_id, lesson_id, int(time.time())),
        )

    async def lesson_is_done(self, user_id: int, exam_id: str, subject_id: str, lesson_id: str) -> bool:
        row = await self._execute_one(
            "SELECT 1 AS c FROM lessons_done WHERE user_id=? AND exam_id=? AND subject_id=? AND lesson_id=?",
            (user_id, exam_id, subject_id, lesson_id),
        )
        return row is not None

    async def done_lesson_ids(self, user_id: int, exam_id: str, subject_id: str) -> set:
        rows = await self._execute(
            "SELECT lesson_id FROM lessons_done WHERE user_id=? AND exam_id=? AND subject_id=?",
            (user_id, exam_id, subject_id),
        )
        return {r["lesson_id"] for r in rows}

    # ---------- test stats ----------
    async def record_test_result(self, user_id: int, exam_id: str, subject_id: str, correct: int, total: int):
        await self._execute_write(
            """
            INSERT INTO test_stats (user_id, exam_id, subject_id, tests_taken, correct, total_answered)
            VALUES (?, ?, ?, 1, ?, ?)
            ON CONFLICT(user_id, exam_id, subject_id) DO UPDATE SET
                tests_taken = tests_taken + 1,
                correct = correct + excluded.correct,
                total_answered = total_answered + excluded.total_answered
            """,
            (user_id, exam_id, subject_id, correct, total),
        )

    async def get_test_stats(self, user_id: int, exam_id: str, subject_id: str):
        row = await self._execute_one(
            "SELECT * FROM test_stats WHERE user_id=? AND exam_id=? AND subject_id=?",
            (user_id, exam_id, subject_id),
        )
        return row or {"tests_taken": 0, "correct": 0, "total_answered": 0}

    # ---------- payments ----------
    async def add_payment(self, user_id: int, plan_id: str, stars: int, charge_id: str):
        await self._execute_write(
            "INSERT INTO payments (user_id, plan_id, stars, tg_charge_id, paid_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, plan_id, stars, charge_id, int(time.time())),
        )

    # ---------- meta (xp / streak) ----------
    async def get_meta(self, user_id: int):
        row = await self._execute_one(
            "SELECT * FROM user_meta WHERE user_id=?", (user_id,))
        return row or {"xp": 0, "streak": 0, "last_active_day": None}

    async def add_xp(self, user_id: int, amount: int):
        today = _today()
        yesterday = _day_offset(1)
        row = await self._execute_one(
            "SELECT * FROM user_meta WHERE user_id=?", (user_id,))
        if row:
            xp = row["xp"] + amount
            streak = row["streak"]
            last = row["last_active_day"]
            if last == today:
                pass
            elif last == yesterday:
                streak += 1
            else:
                streak = 1
            await self._execute_write(
                "UPDATE user_meta SET xp=?, streak=?, last_active_day=? WHERE user_id=?",
                (xp, streak, today, user_id))
        else:
            xp = amount
            streak = 1
            await self._execute_write(
                "INSERT INTO user_meta (user_id, xp, streak, last_active_day) VALUES (?, ?, ?, ?)",
                (user_id, xp, streak, today))
        return {"xp": xp, "streak": streak}

    async def count_users(self) -> int:
        row = await self._execute_one("SELECT COUNT(*) AS c FROM users")
        return row["c"]
