"""Единая точка входа: aiogram-бот (запуск Mini App + платежи) + aiohttp-сервер.

Два режима:
- ЛОКАЛЬНЫЙ (по умолчанию): long polling + веб-сервер на localhost.
- WEBHOOK (для хостинга): Telegram шлёт апдейты на /webhook, сервер слушает PORT.
  Включается переменной окружения WEBHOOK_MODE=1.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "libs"))

import asyncio
import logging

from aiogram import Bot, Dispatcher, Router, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram.types import MenuButtonWebApp
from aiohttp import web

import config
from database.db import Database
from content.loader import store
from handlers import subscription
from server import build_app


router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, db: Database):
    await db.upsert_user(message.from_user.id, message.from_user.username,
                         message.from_user.first_name)
    if config.WEBAPP_URL:
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🚀 Открыть приложение",
                                 web_app=WebAppInfo(url=config.WEBAPP_URL))
        ]])
        text = (
            "👋 Привет! Это приложение для подготовки к экзаменам "
            "(IELTS, ОГЭ, ЕГЭ, ПДД).\n\n"
            "Нажми кнопку ниже, чтобы открыть его внутри Telegram:"
        )
    else:
        kb = None
        text = "⚠️ Mini App ещё не настроен (WEBAPP_URL пуст)."
    await message.answer(text, reply_markup=kb)


async def main():
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger("exam-app")

    if not config.BOT_TOKEN:
        log.error("BOT_TOKEN не задан.")
        return

    bot = Bot(token=config.BOT_TOKEN,
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    db = Database()
    await db.connect()
    dp["db"] = db

    dp.include_router(router)
    dp.include_router(subscription.router)  # pre_checkout + successful_payment

    app = build_app(db, bot)

    webhook_mode = os.getenv("WEBHOOK_MODE", "").strip() == "1"
    port = int(os.getenv("PORT", config.SERVER_PORT))
    webhook_path = "/webhook"

    if webhook_mode:
        # режим webhook (для Render и др.): апдейты идут через /webhook
        from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
        SimpleRequestHandler(dispatcher=dp, bot=bot).register(app, path=webhook_path)
        setup_application(app, dp, bot=bot)
        base = config.WEBAPP_URL.rstrip("/") if config.WEBAPP_URL else ""
        if base:
            try:
                await bot.set_webhook(url=base + webhook_path, drop_pending_updates=True)
                log.info("Webhook установлен: %s%s", base, webhook_path)
            except Exception as e:
                log.warning("Не удалось установить webhook: %s", e)
        else:
            log.error("WEBHOOK_MODE=1, но WEBAPP_URL пуст — webhook не установлен")
    else:
        # локальный режим: long polling в фоне
        await bot.delete_webhook(drop_pending_updates=True)
        asyncio.create_task(dp.start_polling(bot))
        log.info("Polling запущен (локальный режим).")

    # кнопка-меню «Открыть приложение» (в обоих режимах)
    if config.WEBAPP_URL:
        try:
            await bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="📚 Подготовка",
                    web_app=WebAppInfo(url=config.WEBAPP_URL),
                )
            )
            log.info("Кнопка меню настроена: %s", config.WEBAPP_URL)
        except Exception as e:
            log.warning("Не удалось настроить кнопку меню: %s", e)

    # запуск aiohttp-сервера (в обоих режимах)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info("Веб-сервер Mini App: http://0.0.0.0:%s (webhook=%s)", port, webhook_mode)
    log.info("Загружено контента: субъектов=%s", len(store._subjects))

    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
