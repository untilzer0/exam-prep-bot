"""Общие хелперы: клавиатуры и проверка лимитов."""
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

import config
from content import catalog
from database.db import Database


# ---------- клавиатуры ----------

def exam_menu_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for exam_id, meta in catalog.EXAMS.items():
        b.button(text=f"{meta['emoji']} {meta['name']}", callback_data=f"exam:{exam_id}")
    b.adjust(2)
    return b.as_markup()


def subject_menu_kb(exam_id: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for sid, name in catalog.get_subjects(exam_id).items():
        b.button(text=name, callback_data=f"subject:{exam_id}:{sid}")
    b.button(text="⬅️ Сменить экзамен", callback_data="change_exam")
    b.adjust(2)
    return b.as_markup()


def main_menu_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📚 Уроки", callback_data="lessons")
    b.button(text="📝 Тест", callback_data="test:start")
    b.button(text="🤖 ИИ-помощник", callback_data="ai")
    b.button(text="📊 Прогресс", callback_data="progress")
    b.button(text="💎 Подписка", callback_data="sub")
    b.button(text="⚙️ Настройки", callback_data="settings")
    b.adjust(2)
    return b.as_markup()


def back_to_menu_kb(extra: list = None) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if extra:
        for text, cb in extra:
            b.button(text=text, callback_data=cb)
    b.button(text="⬅️ В меню", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


# ---------- лимиты ----------

async def check_usage(db: Database, user_id: int, field: str):
    """Вернуть (allowed, used_today, limit) для действия.

    field: 'lessons' | 'tests' | 'ai_messages'
    """
    sub = await db.get_subscription(user_id)
    if db.is_subscribed(sub):
        return True, 0, None  # безлимит
    limit = {
        "lessons": config.FREE_DAILY_LESSONS,
        "tests": config.FREE_DAILY_TESTS,
        "ai_messages": config.FREE_DAILY_AI_MESSAGES,
    }[field]
    usage = await db.usage_today(user_id)
    used = usage.get(field, 0)
    return used < limit, used, limit


def limit_message(field: str, used: int, limit: int) -> str:
    label = {
        "lessons": "уроков",
        "tests": "тестов",
        "ai_messages": "сообщений ИИ",
    }[field]
    return (
        f"⚠️ Лимит бесплатного тарифа исчерпан: {used}/{limit} {label} за сегодня.\n\n"
        f"Оформи подписку, чтобы получить <b>безлимитный доступ</b> ко всем урокам, "
        f"тестам и ИИ-помощнику. 💎"
    )
