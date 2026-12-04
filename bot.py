"""Точка входа Telegram-бота подготовки к экзаменам."""
import os
import sys

# локальные зависимости (папка libs), чтобы не зависеть от глобальной установки
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "libs"))

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

import config
from database.db import Database
from content.loader import store
from handlers import start, menu, lessons, tests, subscription, progress, ai


async def main():
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger("exam-bot")

    if not config.BOT_TOKEN:
        log.error("BOT_TOKEN не задан. Заполни .env")
        return

    bot = Bot(token=config.BOT_TOKEN,
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    db = Database()
    await db.connect()

    # внедрение зависимостей
    dp["db"] = db

    dp.include_router(start.router)
    dp.include_router(menu.router)
    dp.include_router(lessons.router)
    dp.include_router(tests.router)
    dp.include_router(subscription.router)
    dp.include_router(progress.router)
    dp.include_router(ai.router)

    # статистика загруженного контента
    total_q = sum(
        store.count_questions(e, s)
        for e, meta in catalog_subjects()
        for s in meta
    )
    log.info("Загружено контента: вопросов=%s, уроков (субъектов)=%s",
             total_q, len(store._subjects))
    log.info("ИИ доступен: %s (%s)", config.AI_API_KEY != "", config.AI_MODEL)

    await bot.delete_webhook(drop_pending_updates=True)
    log.info("Бот запущен, начинаю polling...")
    try:
        await dp.start_polling(bot)
    finally:
        await db.close()


def catalog_subjects():
    from content import catalog
    return [(e, catalog.get_subjects(e)) for e in catalog.EXAMS]


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
