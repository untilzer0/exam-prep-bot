"""Асинхронный слой базы данных SQLite."""
import datetime
import time
import aiosqlite
import config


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

    async def connect(self):
        import os

        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()

    async def close(self):
        if self._conn:
            await self._conn.close()

    # ---------- users ----------
    async def upsert_user(self, user_id: int, username: str, first_name: str):
        await self._conn.execute(
            """
            INSERT INTO users (user_id, username, first_name, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name
            """,
            (user_id, username, first_name, int(time.time())),
        )
        await self._conn.commit()

    async def get_user(self, user_id: int):
        cur = await self._conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def set_exam(self, user_id: int, exam_id: str, subject_id: str):
        await self._conn.execute(
            "UPDATE users SET selected_exam = ?, selected_subject = ? WHERE user_id = ?",
            (exam_id, subject_id, user_id),
        )
        await self._conn.commit()

    # ---------- subscription ----------
    async def get_subscription(self, user_id: int):
        cur = await self._conn.execute(
            "SELECT * FROM subscriptions WHERE user_id = ?", (user_id,)
        )
        row = await cur.fetchone()
        if not row:
            return None
        d = dict(row)
        d["active"] = d["expires_at"] > int(time.time())
        return d

    async def set_subscription(self, user_id: int, plan_id: str, days: int):
        now = int(time.time())
        # продлеваем от текущего срока, если ещё активна
        cur = await self._conn.execute(
            "SELECT expires_at FROM subscriptions WHERE user_id = ?", (user_id,)
        )
        row = await cur.fetchone()
        start = now
        if row and row["expires_at"] > now:
            start = row["expires_at"]
        expires = start + days * 86400
        await self._conn.execute(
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
        await self._conn.commit()
        return expires

    def is_subscribed(self, sub: dict | None) -> bool:
        return bool(sub and sub.get("active"))

    # ---------- daily usage / limits ----------
    async def _usage_row(self, user_id: int, day: str):
        cur = await self._conn.execute(
            "SELECT * FROM daily_usage WHERE user_id = ? AND day = ?", (user_id, day)
        )
        row = await cur.fetchone()
        return dict(row) if row else {"lessons": 0, "tests": 0, "ai_messages": 0}

    async def usage_today(self, user_id: int):
        return await self._usage_row(user_id, _today())

    async def increment_usage(self, user_id: int, field: str):
        day = _today()
        await self._conn.execute(
            f"""
            INSERT INTO daily_usage (user_id, day, {field})
            VALUES (?, ?, 1)
            ON CONFLICT(user_id, day) DO UPDATE SET {field} = {field} + 1
            """,
            (user_id, day),
        )
        await self._conn.commit()

    # ---------- difficulty ----------
    async def get_difficulty(self, user_id: int, exam_id: str, subject_id: str) -> int:
        cur = await self._conn.execute(
            "SELECT difficulty FROM user_difficulty WHERE user_id=? AND exam_id=? AND subject_id=?",
            (user_id, exam_id, subject_id),
        )
        row = await cur.fetchone()
        return row["difficulty"] if row else config.MIN_DIFFICULTY

    async def set_difficulty(self, user_id: int, exam_id: str, subject_id: str, d: int):
        d = max(config.MIN_DIFFICULTY, min(config.MAX_DIFFICULTY, d))
        await self._conn.execute(
            """
            INSERT INTO user_difficulty (user_id, exam_id, subject_id, difficulty)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, exam_id, subject_id) DO UPDATE SET difficulty = excluded.difficulty
            """,
            (user_id, exam_id, subject_id, d),
        )
        await self._conn.commit()

    # ---------- lessons ----------
    async def mark_lesson_done(self, user_id: int, exam_id: str, subject_id: str, lesson_id: str):
        await self._conn.execute(
            """
            INSERT OR IGNORE INTO lessons_done (user_id, exam_id, subject_id, lesson_id, done_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, exam_id, subject_id, lesson_id, int(time.time())),
        )
        await self._conn.commit()

    async def lesson_is_done(self, user_id: int, exam_id: str, subject_id: str, lesson_id: str) -> bool:
        cur = await self._conn.execute(
            "SELECT 1 FROM lessons_done WHERE user_id=? AND exam_id=? AND subject_id=? AND lesson_id=?",
            (user_id, exam_id, subject_id, lesson_id),
        )
        row = await cur.fetchone()
        return row is not None

    async def done_lesson_ids(self, user_id: int, exam_id: str, subject_id: str) -> set:
        cur = await self._conn.execute(
            "SELECT lesson_id FROM lessons_done WHERE user_id=? AND exam_id=? AND subject_id=?",
            (user_id, exam_id, subject_id),
        )
        rows = await cur.fetchall()
        return {r["lesson_id"] for r in rows}

    # ---------- test stats ----------
    async def record_test_result(self, user_id: int, exam_id: str, subject_id: str, correct: int, total: int):
        await self._conn.execute(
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
        await self._conn.commit()

    async def get_test_stats(self, user_id: int, exam_id: str, subject_id: str):
        cur = await self._conn.execute(
            "SELECT * FROM test_stats WHERE user_id=? AND exam_id=? AND subject_id=?",
            (user_id, exam_id, subject_id),
        )
        row = await cur.fetchone()
        return dict(row) if row else {"tests_taken": 0, "correct": 0, "total_answered": 0}

    # ---------- payments ----------
    async def add_payment(self, user_id: int, plan_id: str, stars: int, charge_id: str):
        await self._conn.execute(
            "INSERT INTO payments (user_id, plan_id, stars, tg_charge_id, paid_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, plan_id, stars, charge_id, int(time.time())),
        )
        await self._conn.commit()

    # ---------- meta (xp / streak) ----------
    async def get_meta(self, user_id: int):
        cur = await self._conn.execute("SELECT * FROM user_meta WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        return dict(row) if row else {"xp": 0, "streak": 0, "last_active_day": None}

    async def add_xp(self, user_id: int, amount: int):
        today = _today()
        yesterday = _day_offset(1)
        cur = await self._conn.execute("SELECT * FROM user_meta WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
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
            await self._conn.execute(
                "UPDATE user_meta SET xp=?, streak=?, last_active_day=? WHERE user_id=?",
                (xp, streak, today, user_id))
        else:
            xp = amount
            streak = 1
            await self._conn.execute(
                "INSERT INTO user_meta (user_id, xp, streak, last_active_day) VALUES (?, ?, ?, ?)",
                (user_id, xp, streak, today))
        await self._conn.commit()
        return {"xp": xp, "streak": streak}

    async def count_users(self) -> int:
        cur = await self._conn.execute("SELECT COUNT(*) AS c FROM users")
        row = await cur.fetchone()
        return row["c"]
