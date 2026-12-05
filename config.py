"""Конфигурация бота. Все чувствительные значения берутся из .env."""
import os


def _load_env(path: str):
    """Простой парсер .env (без внешних зависимостей)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


_load_env(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

# --- ИИ (DeepSeek / OpenRouter) ---
AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://openrouter.ai/api/v1").strip()
AI_MODEL = os.getenv("AI_MODEL", "deepseek/deepseek-chat").strip()

# --- Каталог фронтенда Mini App ---
WEBAPP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp")

# --- Лимиты бесплатного тарифа ---
FREE_DAILY_LESSONS = int(os.getenv("FREE_DAILY_LESSONS", "3"))
FREE_DAILY_TESTS = int(os.getenv("FREE_DAILY_TESTS", "3"))
FREE_DAILY_AI_MESSAGES = int(os.getenv("FREE_DAILY_AI_MESSAGES", "10"))
PAID_DAILY_AI_MESSAGES = int(os.getenv("PAID_DAILY_AI_MESSAGES", "0"))

ADMIN_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}

# --- Mini App / веб-сервер ---
# Публичный HTTPS-адрес Mini App. На Render автоматически подставится URL сервиса.
WEBAPP_URL = (os.getenv("WEBAPP_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip()
SERVER_PORT = int(os.getenv("SERVER_PORT", "8000"))
SERVER_HOST = os.getenv("SERVER_HOST", "0.0.0.0")

# --- Пути ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
CONTENT_DIR = os.path.join(BASE_DIR, "content")
DB_PATH = os.path.join(DATA_DIR, "bot.db")

# --- Turso (постоянное облачное хранилище SQLite) ---
# Если заданы URL и токен — бот использует облачную БД Turso (прогресс сохраняется навсегда).
# Иначе — локальный SQLite-файл.
TURSO_DB_URL = os.getenv("TURSO_DB_URL", "").strip()
TURSO_AUTH_TOKEN = os.getenv("TURSO_AUTH_TOKEN", "").strip()

# --- Уровни сложности ---
MIN_DIFFICULTY = 1
MAX_DIFFICULTY = 5

# --- Тарифы подписки (Telegram Stars) ---
# amount в "звёздах" (XTR). Чем длиннее — тем выгоднее за месяц.
SUBSCRIPTION_PLANS = [
    {
        "id": "1m",
        "title": "1 месяц",
        "stars": 49,
        "days": 30,
        "per_month_note": "49 ⭐/мес",
        "badge": "",
    },
    {
        "id": "3m",
        "title": "3 месяца",
        "stars": 129,
        "days": 90,
        "per_month_note": "43 ⭐/мес",
        "badge": "🔥 Выгодно",
    },
    {
        "id": "6m",
        "title": "6 месяцев",
        "stars": 229,
        "days": 180,
        "per_month_note": "38 ⭐/мес",
        "badge": "💎 Очень выгодно",
    },
    {
        "id": "12m",
        "title": "1 год",
        "stars": 349,
        "days": 365,
        "per_month_note": "29 ⭐/мес",
        "badge": "🏆 Максимальная выгода",
    },
]


def get_plan(plan_id: str):
    for p in SUBSCRIPTION_PLANS:
        if p["id"] == plan_id:
            return p
    return None
